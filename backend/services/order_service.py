from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from threading import RLock
from typing import Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from core.security import get_current_user_optional
from core.constants import is_delivery_product, product_display
from db import get_db
from models import (Order, OrderStatus, User, Trade, Position, Holding, LTP,
                    TradingMode as TradingModeModel)
from services.smart_stream import manager as smart_stream_manager
from services.smart_stream import TokenKey
from services.angel_one_service import get_smart_api
from routers.portfolio import _portfolio_cache
from instruments import get_lotsize

logger = logging.getLogger(__name__)

EXCHANGE_TYPES = {"NSE": 1, "NFO": 2, "BSE": 3, "BFO": 4}


class OrderCreate(BaseModel):
    user_id: Optional[int] = Field(None, description="User ID placing the order")
    instrument_token: str = Field(..., alias="symboltoken", description="Instrument token")
    symbol: str = Field(..., alias="tradingsymbol", description="Symbol of the instrument")
    exch_seg: str = Field(..., alias="exchange", description="Exchange segment")
    instrumenttype: Optional[str] = Field(None, alias="instrumenttype", description="Type of instrument")
    product_type: Optional[str] = Field(None, alias="producttype", description="Product type")
    quantity: int = Field(..., gt=0, description="Quantity to order")
    price: Optional[float] = Field(None, description="Price for order")
    order_type: str = Field(..., alias="ordertype", description="Order type: MARKET or LIMIT")
    side: str = Field(..., alias="transactiontype", description="Side: BUY or SELL")
    # Trailing stop-loss parameters
    activation_point: Optional[float] = Field(None, description="Activation point for trailing")
    stop_loss_points: Optional[float] = Field(None, description="Stop loss in points")
    break_even_points: Optional[float] = Field(None, description="Break even in points")
    trailing_jump: Optional[float] = Field(None, description="Trailing jump points")

    @field_validator("price", mode="before")
    @classmethod
    def parse_price(cls, v):
        if v is None or v == "":
            return None
        try:
            return float(v)
        except Exception:
            raise ValueError("price must be a number")

    @field_validator("quantity", mode="before")
    @classmethod
    def parse_quantity(cls, v):
        try:
            return int(v)
        except Exception:
            raise ValueError("quantity must be an integer")
    
    @field_validator("activation_point", "stop_loss_points", "break_even_points", "trailing_jump", mode="before")
    @classmethod
    def parse_optional_float(cls, v):
        if v is None or v == "" or v == "null":
            return None
        try:
            return float(v)
        except Exception:
            return None

    class Config:
        populate_by_name = True
        str_strip_whitespace = True
        extra = 'ignore'


