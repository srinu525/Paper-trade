from fastapi import APIRouter, HTTPException, Depends, Path
from pydantic import BaseModel, Field, validator
from sqlalchemy.orm import Session
from typing import Optional, List
from db import get_db
from models import Order, OrderStatus, User, Trade
from core.security import get_current_user_optional
from datetime import datetime
from services.order_service import OrderService, OrderCreate
from services.smart_stream import manager as smart_stream_manager
from services.order_updater import update_positions_on_trade
import traceback
import asyncio
import logging
from core.constants import OrderSides, EXCHANGE_MAP, is_delivery_product, product_display
from instruments import get_lotsize

# Logger for order router
logger = logging.getLogger(__name__)

router = APIRouter()

@router.post("")
async def place_order(order_create: OrderCreate, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required to place orders")

    try:
        order_service = OrderService(db, user)
        order = await order_service.place_order(order_create)
        lotsize = get_lotsize(order.instrument_token)
        display_qty = order.quantity * lotsize

        return {"message": "Order placed successfully", "order": {
             "oid": order.oid,
             "user_id": order.user_id,
             "instrument_token": order.instrument_token,
             "symbol": order.symbol,
             "exch_seg": order.exch_seg,
             "instrumenttype": order.instrumenttype,
             "product_type": product_display(order.product_type),
             "order_type": order.order_type,
             "side": order.side,
             "quantity": display_qty,
             "price": order.price,
             "status": order.status.value,
             "average_price": order.average_price,
             "created_at": order.created_at,
             "updated_at": order.updated_at,
         }}
    except HTTPException:
        raise
    except Exception as e:
        # Log traceback to server console for debugging and return 500
        print("Error in place_order:")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


class OrderUpdate(BaseModel):
    quantity: Optional[int] = None
    price: Optional[float] = None
    status: Optional[str] = None

    @validator("status")
    def validate_status(cls, v):
        allowed_statuses = {s.value for s in OrderStatus}
        if v not in allowed_statuses:
            raise ValueError(f"Invalid status {v}, allowed values are: {allowed_statuses}")
        return v

@router.patch("/{oid}")
async def update_order(
    oid: int = Path(..., description="Order ID to update"),
    order_update: OrderUpdate = None,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional)
):
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required to update orders")

    order = db.query(Order).filter(Order.oid == oid, Order.user_id == user.id).first()
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")

    try:
        if order_update.quantity is not None:
            if order_update.quantity <= 0:
                raise HTTPException(status_code=400, detail="Quantity must be positive")
            lotsize = get_lotsize(order.instrument_token)

            incoming_display_qty = int(order_update.quantity)
            if lotsize > 1:
                # For derivatives, require quantities to be provided as multiples of lotsize
                if incoming_display_qty % lotsize != 0:
                    raise HTTPException(status_code=400, detail=f"Quantity must be a multiple of lot size {lotsize} for this instrument")
                stored_qty = incoming_display_qty // lotsize
            else:
                # For equities (lotsize==1) treat incoming value as underlying units
                stored_qty = incoming_display_qty

            order.quantity = stored_qty

        if order_update.price is not None:
            if order_update.price <= 0:
                raise HTTPException(status_code=400, detail="Price must be positive")
            order.price = order_update.price

        if order_update.status is not None:
            order.status = OrderStatus(order_update.status)

        order.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(order)
        
        # Invalidate portfolio cache for order updates (including cancellation)
        from routers.portfolio import _portfolio_cache
        if user.id in _portfolio_cache:
            del _portfolio_cache[user.id]

        # Broadcast updated order to clients
        try:
            loop = smart_stream_manager._loop
            if loop:
                lotsize = get_lotsize(order.instrument_token)
                display_qty = order.quantity * lotsize if lotsize > 1 else order.quantity

                order_payload = {
                     "oid": order.oid,
                     "user_id": order.user_id,
                     "instrument_token": order.instrument_token,
                     "symbol": order.symbol,
                     "exch_seg": order.exch_seg,
                     "instrumenttype": order.instrumenttype,
                     "product_type": product_display(order.product_type),
                     "order_type": order.order_type,
                     "side": order.side,
                     "quantity": display_qty,
                     "price": order.price,
                     "status": order.status.value,
                     "average_price": order.average_price,
                     "created_at": order.created_at.isoformat() if order.created_at else None,
                     "updated_at": order.updated_at.isoformat() if order.updated_at else None,
                 }
                asyncio.run_coroutine_threadsafe(smart_stream_manager.broadcast_order(order_payload), loop)
                # Broadcast portfolio update for order changes
                asyncio.run_coroutine_threadsafe(smart_stream_manager.broadcast_portfolio_update(user.id), loop)
        except Exception:
            traceback.print_exc()

        return {"message": "Order updated successfully", "order": {
             "oid": order.oid,
             "user_id": order.user_id,
             "instrument_token": order.instrument_token,
             "symbol": order.symbol,
             "exch_seg": order.exch_seg,
             "instrumenttype": order.instrumenttype,
             "product_type": product_display(order.product_type),
             "order_type": order.order_type,
             "side": order.side,
             "quantity": display_qty,
             "price": order.price,
             "status": order.status.value,
             "average_price": order.average_price,
             "created_at": order.created_at,
             "updated_at": order.updated_at,
         }}
    except Exception as e:
        print("Error in update_order:")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/{oid}")
