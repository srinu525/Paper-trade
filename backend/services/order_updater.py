import asyncio
import time
import os
from datetime import datetime
from sqlalchemy.exc import OperationalError
from models import Order, OrderStatus, Trade, Position, Holding
from services.smart_stream import manager as smart_stream_manager
from services.smart_stream import TokenKey
from services.order_service import OrderService
from services.settlement_service import settle_holding_pnl, settle_position_pnl
from threading import RLock
from db import SessionLocal
from core.config import settings
from core.constants import OrderSides, EXCHANGE_MAP, is_delivery_product
from instruments import get_lotsize

lock = RLock()

# Event-driven order processing
class OrderProcessor:
    def __init__(self):
        self.processed_orders = set()
    
    async def process_order_on_ltp_update(self, token_key, ltp):
        """Process orders when LTP updates instead of polling"""
        db = None
        try:
            db = SessionLocal()
            # For LTP-driven processing we want to check pending orders across all users
            # so create OrderService without a user (pass only the DB session).
            order_service = OrderService(db)

            # Get pending orders for this token
            pending_orders = order_service.get_pending_orders_for_token(token_key.token)
            
            for order in pending_orders:
                if order.oid in self.processed_orders:
                    continue
                    
                if order_service.should_complete_order(order, ltp):
                    # OrderService.complete_order already creates trade and updates positions.
                    trade = await order_service.complete_order(order, ltp)
                    self.processed_orders.add(order.oid)
                    
                    # Invalidate portfolio cache
                    from routers.portfolio import _portfolio_cache
                    if order.user_id in _portfolio_cache:
                        del _portfolio_cache[order.user_id]
                        
        except Exception as e:
            if "database is locked" not in str(e):
                print(f"Error processing order on LTP update: {e}")
        finally:
            if db:
                try:
                    db.close()
                except:
                    pass

order_processor = OrderProcessor()

def _apply_trailing_params(position, trailing_params):
    """Apply trailing stop-loss parameters to a position"""
    if trailing_params:
        print(f"[OrderUpdater] Applying trailing params to position: {trailing_params}")
        if 'activation_point' in trailing_params and trailing_params['activation_point'] is not None:
            position.activation_point = trailing_params['activation_point']
            print(f"[OrderUpdater] Set activation_point = {position.activation_point}")
        if 'stop_loss_points' in trailing_params and trailing_params['stop_loss_points'] is not None:
            position.stop_loss_points = trailing_params['stop_loss_points']
            print(f"[OrderUpdater] Set stop_loss_points = {position.stop_loss_points}")
        if 'break_even_points' in trailing_params and trailing_params['break_even_points'] is not None:
            position.break_even_points = trailing_params['break_even_points']
            print(f"[OrderUpdater] Set break_even_points = {position.break_even_points}")
        if 'trailing_jump' in trailing_params and trailing_params['trailing_jump'] is not None:
            position.trailing_jump = trailing_params['trailing_jump']
            print(f"[OrderUpdater] Set trailing_jump = {position.trailing_jump}")
    else:
        print(f"[OrderUpdater] No trailing params provided")

async def update_pending_orders():
    # Fallback polling mechanism
    retry_count = 0
    max_retries = 5
    base_delay = 1

    while True:
        db_path = settings.DB_PATH
        if not os.path.exists(db_path):
            print(f"Database file {db_path} does not exist. Skipping update.")
            await asyncio.sleep(5)
            continue

        try:
            db = SessionLocal()
            order_service = OrderService(db)
            pending_orders = order_service.get_pending_orders()

            for order in pending_orders:
                exch_seg_upper = order.exch_seg.upper()
                exch_type = EXCHANGE_MAP.get(exch_seg_upper)
                if exch_type is None:
                    continue

                token_key = TokenKey(exch_type, order.instrument_token)

                with lock:
                    ltp = smart_stream_manager._last_ltp.get(token_key)

                if ltp is not None and order_service.should_complete_order(order, ltp):
                    print(f"{order.side} order {order.oid}: LTP {ltp}, order price {order.price}")
                    # OrderService.complete_order handles trade creation and position updates
                    trade = await order_service.complete_order(order, ltp)
                    
                    # Invalidate portfolio cache
                    from routers.portfolio import _portfolio_cache
                    if order.user_id in _portfolio_cache:
                        del _portfolio_cache[order.user_id]
                        
        except OperationalError as e:
            if "disk I/O error" in str(e):
                retry_count += 1
                if retry_count <= max_retries:
                    delay = base_delay * (2 ** (retry_count - 1))
                    print(f"Disk I/O error encountered. Retrying in {delay} seconds (attempt {retry_count}/{max_retries}): {e}")
                    await asyncio.sleep(delay)
                    continue
                else:
                    print(f"Max retries ({max_retries}) exceeded for disk I/O error. Skipping this cycle: {e}")
                    retry_count = 0
            else:
                print(f"OperationalError (non-disk I/O): {e}")
        except Exception as e:
            print(f"Unexpected error updating pending orders: {e}")
        finally:
            db.close()

        await asyncio.sleep(5)