class OrderService:
    def __init__(self, db: Session, user: Optional[User] = None):
        self.db = db
        self.user = user

    def _get_instrument_lotsize(self, instrument_token: str) -> int:
        return get_lotsize(instrument_token)

    def _normalize_quantity_to_lots(self, instrument_token: str, quantity: int) -> int:
        """Normalize incoming quantity to lots for derivatives.

        Heuristic:
        - If lotsize <= 1, return quantity unchanged.
        - If quantity >= lotsize and divisible by lotsize, treat it as underlying units
          and convert to lots (quantity // lotsize).
        - Otherwise assume the provided quantity already represents lots and return it.
        """
        lotsize = self._get_instrument_lotsize(instrument_token)
        try:
            q = int(quantity)
        except Exception:
            return int(quantity)

        if lotsize <= 1:
            return q

        if q >= lotsize and q % lotsize == 0:
            return q // lotsize

        return q

    async def place_order(self, order_create: OrderCreate, is_webhook: bool = False):
        logger.info(f"[ORDER VALIDATION] Starting order placement: Side={order_create.side}, Symbol={order_create.symbol}, Product={order_create.product_type}")
        logger.info(f"Placing order with trailing params: AP={order_create.activation_point}, SL={order_create.stop_loss_points}, BE={order_create.break_even_points}, TJ={order_create.trailing_jump}")
        
        # Check trading hours for all orders
        ist_tz = timezone(timedelta(hours=5, minutes=30))
        now_ist = datetime.now(ist_tz)
        market_open    = now_ist.replace(hour=9,  minute=15, second=0, microsecond=0)
        intraday_close = now_ist.replace(hour=15, minute=15, second=0, microsecond=0)
        delivery_close = now_ist.replace(hour=15, minute=30, second=0, microsecond=0)

        is_delivery = is_delivery_product(order_create.product_type)
        cutoff = delivery_close if is_delivery else intraday_close

        if not (market_open <= now_ist <= cutoff):
            kind  = "Delivery/Carryforward" if is_delivery else "Intraday"
            limit = "3:30 PM" if is_delivery else "3:15 PM"
            logger.warning(f"[ORDER VALIDATION] {kind} order rejected - outside trading hours. IST: {now_ist.strftime('%H:%M:%S')}")
            raise HTTPException(
                status_code=403,
                detail=f"{kind} orders are only allowed between 9:15 AM and {limit} IST. Current time: {now_ist.strftime('%I:%M %p IST')}"
            )

        if is_webhook:
            trading_mode_record = self.db.query(TradingModeModel).filter(TradingModeModel.user_id == self.user.id).first()
            logger.info(f"User {self.user.id} trading mode record: {trading_mode_record.trading_mode if trading_mode_record else 'None'}")
            if not trading_mode_record or trading_mode_record.trading_mode != 'algo':
                raise HTTPException(status_code=403, detail="Algo trading is not enabled for this user.")
        
        # Check if trying to add to a position/holding with active trailing stop-loss
        if order_create.side == 'BUY':
            logger.info(f"[ORDER VALIDATION] BUY order detected, checking for existing positions/holdings with trailing active")
            
            # Normalize product type for comparison
            normalized_product = product_display(order_create.product_type)
            logger.info(f"[ORDER VALIDATION] Normalized product type: {order_create.product_type} -> {normalized_product}")
            
            # Check positions
            existing_position = self.db.query(Position).filter(
                Position.user_id == self.user.id,
                Position.instrument_token == order_create.instrument_token,
                Position.product_type == normalized_product
            ).first()
            
            if existing_position:
                logger.info(f"[ORDER VALIDATION] Found existing position: ID={existing_position.id}, Symbol={existing_position.symbol}, Product={existing_position.product_type}, Qty={existing_position.net_quantity}, trailing_active={existing_position.is_trailing_active} (type: {type(existing_position.is_trailing_active)})")
                
                # Block BUY if position is LONG (qty > 0) and trailing is active
                if existing_position.net_quantity > 0 and existing_position.is_trailing_active:
                    logger.error(f"[ORDER VALIDATION] REJECTING BUY ORDER - Trailing is active on LONG position {existing_position.symbol}")
                    raise HTTPException(
                        status_code=400,
                        detail=f"Cannot add to LONG position with active trailing stop-loss. Position: {existing_position.symbol}, Trailing SL active."
                    )
                else:
                    logger.info(f"[ORDER VALIDATION] Position found but trailing NOT active or position is SHORT, allowing BUY order")
            else:
                logger.info(f"[ORDER VALIDATION] No existing position found for token={order_create.instrument_token}, product={normalized_product}")
            
            # Check holdings for delivery orders
            if is_delivery_product(order_create.product_type):
                logger.info(f"[ORDER VALIDATION] Delivery product detected, checking holdings")
                existing_holding = self.db.query(Holding).filter(
                    Holding.user_id == self.user.id,
                    Holding.instrument_token == order_create.instrument_token
                ).first()
                
                if existing_holding:
                    logger.info(f"[ORDER VALIDATION] Found existing holding: ID={existing_holding.id}, Symbol={existing_holding.symbol}, Qty={existing_holding.quantity}, trailing_active={existing_holding.is_trailing_active} (type: {type(existing_holding.is_trailing_active)})")
                    if existing_holding.is_trailing_active:
                        logger.error(f"[ORDER VALIDATION] REJECTING BUY ORDER - Trailing is active on holding {existing_holding.symbol}")
                        raise HTTPException(
                            status_code=400,
                            detail=f"Cannot add to holding with active trailing stop-loss. Holding: {existing_holding.symbol}, Trailing SL active."
                        )
                    else:
                        logger.info(f"[ORDER VALIDATION] Holding found but trailing NOT active, allowing BUY order")
                else:
                    logger.info(f"[ORDER VALIDATION] No existing holding found for token={order_create.instrument_token}")
        
        elif order_create.side == 'SELL':
            logger.info(f"[ORDER VALIDATION] SELL order detected, checking for SHORT positions with trailing active")
            
            # Normalize product type for comparison
            normalized_product = product_display(order_create.product_type)
            logger.info(f"[ORDER VALIDATION] Normalized product type: {order_create.product_type} -> {normalized_product}")
            
            # Check positions for SHORT positions
            existing_position = self.db.query(Position).filter(
                Position.user_id == self.user.id,
                Position.instrument_token == order_create.instrument_token,
                Position.product_type == normalized_product
            ).first()
            
            if existing_position:
                logger.info(f"[ORDER VALIDATION] Found existing position: ID={existing_position.id}, Symbol={existing_position.symbol}, Product={existing_position.product_type}, Qty={existing_position.net_quantity}, trailing_active={existing_position.is_trailing_active} (type: {type(existing_position.is_trailing_active)})")
                
                # Block SELL if position is SHORT (qty < 0) and trailing is active
                if existing_position.net_quantity < 0 and existing_position.is_trailing_active:
                    logger.error(f"[ORDER VALIDATION] REJECTING SELL ORDER - Trailing is active on SHORT position {existing_position.symbol}")
                    raise HTTPException(
                        status_code=400,
                        detail=f"Cannot add to SHORT position with active trailing stop-loss. Position: {existing_position.symbol}, Trailing SL active."
                    )
                else:
                    logger.info(f"[ORDER VALIDATION] Position found but trailing NOT active or position is LONG, allowing SELL order")
            else:
                logger.info(f"[ORDER VALIDATION] No existing position found for token={order_create.instrument_token}, product={normalized_product}")

        funds_available = self._get_fund_summary()

        # For market orders, always fetch fresh LTP from API (not cache/db)
        # For limit orders, cache is acceptable
        is_market_order = order_create.order_type.upper() == "MARKET"
        ltp = self._get_ltp(
            order_create.instrument_token, 
            order_create.exch_seg, 
            order_create.symbol,
            require_fresh=is_market_order
        )

        # Normalize incoming quantity to lots for derivatives
        lot_count = self._normalize_quantity_to_lots(order_create.instrument_token, order_create.quantity)

        lotsize = self._get_instrument_lotsize(order_create.instrument_token)

        # If this is a delivery sell order, ensure the user has sufficient holdings
        try:
            if order_create.side == 'SELL' and is_delivery_product(order_create.product_type):
                # desired_underlying_qty is the actual units in holdings (lots * lotsize)
                desired_underlying_qty = lot_count * lotsize
                holding = self.db.query(Holding).filter(
                    Holding.user_id == self.user.id,
                    Holding.instrument_token == order_create.instrument_token
                ).first()
                holding_qty = getattr(holding, 'quantity', 0) if holding else 0
                if holding_qty < desired_underlying_qty:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Insufficient holdings to sell delivery. Available: {holding_qty}, Requested: {desired_underlying_qty}"
                    )
        except HTTPException:
            raise
        except Exception:
            logger.exception("Failed checking holdings for delivery sell")

        order_value = 0
        if order_create.order_type.upper() == "MARKET":
            if ltp is None:
                raise HTTPException(status_code=400, detail="LTP not available for market orders")
            # monetary amount is price * lotsize * lots
            order_value = lot_count * ltp * lotsize
        elif order_create.price is not None:
            order_value = lot_count * order_create.price * lotsize

        if order_value > 0:
            funds_needed = self._calculate_funds_needed(order_create, order_value)

            if funds_needed > funds_available:
                raise HTTPException(
                    status_code=400,
                    detail=f"Insufficient funds. Required: {funds_needed:.2f}, Available: {funds_available:.2f}"
                )

        price, status = self._determine_price_and_status(order_create, ltp)

        # Create order record using normalized lot_count
        order = self._create_order_record(order_create, price, status, lot_count=lot_count)

        if order.status == OrderStatus.completed:
            self._create_trade_and_update_positions(order, order_create)

        self._broadcast_order_updates(order)

        return order

    def _get_fund_summary(self):
        DEFAULT_FUNDS = 1000000.0
        positions = self.db.query(Position).filter(
            Position.user_id == self.user.id,
            Position.net_quantity != 0
        ).all()
        holdings = self.db.query(Holding).filter(
            Holding.user_id == self.user.id
        ).all()
        pending_orders = self.db.query(Order).filter(
            Order.user_id == self.user.id,
            Order.status == OrderStatus.pending
        ).all()

        positions_invested = sum(abs(pos.invested) for pos in positions)
        holdings_invested = sum(abs(holding.invested) for holding in holdings)
        total_invested = positions_invested + holdings_invested
        pending_funds_utilized = 0
        for order in pending_orders:
            lotsize = self._get_instrument_lotsize(order.instrument_token)
            pending_funds_utilized += order.quantity * order.price * lotsize

        return DEFAULT_FUNDS - total_invested - pending_funds_utilized

    def _calculate_funds_needed(self, order_create: OrderCreate, order_value: float):
        existing_position = self.db.query(Position).filter(
            Position.user_id == self.user.id,
            Position.instrument_token == order_create.instrument_token,
            Position.product_type == order_create.product_type
        ).first()

        funds_needed = order_value
        if existing_position:
            # Exit order: selling long or buying short requires no funds
            if ((order_create.side == 'SELL' and existing_position.net_quantity > 0) or
                    (order_create.side == 'BUY' and existing_position.net_quantity < 0)):
                return 0.0
        return funds_needed

    def _get_ltp(self, instrument_token: str, exch_seg: str, tradingsymbol: str, require_fresh: bool = False):
        """Get Last Traded Price for an instrument.
        
        Args:
            instrument_token: The instrument token
            exch_seg: Exchange segment (NSE, NFO, etc.)
            tradingsymbol: Trading symbol
            require_fresh: If True, skip cache and database, fetch fresh from API
        
        Returns:
            float: LTP price or None if not available
        """
        from core.constants import normalize_exchange
        
        # Normalize exchange segment: NSE_EQ -> NSE, NFO -> NFO, etc.
        normalized_exch = normalize_exchange(exch_seg)
        
        exch_type = EXCHANGE_TYPES.get(normalized_exch)
        if exch_type is None:
            raise HTTPException(status_code=400, detail=f"Unknown exchange segment: {exch_seg} (normalized: {normalized_exch})")

        # For fresh data requirement (market orders), skip cache and go directly to API
        if not require_fresh:
            token_key = TokenKey(exch_type, instrument_token)
            lock = RLock()
            with lock:
                ltp = smart_stream_manager._last_ltp.get(token_key)

            if ltp is not None:
                logger.info(f"LTP for {tradingsymbol} (token: {instrument_token}, exch: {exch_seg}) from cache: {ltp}")
                return ltp
        
        # Fetch fresh from Angel One API - use normalized exchange
        try:
            logger.info(f"Fetching fresh LTP for {tradingsymbol} (token: {instrument_token}, exch: {exch_seg}) from Angel One API")
            smart_api = get_smart_api()
            response = smart_api.ltpData(normalized_exch, tradingsymbol, instrument_token)
            if response.get("status") and response.get("data", {}).get("ltp"):
                ltp = response["data"]["ltp"]
                logger.info(f"LTP for {tradingsymbol} (token: {instrument_token}, exch: {exch_seg}) from Angel One API: {ltp}")
                
                # Update cache with fresh data
                token_key = TokenKey(exch_type, instrument_token)
                lock = RLock()
                with lock:
                    smart_stream_manager._last_ltp[token_key] = ltp
                
                return ltp
            else:
                logger.error(f"Angel One API returned invalid response for {tradingsymbol}: {response}")
        except Exception as e:
            logger.error(f"Failed to fetch LTP from Angel One for {tradingsymbol}: {e}")
            
            # If API fails and we required fresh data, try cache as last resort
            if require_fresh:
                logger.warning(f"API failed for fresh data, falling back to cache for {tradingsymbol}")
                token_key = TokenKey(exch_type, instrument_token)
                lock = RLock()
                with lock:
                    ltp = smart_stream_manager._last_ltp.get(token_key)
                if ltp is not None:
                    logger.info(f"LTP for {tradingsymbol} (token: {instrument_token}, exch: {exch_seg}) from cache (fallback): {ltp}")
                    return ltp

        logger.warning(f"Could not fetch LTP for {tradingsymbol} (token: {instrument_token}, exch: {exch_seg}) from any source")
        return None

    def _determine_price_and_status(self, order_create: OrderCreate, ltp: Optional[float]):
        if order_create.order_type.upper() == "MARKET":
            if ltp is None:
                raise HTTPException(status_code=400, detail="LTP not available for market orders.")
            price = ltp
            status = OrderStatus.completed
        elif order_create.order_type.upper() == "LIMIT":
            price = order_create.price
            if price is None:
                raise HTTPException(status_code=400, detail="Limit orders require a price")
            if ltp is not None:
                if order_create.side == 'BUY' and ltp <= price:
                    status = OrderStatus.completed
                    price = ltp
                elif order_create.side == 'SELL' and ltp >= price:
                    status = OrderStatus.completed
                    price = ltp
                else:
                    status = OrderStatus.pending
            else:
                status = OrderStatus.pending
        else:
            raise HTTPException(status_code=400, detail="Invalid order_type, must be MARKET or LIMIT")
        return price, status

    def _create_order_record(self, order_create: OrderCreate, price: float, status: OrderStatus, lot_count: int = None):
        qty_to_store = lot_count if lot_count is not None else order_create.quantity
        order = Order(
            user_id=self.user.id,
            instrument_token=order_create.instrument_token,
            symbol=order_create.symbol,
            exch_seg=order_create.exch_seg,
            instrumenttype=order_create.instrumenttype or "",
            # Store canonical product type (e.g. DELIVERY) for delivery-like values
            product_type=product_display(order_create.product_type or ""),
            quantity=qty_to_store,
            order_type=order_create.order_type.upper(),
            side=order_create.side,
            price=price,
            status=status,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        self.db.add(order)
        self.db.commit()
        self.db.refresh(order)

        if self.user.id in _portfolio_cache:
            del _portfolio_cache[self.user.id]

        return order

    def _create_trade_and_update_positions(self, order: Order, order_create: OrderCreate = None):
        # Ensure stored order.quantity is in lots. If it's in underlying units (>= lotsize and divisible), convert to lots.
        lotsize = self._get_instrument_lotsize(order.instrument_token)
        stored_qty = order.quantity
        try:
            if lotsize > 1 and stored_qty >= lotsize and stored_qty % lotsize == 0:
                lots = stored_qty // lotsize
                # Update order record to store lots
                order.quantity = lots
                order.updated_at = datetime.utcnow()
                self.db.commit()
                self.db.refresh(order)
                stored_qty = lots
        except Exception:
            pass

        trade = Trade(
            user_id=order.user_id,
            order_id=order.oid,
            instrument_token=order.instrument_token,
            symbol=order.symbol,
            exch_seg=order.exch_seg,
            instrumenttype=order.instrumenttype,
            product_type=product_display(order.product_type),
            quantity=order.quantity,  # stored as lots
            order_type=order.order_type,
            side=order.side,
            price=order.price,
            invested=order.quantity * order.price * lotsize,
            created_at=datetime.utcnow()
        )
        self.db.add(trade)
        self.db.commit()
        self.db.refresh(trade)

        try:
            from services.order_updater import update_positions_on_trade
            # Extract trailing params from order_create if available
            trailing_params = None
            if order_create:
                trailing_params = {
                    'activation_point': order_create.activation_point,
                    'stop_loss_points': order_create.stop_loss_points,
                    'break_even_points': order_create.break_even_points,
                    'trailing_jump': order_create.trailing_jump
                }
                logger.info(f"Passing trailing params to position update: {trailing_params}")
            update_positions_on_trade(self.db, trade, trailing_params)
            if self.user.id in _portfolio_cache:
                del _portfolio_cache[self.user.id]
        except Exception as e:
            logger.exception("Failed to update positions on new trade")

        try:
            loop = smart_stream_manager._loop
            if loop:
                trade_payload = {
                    "id": trade.id,
                    "user_id": trade.user_id,
                    "order_id": trade.order_id,
                    "instrument_token": trade.instrument_token,
                    "symbol": trade.symbol,
                    "exch_seg": trade.exch_seg,
                    "instrumenttype": trade.instrumenttype,
                    "product_type": trade.product_type,
                    "quantity": trade.quantity,
                    "order_type": trade.order_type,
                    "side": trade.side,
                    "price": trade.price,
                    "invested": trade.invested,
                    "created_at": trade.created_at.isoformat() if trade.created_at else None,
                }
                asyncio.run_coroutine_threadsafe(smart_stream_manager.broadcast_trade(trade_payload), loop)
        except Exception:
            logger.exception("Failed to broadcast new trade")

    def _broadcast_order_updates(self, order: Order):
        try:
            loop = smart_stream_manager._loop
            if loop:
                order_payload = {
                    "oid": order.oid,
                    "user_id": order.user_id,
                    "instrument_token": order.instrument_token,
                    "symbol": order.symbol,
                    "exch_seg": order.exch_seg,
                    "instrumenttype": order.instrumenttype,
                    "product_type": order.product_type,
                    "order_type": order.order_type,
                    "side": order.side,
                    "quantity": order.quantity,
                    "price": order.price,
                    "status": order.status.value,
                    "average_price": order.average_price,
                    "created_at": order.created_at.isoformat() if order.created_at else None,
                    "updated_at": order.updated_at.isoformat() if order.updated_at else None,
                }
                asyncio.run_coroutine_threadsafe(smart_stream_manager.broadcast_order(order_payload), loop)
                if self.user:
                    asyncio.run_coroutine_threadsafe(smart_stream_manager.broadcast_portfolio_update(self.user.id), loop)
                else:
                    asyncio.run_coroutine_threadsafe(smart_stream_manager.broadcast_portfolio_update(order.user_id), loop)
        except Exception:
            logger.exception("Failed to broadcast order updates")

    def get_pending_orders_for_token(self, instrument_token: str):
        """Get pending orders for a specific instrument token"""
        if self.user:
            return self.db.query(Order).filter(
                Order.user_id == self.user.id,
                Order.instrument_token == instrument_token,
                Order.status == OrderStatus.pending
            ).all()
        else:
            # For order updater, get all pending orders for this token across all users
            return self.db.query(Order).filter(
                Order.instrument_token == instrument_token,
                Order.status == OrderStatus.pending
            ).all()

    def get_pending_orders(self):
        """Get all pending orders for the user or all users if no user specified"""
        if self.user:
            return self.db.query(Order).filter(
                Order.user_id == self.user.id,
                Order.status == OrderStatus.pending
            ).all()
        else:
            # For order updater, get all pending orders across all users
            return self.db.query(Order).filter(
                Order.status == OrderStatus.pending
            ).all()

    def should_complete_order(self, order: Order, ltp: float):
        """Check if a pending limit order should be completed based on LTP"""
        if order.order_type != "LIMIT" or order.status != OrderStatus.pending:
            return False
        if order.side == 'BUY' and ltp <= order.price:
            return True
        elif order.side == 'SELL' and ltp >= order.price:
            return True
        return False

    async def complete_order(self, order: Order, ltp: float):
        """Complete a pending order at the given LTP"""
        # Perform an atomic conditional update to avoid race conditions where multiple
        # processors attempt to complete the same order concurrently.
        from sqlalchemy import update
        affected = self.db.query(Order).filter(
            Order.oid == order.oid,
            Order.status == OrderStatus.pending
        ).update({
            "status": OrderStatus.completed,
            "price": ltp,
            "updated_at": datetime.utcnow()
        }, synchronize_session=False)

        # If no rows were affected, another worker already completed this order.
        if not affected:
            logger.info(f"Order {order.oid} already completed by another worker")
            # Refresh order from DB to latest state
            try:
                self.db.refresh(order)
            except Exception:
                pass
            return None

        # Commit the status change before creating trade to ensure visibility
        self.db.commit()

        # Reload the order instance
        try:
            self.db.refresh(order)
        except Exception:
            pass

        # Create trade
        lotsize = self._get_instrument_lotsize(order.instrument_token)
        trade = Trade(
            user_id=order.user_id,
            order_id=order.oid,
            instrument_token=order.instrument_token,
            symbol=order.symbol,
            exch_seg=order.exch_seg,
            instrumenttype=order.instrumenttype,
            product_type=product_display(order.product_type),
            quantity=order.quantity,
            order_type=order.order_type,
            side=order.side,
            price=ltp,
            # For derivatives stored in lots, invested should account for lotsize
            invested=order.quantity * ltp * (lotsize if lotsize else 1),
            created_at=datetime.utcnow()
        )
        self.db.add(trade)
        self.db.commit()
        self.db.refresh(trade)

        # Update positions
        try:
            from services.order_updater import update_positions_on_trade
            update_positions_on_trade(self.db, trade)
            if self.user and getattr(self.user, 'id', None) and self.user.id in _portfolio_cache:
                del _portfolio_cache[self.user.id]
        except Exception:
            logger.exception("Failed to update positions on order completion")

        # Broadcast updates
        self._broadcast_order_updates(order)

        try:
            loop = smart_stream_manager._loop
            if loop:
                trade_payload = {
                    "id": trade.id,
                    "user_id": trade.user_id,
                    "order_id": trade.order_id,
                    "instrument_token": trade.instrument_token,
                    "symbol": trade.symbol,
                    "exch_seg": trade.exch_seg,
                    "instrumenttype": trade.instrumenttype,
                    "product_type": trade.product_type,
                    "quantity": trade.quantity,
                    "order_type": trade.order_type,
                    "side": trade.side,
                    "price": trade.price,
                    "invested": trade.invested,
                    "created_at": trade.created_at.isoformat() if trade.created_at else None,
                }
                asyncio.run_coroutine_threadsafe(smart_stream_manager.broadcast_trade(trade_payload), loop)
        except Exception:
            logger.exception("Failed to broadcast trade on order completion")

        return trade
