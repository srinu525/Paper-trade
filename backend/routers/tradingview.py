from __future__ import annotations

import os
import logging
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from db import get_db
from models import Order, OrderStatus, Trade, User, UserPreferences
from core.security import verify_password
from services.smart_stream import manager as smart_stream_manager
from services.smart_stream import TokenKey
from services.order_updater import update_positions_on_trade
from datetime import datetime
import asyncio
from functools import lru_cache
import time

from services.order_service import OrderService, OrderCreate
from schemas import TradingViewWebhook
from instruments import get_instrument

logger = logging.getLogger(__name__)
router = APIRouter()

# Cache for API key to user_id mapping (expires after 5 minutes)
_api_key_cache = {}
_cache_expiry = {}
_CACHE_TTL = 300  # 5 minutes

def get_user_by_api_key(db: Session, api_key: str) -> User:
    """Get user by API key with caching to avoid repeated hash verification"""
    current_time = time.time()
    
    # Check cache first
    if api_key in _api_key_cache:
        if current_time - _cache_expiry.get(api_key, 0) < _CACHE_TTL:
            user_id = _api_key_cache[api_key]
            user = db.query(User).filter(User.id == user_id).first()
            if user:
                return user
        else:
            # Cache expired, remove it
            _api_key_cache.pop(api_key, None)
            _cache_expiry.pop(api_key, None)
    
    # Cache miss or expired - verify API key
    users_with_keys = db.query(User).filter(User.api_key_hash != None).all()
    
    for u in users_with_keys:
        if u.api_key_hash and verify_password(api_key, u.api_key_hash):
            # Cache the result
            _api_key_cache[api_key] = u.id
            _cache_expiry[api_key] = current_time
            return u
    
    return None

@router.post("/tradingview")
async def tradingview_webhook(payload: TradingViewWebhook, db: Session = Depends(get_db)):
    """
    Accepts a TradingView webhook to place an order on behalf of the user identified by the API key.
    
    The payload must contain a valid `api_key` and an `action` ('BUY' or 'SELL').
    All other order parameters (quantity, price, exchange, etc.) are taken from the user's saved order form preferences.
    The `symbol` can be optionally provided in the payload to override the saved preference.
    """
    if not payload.api_key:
        raise HTTPException(status_code=401, detail="API key is missing")

    # Use cached lookup for better performance
    user = get_user_by_api_key(db, payload.api_key)
    
    if not user:
        raise HTTPException(status_code=401, detail="Invalid API key")

    # Validate action
    action = payload.action.upper() if payload.action else None
    if action not in ("BUY", "SELL"):
        raise HTTPException(status_code=400, detail="Invalid action, must be BUY or SELL")

    # Read saved order form preferences for the authenticated user
    prefs_records = db.query(UserPreferences).filter(UserPreferences.user_id == user.id).all()
    prefs = {p.key: p.value for p in prefs_records}

    # Determine symbol: payload overrides preferences
    # The symbol is stored in the watchlist context, not in order form preferences
    # We need to get the last selected symbol from the watchlist or use the payload
    symboltoken = payload.symbol
    logger.info(f"Webhook received with symbol: {symboltoken}")
    
    if not symboltoken:
        # Try to get from user's last order or position
        # Check recent orders for this user to get the last used symbol
        from models import Order
        last_order = db.query(Order).filter(Order.user_id == user.id).order_by(Order.created_at.desc()).first()
        if last_order:
            symboltoken = last_order.instrument_token
            logger.info(f"Using symbol from last order: {symboltoken}")
    
    if not symboltoken:
        raise HTTPException(
            status_code=400, 
            detail="Symbol not provided in webhook and no recent orders found. Please provide symbol in webhook or place at least one order manually first."
        )
    
    # Get instrument from CSV - try token first, then symbol
    # This ensures we get the correct instrument regardless of whether webhook sends token or symbol name
    logger.info(f"Looking up instrument for: {symboltoken}")
    instrument = get_instrument(token=str(symboltoken))
    if not instrument:
        logger.info(f"Token lookup failed, trying symbol lookup for: {symboltoken}")
        instrument = get_instrument(symbol=str(symboltoken))
    
    if not instrument:
        raise HTTPException(status_code=404, detail=f"Instrument with token/symbol {symboltoken} not found in CSV.")
    
    # CRITICAL: Use the instrument token from the CSV, not the webhook payload
    # This ensures we always use the correct token for LTP lookup
    symboltoken = instrument['token']
    logger.info(f"Webhook resolved to instrument: {instrument['symbol']} (token: {symboltoken}, exchange: {instrument.get('exch_seg')})")

    # Exchange: instrument's exchange takes precedence
    exchange = instrument.get('exch_seg') or payload.exchange or prefs.get('orderForm_exchange') or prefs.get('orderForm_exch_seg') or prefs.get('orderForm_exch')
    
    # Quantity: prefer explicit quantity, else lots
    quantity = payload.quantity
    if quantity is None:
        if prefs.get('orderForm_quantity'):
            try:
                quantity = int(prefs.get('orderForm_quantity'))
            except (ValueError, TypeError):
                quantity = None
        elif prefs.get('orderForm_lots'):
            try:
                quantity = int(prefs.get('orderForm_lots'))
            except (ValueError, TypeError):
                quantity = None

    # Price and order type - ALWAYS use MARKET for webhooks to get current price
    # Webhooks should execute at current market price, not saved preferences
    price = None
    order_type = "MARKET"
    
    # Product Type
    product_type = payload.product_type or prefs.get('orderForm_productType')

    # Validate required values
    if not symboltoken or not quantity or not exchange:
        raise HTTPException(status_code=400, detail="Webhook requires that your user's order form preferences include symbol, quantity and exchange. Please set them in the UI.")

    # Extract trailing stop-loss parameters from preferences
    activation_point = None
    stop_loss_points = None
    break_even_points = None
    trailing_jump = None
    
    try:
        if prefs.get('orderForm_activationPoint'):
            activation_point = float(prefs.get('orderForm_activationPoint'))
    except (ValueError, TypeError):
        pass
    
    try:
        if prefs.get('orderForm_stopLossPrice'):
            stop_loss_points = float(prefs.get('orderForm_stopLossPrice'))
    except (ValueError, TypeError):
        pass
    
    try:
        if prefs.get('orderForm_breakEvenPrice'):
            break_even_points = float(prefs.get('orderForm_breakEvenPrice'))
    except (ValueError, TypeError):
        pass
    
    try:
        if prefs.get('orderForm_trailingJump'):
            trailing_jump = float(prefs.get('orderForm_trailingJump'))
    except (ValueError, TypeError):
        pass
    
    logger.info(f"Webhook trailing params from preferences: AP={activation_point}, SL={stop_loss_points}, BE={break_even_points}, TJ={trailing_jump}")

    order_create = OrderCreate(
        symboltoken=symboltoken,
        tradingsymbol=instrument['symbol'],
        exchange=exchange,
        instrumenttype=instrument.get('instrumenttype', ''),
        producttype=product_type,
        quantity=quantity,
        ordertype=order_type,
        transactiontype=action,
        price=price,
        activation_point=activation_point,
        stop_loss_points=stop_loss_points,
        break_even_points=break_even_points,
        trailing_jump=trailing_jump
    )

    try:
        order_service = OrderService(db, user)
        order = await order_service.place_order(order_create, is_webhook=True)
        return {"message": "Webhook order accepted", "order": {
            "oid": order.oid,
            "status": order.status.value,
            "price": order.price,
            "quantity": order.quantity
        }}
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Failed to create order from webhook: %s", e)
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to create order: {e}")