def update_positions_on_trade(db, trade, trailing_params=None):
    """
    Update positions based on trade execution.
    
    Args:
        db: Database session
        trade: Trade object
        trailing_params: Optional dict with trailing stop-loss parameters
            {
                'activation_point': float,
                'stop_loss_points': float,
                'break_even_points': float,
                'trailing_jump': float
            }
    """
    lotsize = get_lotsize(trade.instrument_token)
    is_derivative = lotsize > 1

    qty = trade.quantity
    effective_qty = qty * lotsize if is_derivative else qty
    
    # Flag to track if we should apply trailing params (only on BUY orders that increase position)
    should_apply_trailing = False

    if is_delivery_product(trade.product_type):
        if trade.side == 'SELL':
            holding = db.query(Holding).filter(
                Holding.user_id == trade.user_id,
                Holding.instrument_token == trade.instrument_token,
                Holding.product_type == trade.product_type
            ).first()

            if holding and holding.quantity > 0:
                if holding.quantity >= effective_qty:
                    # Settle P&L to funds (use effective quantity for derivatives)
                    settle_holding_pnl(db, trade.user_id, holding, trade.price, effective_qty)
                    # Note: settle_holding_pnl handles quantity update and deletion
                    return
                else:
                    sold_qty = holding.quantity
                    # Settle P&L to funds for sold quantity
                    settle_holding_pnl(db, trade.user_id, holding, trade.price, sold_qty)
                    # Note: settle_holding_pnl handles deletion

                    remaining = effective_qty - sold_qty
                    position = db.query(Position).filter(
                        Position.user_id == trade.user_id,
                        Position.instrument_token == trade.instrument_token,
                        Position.product_type == trade.product_type
                    ).first()
                    if not position:
                        position = Position(
                            user_id=trade.user_id,
                            instrument_token=trade.instrument_token,
                            symbol=trade.symbol,
                            exch_seg=trade.exch_seg,
                            instrumenttype=trade.instrumenttype,
                            product_type=trade.product_type,
                            net_quantity=0,
                            avg_price=0.0,
                            invested=0.0,
                            unrealized_pnl=0.0,
                            target=3.0
                        )
                        db.add(position)
                        should_apply_trailing = True

                    # remaining is now the quantity affecting positions (partial close + new short/long)
                    position.net_quantity = position.net_quantity - remaining
                    position.invested = position.net_quantity * position.avg_price
                    position.updated_at = datetime.utcnow()
                    _apply_trailing_params(position, trailing_params)
                    db.commit()
                    return
            else:
                position = db.query(Position).filter(
                    Position.user_id == trade.user_id,
                    Position.instrument_token == trade.instrument_token,
                    Position.product_type == trade.product_type
                ).first()
                if not position:
                    position = Position(
                        user_id=trade.user_id,
                        instrument_token=trade.instrument_token,
                        symbol=trade.symbol,
                        exch_seg=trade.exch_seg,
                        instrumenttype=trade.instrumenttype,
                        product_type=trade.product_type,
                        net_quantity=0,
                        avg_price=0.0,
                        invested=0.0,
                        unrealized_pnl=0.0,
                        target=3.0
                    )
                    db.add(position)
                    should_apply_trailing = True

                # This is a close against existing positions without holdings; handle partial close via settlement
                prev_qty = position.net_quantity
                closed_qty = min(abs(prev_qty), effective_qty) if ((prev_qty > 0 and trade.side == 'SELL') or (prev_qty < 0 and trade.side == 'BUY')) else 0
                if closed_qty > 0:
                    # settle closed portion (closed_qty already in units)
                    settle_position_pnl(db, trade.user_id, position, trade.price, closed_qty, prev_quantity=prev_qty)
                    # if there is remaining quantity from the trade, apply to position
                    remaining = effective_qty - closed_qty
                    if remaining > 0:
                        # remaining will move the position in opposite direction
                        if trade.side == 'SELL':
                            position.net_quantity = position.net_quantity - remaining
                        else:
                            position.net_quantity = position.net_quantity + remaining
                    position.invested = position.net_quantity * position.avg_price
                    position.updated_at = datetime.utcnow()
                    _apply_trailing_params(position, trailing_params)
                    db.commit()
                    return
                else:
                    # No position to close; this trade opens/increases a short position
                    position.net_quantity = position.net_quantity - effective_qty
                    position.invested = position.net_quantity * position.avg_price
                    position.updated_at = datetime.utcnow()
                    _apply_trailing_params(position, trailing_params)
                    db.commit()
                    return

        elif trade.side == 'BUY':
            position = db.query(Position).filter(
                Position.user_id == trade.user_id,
                Position.instrument_token == trade.instrument_token,
                Position.product_type == trade.product_type
            ).first()
            if not position:
                position = Position(
                    user_id=trade.user_id,
                    instrument_token=trade.instrument_token,
                    symbol=trade.symbol,
                    exch_seg=trade.exch_seg,
                    instrumenttype=trade.instrumenttype,
                    product_type=trade.product_type,
                    net_quantity=0,
                    avg_price=0.0,
                    unrealized_pnl=0.0,
                    target=3.0
                )
                db.add(position)
                should_apply_trailing = True

            # For derivatives, use effective_qty (underlying units); for equity, effective_qty == trade.quantity
            prev_qty = position.net_quantity
            new_quantity = position.net_quantity + effective_qty
            
            # Apply trailing params if this is a BUY that increases position (not closing a short)
            if prev_qty >= 0:  # Was long or zero, now increasing long
                should_apply_trailing = True
            
            if new_quantity > 0:
                position.avg_price = ((position.net_quantity * position.avg_price) + (effective_qty * trade.price)) / new_quantity
            position.net_quantity = new_quantity
            position.invested = position.net_quantity * position.avg_price
            position.updated_at = datetime.utcnow()
            
            if should_apply_trailing:
                _apply_trailing_params(position, trailing_params)
            
            db.commit()
            return

    # Default behavior for non-delivery product types
    position = db.query(Position).filter(
        Position.user_id == trade.user_id,
        Position.instrument_token == trade.instrument_token,
        Position.product_type == trade.product_type
    ).first()

    if not position:
        position = Position(
            user_id=trade.user_id,
            instrument_token=trade.instrument_token,
            symbol=trade.symbol,
            exch_seg=trade.exch_seg,
            instrumenttype=trade.instrumenttype,
            product_type=trade.product_type,
            net_quantity=0,
            avg_price=0.0,
            invested=0.0,
            unrealized_pnl=0.0,
            target=3.0
        )
        db.add(position)
        should_apply_trailing = True

    # Handle trade: first settle any closed portion, then apply remaining to the position
    prev_qty = position.net_quantity

    # Determine closed portion (if trade is opposite to existing position)
    closed_qty = 0
    if (prev_qty > 0 and trade.side == 'SELL') or (prev_qty < 0 and trade.side == 'BUY'):
        closed_qty = min(abs(prev_qty), effective_qty)

    remaining = effective_qty
    if closed_qty > 0:
        # Settle only the closed portion first; this will update position.net_quantity
        try:
            settle_position_pnl(db, trade.user_id, position, trade.price, closed_qty, prev_quantity=prev_qty)
        except Exception as e:
            print(f"Failed to settle position pnl: {e}")
        remaining = effective_qty - closed_qty

    # Apply any remaining quantity to the position (may open or increase in either direction)
    if remaining > 0:
        if trade.side == 'BUY':
            # Update avg_price based on current position state after settlement
            new_quantity = position.net_quantity + remaining
            if position.net_quantity >= 0:
                if new_quantity != 0:
                    position.avg_price = ((position.net_quantity * position.avg_price) + (remaining * trade.price)) / new_quantity
                should_apply_trailing = True  # BUY increasing long position
            elif new_quantity >= 0:
                position.avg_price = trade.price
                should_apply_trailing = True  # BUY flipping from short to long
            position.net_quantity = new_quantity
        elif trade.side == 'SELL':
            new_quantity = position.net_quantity - remaining
            if position.net_quantity <= 0:
                if new_quantity != 0:
                    position.avg_price = ((abs(position.net_quantity) * position.avg_price) + (remaining * trade.price)) / abs(new_quantity)
                should_apply_trailing = True  # SELL increasing short position
            elif new_quantity <= 0:
                position.avg_price = trade.price
                should_apply_trailing = True  # SELL flipping from long to short
            position.net_quantity = new_quantity

    # Done
    position.invested = position.net_quantity * position.avg_price
    position.updated_at = datetime.utcnow()
    
    # Apply trailing params if this trade opened or increased a position
    if should_apply_trailing:
        _apply_trailing_params(position, trailing_params)
    
    db.commit()
    
    # Refresh position subscriptions if trailing params were applied
    if should_apply_trailing and trailing_params:
        try:
            loop = smart_stream_manager._loop
            if loop and loop.is_running():
                asyncio.run_coroutine_threadsafe(
                    smart_stream_manager.subscribe_position_tokens(),
                    loop
                )
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to refresh position subscriptions: {e}")