async def cancel_order(
    oid: int = Path(..., description="Order ID to cancel"),
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional)
):
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required to cancel orders")

    order = db.query(Order).filter(Order.oid == oid, Order.user_id == user.id).first()
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order.status != OrderStatus.pending:
        raise HTTPException(status_code=400, detail="Only pending orders can be cancelled")

    try:
        order.status = OrderStatus.canceled
        order.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(order)
        
        # Invalidate portfolio cache for cancellation
        from routers.portfolio import _portfolio_cache
        if user.id in _portfolio_cache:
            del _portfolio_cache[user.id]

        # Broadcast cancelled order and portfolio update
        try:
            loop = smart_stream_manager._loop
            if loop:
                order_payload = {
                     "oid": order.oid,
                     "user_id": order.user_id,
                     "symbol": order.symbol,
                     "status": order.status.value,
                     "updated_at": order.updated_at.isoformat() if order.updated_at else None,
                 }
                asyncio.run_coroutine_threadsafe(smart_stream_manager.broadcast_order(order_payload), loop)
                asyncio.run_coroutine_threadsafe(smart_stream_manager.broadcast_portfolio_update(user.id), loop)
        except Exception:
            traceback.print_exc()

        return {"message": "Order cancelled successfully", "order": {
             "oid": order.oid,
             "status": order.status.value,
             "updated_at": order.updated_at,
         }}
    except Exception as e:
        print("Error in cancel_order:")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@router.get("")
def get_orders(db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    """
    Retrieve all orders from the database.
    """
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    orders = db.query(Order).filter(Order.user_id == user.id).all()
    
    # Batch load lotsizes to avoid N+1 queries
    tokens = {order.instrument_token for order in orders}
    lotsizes = {token: get_lotsize(token) for token in tokens}
    
    out = []
    for order in orders:
        lotsize = lotsizes.get(order.instrument_token, 1)
        display_qty = order.quantity * lotsize if lotsize > 1 else order.quantity

        out.append({
             "oid": order.oid,
             "user_id": order.user_id,
             "instrument_token": order.instrument_token,
             "symbol": order.symbol,
             "exch_seg": order.exch_seg,
             "instrumenttype": order.instrumenttype,
             "product_type": product_display(order.product_type),
             "order_type": order.order_type,
             "side": order.side,
             "quantity": display_qty,
             "price": order.price,
             "status": order.status.value, # Convert enum to its string value
             "average_price": order.average_price,
             "created_at": order.created_at,
             "updated_at": order.updated_at,
         })

    return out
