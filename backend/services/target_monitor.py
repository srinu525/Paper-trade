import asyncio
from sqlalchemy.orm import Session
from typing import Optional, Dict, Set
from models import Position, Holding, Order, OrderStatus, Trade
from services.smart_stream import TokenKey, manager as smart_stream_manager
from core.constants import EXCHANGE_MAP
from db import SessionLocal
from datetime import datetime
from instruments import get_lotsize
from services.order_updater import update_positions_on_trade
from routers.portfolio import _portfolio_cache
import logging

logger = logging.getLogger(__name__)

# Per-token cache with individual timestamps (FIX #1)
_active_positions_cache: Dict[str, Dict] = {}  # { "NSE_12345": {"ids": set(...), "timestamp": datetime} }
CACHE_TTL_SECONDS = 5

# Token-level locks to prevent concurrent processing (FIX #3)
_token_locks: Dict[str, asyncio.Lock] = {}

async def check_target_on_ltp_update(token_key: TokenKey, ltp: float):
    """
    Check trailing stop-loss logic on LTP update with fields in POINTS:
    - AP (Activation Point): Price points from entry to activate trailing
    - SL (Stop Loss): Stop loss in POINTS from entry (entry-SL for long, entry+SL for short)
    - BE (Break Even): Break even in POINTS from entry (entry+BE for long, entry-BE for short)
    - TJ (Trailing Jump): Points to trail by
    
    Logic:
    1. If LTP hits SL → close position
    2. If LTP hits AP and TJ is None/null → move SL to BE
    3. If LTP hits AP and TJ > 0 → activate trailing with TJ points
    4. If LTP hits AP and TJ = 0 → close position at AP
    
    FIX #3: Token-level locking to prevent concurrent processing
    """
    # Create lock for this token if it doesn't exist
    cache_key = f"{token_key.exch_type}_{token_key.token}"
    if cache_key not in _token_locks:
        _token_locks[cache_key] = asyncio.Lock()
    
    # Acquire lock for this token to prevent concurrent processing
    async with _token_locks[cache_key]:
        db = None
        try:
            # Use a context manager or try-finally for DB session
            db = SessionLocal()
            
            # Get active positions AND holdings for this token (cached query)
            items = _get_active_positions_for_token(db, token_key)
            if not items:
                return
            
            logger.debug(f"[TargetMonitor] LTP update for token {token_key.token}: {ltp:.2f}, checking {len(items)} item(s) (positions + holdings)")
            
            for item in items:
                try:
                    # Determine if this is a Position or Holding
                    is_position = isinstance(item, Position)
                    item_type = "position" if is_position else "holding"
                    
                    # Verify exchange matches
                    exch_seg_upper = item.exch_seg.upper()
                    exch_type = EXCHANGE_MAP.get(exch_seg_upper)
                    if exch_type != token_key.exch_type:
                        continue
                    
                    # Get quantity (different field names for Position vs Holding)
                    quantity = item.net_quantity if is_position else item.quantity
                    
                    logger.debug(f"[TargetMonitor] Checking {item_type} {item.id} ({item.symbol}): Entry={item.avg_price:.2f}, LTP={ltp:.2f}, AP={item.activation_point}, SL={item.stop_loss_points}, BE={item.break_even_points}, TJ={item.trailing_jump}, Trailing={item.is_trailing_active}")
                    
                    await _process_position_update(db, item, ltp, token_key, is_position)
                except Exception as e:
                    logger.error(f"Error processing item {item.id}: {e}")
                    db.rollback()  # Rollback any failed transaction
                    continue
        
        except Exception as e:
            if "database is locked" not in str(e):
                logger.error(f"Error in trailing monitor for token {token_key}: {e}")
        finally:
            if db:
                try:
                    db.close()
                except Exception as e:
                    logger.error(f"Error closing database session: {e}")

def _get_active_positions_for_token(db: Session, token_key: TokenKey):
    """Get active positions AND holdings with per-token caching to reduce DB queries
    
    FIX #1: Per-token timestamp instead of global timestamp
    FIX #3: Clean up locks when no positions remain
    NEW: Also returns holdings with trailing parameters
    """
    global _active_positions_cache
    
    cache_key = f"{token_key.exch_type}_{token_key.token}"
    current_time = datetime.utcnow()
    
    # Check if cache is valid for THIS token
    if cache_key in _active_positions_cache:
        cache_entry = _active_positions_cache[cache_key]
        cache_age = (current_time - cache_entry["timestamp"]).total_seconds()
        
        if cache_age < CACHE_TTL_SECONDS:
            # Cache is still valid for this token
            position_ids = cache_entry.get("position_ids", set())
            holding_ids = cache_entry.get("holding_ids", set())
            
            results = []
            
            if position_ids:
                # Query positions with trailing parameters
                positions = db.query(Position).filter(
                    Position.id.in_(position_ids),
                    Position.net_quantity != 0,
                    ((Position.activation_point != None) | (Position.stop_loss_points != None))
                ).all()
                results.extend(positions)
            
            if holding_ids:
                # Query holdings with trailing parameters
                holdings = db.query(Holding).filter(
                    Holding.id.in_(holding_ids),
                    Holding.quantity > 0,
                    ((Holding.activation_point != None) | (Holding.stop_loss_points != None))
                ).all()
                results.extend(holdings)
            
            if not results:
                # No positions or holdings - clean up lock to prevent memory leak
                _token_locks.pop(cache_key, None)
            
            return results
    
    # Cache miss or expired - query database
    # Get positions with trailing parameters
    positions = db.query(Position).filter(
        Position.instrument_token == token_key.token,
        Position.net_quantity != 0,
        ((Position.activation_point != None) | (Position.stop_loss_points != None))
    ).all()
    
    # Get holdings with trailing parameters
    holdings = db.query(Holding).filter(
        Holding.instrument_token == token_key.token,
        Holding.quantity > 0,
        ((Holding.activation_point != None) | (Holding.stop_loss_points != None))
    ).all()
    
    # Combine results
    results = list(positions) + list(holdings)
    
    # Update cache with per-token timestamp
    if results:
        _active_positions_cache[cache_key] = {
            "position_ids": set(p.id for p in positions),
            "holding_ids": set(h.id for h in holdings),
            "timestamp": current_time
        }
    else:
        # No positions or holdings - remove from cache and clean up lock
        _active_positions_cache.pop(cache_key, None)
        _token_locks.pop(cache_key, None)
    
    return results

async def _process_position_update(db: Session, item, ltp: float, token_key: TokenKey, is_position: bool = True):
    """Process update for a single position or holding
    
    Args:
        item: Position or Holding object
        is_position: True if item is Position, False if Holding
    """
    should_close = False
    close_reason = None
    close_price = None
    
    # Get quantity (different field names for Position vs Holding)
    quantity = item.net_quantity if is_position else item.quantity
    is_long = quantity > 0
    
    # 1. Check Activation Point logic first (to update trailing SL if needed)
    if not should_close and item.activation_point is not None:
        logger.debug(f"[TargetMonitor] Checking activation point for {item.symbol}")
        close_result = await _check_activation_point(db, item, ltp, is_long, is_position)
        if close_result[0]:
            should_close, close_reason, close_price = close_result
            logger.info(f"[TargetMonitor] Activation point triggered for {item.symbol}: {close_reason}")
    
    # 2. Check Stop Loss hit (SL is in points from entry) - after trailing update
    if item.stop_loss_points is not None and not should_close:
        logger.debug(f"[TargetMonitor] Checking stop loss for {item.symbol}")
        close_result = _check_stop_loss(item, ltp, is_long)
        if close_result[0]:
            should_close, close_reason, close_price = close_result
            logger.info(f"[TargetMonitor] Stop loss triggered for {item.symbol}: {close_reason}")
    
    # Execute close if needed
    if should_close and close_price is not None:
        item_type = "position" if is_position else "holding"
        logger.info(f"[TargetMonitor] Closing {item_type} {item.id} ({item.symbol}): {close_reason}")
        await _close_position(db, item, close_price, close_reason, is_long, token_key, is_position)

def _check_stop_loss(item, ltp: float, is_long: bool):
    """Check if stop loss is hit"""
    # Ensure stop_loss_points is not None before comparison
    if item.stop_loss_points is None:
        return False, None, None
    
    if is_long:
        sl_price = item.avg_price - item.stop_loss_points
        if ltp <= sl_price:
            logger.info(f"[TargetMonitor] LONG Stop Loss HIT for {item.symbol}: SL={item.stop_loss_points:.2f} pts, SL_price={sl_price:.2f}, LTP={ltp:.2f}")
            return True, f"STOP_LOSS (SL={item.stop_loss_points:.2f} pts, price={sl_price:.2f}, LTP={ltp:.2f})", sl_price
    else:  # short
        sl_price = item.avg_price + item.stop_loss_points
        if ltp >= sl_price:
            # For shorts with trailing, stop_loss_points can be negative
            trailing_status = " [TRAILING]" if item.is_trailing_active else ""
            logger.info(f"[TargetMonitor] SHORT Stop Loss HIT for {item.symbol}: SL={item.stop_loss_points:.2f} pts, SL_price={sl_price:.2f}, LTP={ltp:.2f}{trailing_status}")
            return True, f"STOP_LOSS{trailing_status} (SL={item.stop_loss_points:.2f} pts, price={sl_price:.2f}, LTP={ltp:.2f})", sl_price
    
    return False, None, None

async def _check_activation_point(db: Session, item, ltp: float, is_long: bool, is_position: bool = True):
    """Check activation point logic
    
    FIX #2: Batch state changes and commit once
    """
    # Ensure activation_point is not None
    if item.activation_point is None:
        return False, None, None
    
    # Long: AP price = avg_price + AP points
    # Short: AP price = avg_price - AP points
    activation_price = item.avg_price + item.activation_point if is_long else item.avg_price - item.activation_point
    
    # Check if activation point is reached
    ap_reached = (is_long and ltp >= activation_price) or (not is_long and ltp <= activation_price)
    
    if not ap_reached:
        return False, None, None
    
    logger.info(f"[TargetMonitor] Activation Point REACHED for {item.symbol}: AP={item.activation_point} pts, AP_price={activation_price:.2f}, LTP={ltp:.2f}, TJ={item.trailing_jump}")
    
    # Case 4: TJ = 0 → Close at AP
    if item.trailing_jump is not None and item.trailing_jump == 0:
        logger.info(f"[TargetMonitor] Closing at AP (TJ=0) for {item.symbol}")
        return True, f"ACTIVATION_POINT (AP={item.activation_point} pts, TJ=0)", activation_price
    
    # Case 2: TJ is None/null → Move SL to BE (one-time action)
    elif item.trailing_jump is None and not item.is_trailing_active:
        if item.break_even_points is not None:
            # Batch state changes
            item.stop_loss_points = -item.break_even_points
            item.is_trailing_active = 1
            
            # Single commit for both changes
            try:
                db.commit()
                be_price = item.avg_price + item.break_even_points if is_long else item.avg_price - item.break_even_points
                logger.info(f"[TargetMonitor] {item.symbol}: Moved SL to BE={item.break_even_points} pts (price={be_price:.2f}, new SL points={item.stop_loss_points}, AP reached, TJ=None)")
                
                # Broadcast update to frontend
                loop = smart_stream_manager._loop
                if loop and loop.is_running():
                    asyncio.run_coroutine_threadsafe(
                        smart_stream_manager.broadcast_portfolio_update(item.user_id), 
                        loop
                    )
            except Exception as e:
                logger.error(f"Failed to commit BE move for {item.symbol}: {e}")
                db.rollback()
        
        # Return False to continue monitoring (not closing)
        return False, None, None
    
    # Case 3: TJ > 0 → Activate trailing
    elif item.trailing_jump is not None and item.trailing_jump > 0:
        logger.info(f"[TargetMonitor] Activating trailing for {item.symbol} with TJ={item.trailing_jump} pts")
        await _handle_trailing_activation(db, item, ltp, is_long, is_position)
        return False, None, None
    
    # Default: no action
    return False, None, None

async def _handle_trailing_activation(db: Session, item, ltp: float, is_long: bool, is_position: bool = True):
    """Handle trailing stop activation and updates
    
    FIX #2: Batch state changes and commit once per update
    
    For LONG positions:
    - trailing_high tracks the highest price reached
    - SL trails UP as price goes UP
    
    For SHORT positions:
    - trailing_high tracks the LOWEST price reached (misnomer but kept for compatibility)
    - SL trails DOWN as price goes DOWN
    """
    if not item.is_trailing_active:
        # First time activation - batch all state changes
        item.is_trailing_active = 1
        item.trailing_high = ltp  # For shorts, this tracks the LOW
        
        # Set initial trailing stop loss
        if is_long:
            new_sl_price = ltp - item.trailing_jump
            new_sl_points = item.avg_price - new_sl_price
        else:  # short
            new_sl_price = ltp + item.trailing_jump
            new_sl_points = new_sl_price - item.avg_price
        
        # Only update if new SL is better than current SL
        if item.stop_loss_points is None or (is_long and new_sl_points < item.stop_loss_points) or (not is_long and new_sl_points < item.stop_loss_points):
            item.stop_loss_points = new_sl_points
            log_msg = f"{item.symbol} ({'LONG' if is_long else 'SHORT'}): Trailing activated at LTP={ltp:.2f}, SL set to {new_sl_points:.2f} pts (price={new_sl_price:.2f}, AP={item.activation_point} pts, TJ={item.trailing_jump} pts)"
        else:
            log_msg = f"{item.symbol} ({'LONG' if is_long else 'SHORT'}): Trailing activated at LTP={ltp:.2f} (AP={item.activation_point} pts, TJ={item.trailing_jump} pts), keeping existing SL={item.stop_loss_points} pts"
        
        # Single commit for all changes
        try:
            db.commit()
            logger.info(log_msg)
            
            # Broadcast update to frontend
            loop = smart_stream_manager._loop
            if loop and loop.is_running():
                asyncio.run_coroutine_threadsafe(
                    smart_stream_manager.broadcast_portfolio_update(item.user_id), 
                    loop
                )
        except Exception as e:
            logger.error(f"Failed to commit trailing activation for {item.symbol}: {e}")
            db.rollback()
    else:
        # Update trailing high/low and stop loss
        if item.trailing_high is None:
            item.trailing_high = ltp
            try:
                db.commit()
            except Exception as e:
                logger.error(f"Failed to set trailing_high for {item.symbol}: {e}")
                db.rollback()
            return
        
        needs_update = False
        
        if is_long:
            # LONG: Trail UP when price goes UP
            if ltp > item.trailing_high:
                item.trailing_high = ltp
                new_sl_price = ltp - item.trailing_jump
                new_sl_points = item.avg_price - new_sl_price
                
                # Only update if new SL is better
                if item.stop_loss_points is None or new_sl_points < item.stop_loss_points:
                    item.stop_loss_points = new_sl_points
                    needs_update = True
                    log_msg = f"{item.symbol} (LONG): Trailing SL updated to {new_sl_points:.2f} pts (price={new_sl_price:.2f}, High={ltp:.2f}, TJ={item.trailing_jump})"
        else:  # short
            # SHORT: Trail DOWN when price goes DOWN
            if ltp < item.trailing_high:
                item.trailing_high = ltp
                new_sl_price = ltp + item.trailing_jump
                new_sl_points = new_sl_price - item.avg_price
                
                # Only update if new SL is better
                if item.stop_loss_points is None or new_sl_points < item.stop_loss_points:
                    item.stop_loss_points = new_sl_points
                    needs_update = True
                    log_msg = f"{item.symbol} (SHORT): Trailing SL updated to {new_sl_points:.2f} pts (price={new_sl_price:.2f}, Low={ltp:.2f}, TJ={item.trailing_jump})"
        
        # Single commit if update needed
        if needs_update:
            try:
                db.commit()
                logger.info(log_msg)
                
                # Broadcast update to frontend
                loop = smart_stream_manager._loop
                if loop and loop.is_running():
                    asyncio.run_coroutine_threadsafe(
                        smart_stream_manager.broadcast_portfolio_update(item.user_id), 
                        loop
                    )
            except Exception as e:
                logger.error(f"Failed to commit trailing update for {item.symbol}: {e}")
                db.rollback()

async def _close_position(db: Session, item, close_price: float, reason: str, is_long: bool, token_key: TokenKey, is_position: bool = True):
    """Close a position or holding by creating market order
    
    FIX #2: Batch all DB operations and commit once
    CRITICAL FIX: update_positions_on_trade commits internally, so we must handle it carefully
    
    QUANTITY CALCULATION:
    - For positions: item.net_quantity is stored in UNDERLYING UNITS (lots × lotsize)
    - For holdings: item.quantity is stored in UNDERLYING UNITS
    - trade.quantity must be in LOTS
    - For derivatives: qty_in_lots = quantity / lotsize
    - For equity: qty_in_lots = quantity (lotsize=1)
    """
    lotsize = get_lotsize(item.instrument_token)
    
    # Get quantity based on item type
    if is_position:
        quantity_in_units = abs(item.net_quantity)
    else:
        quantity_in_units = abs(item.quantity)
    
    # Convert to lots for order
    if lotsize > 1:
        qty_in_lots = quantity_in_units // lotsize
    else:
        qty_in_lots = quantity_in_units
    
    if qty_in_lots == 0:
        logger.warning(f"Cannot close {'position' if is_position else 'holding'} {item.id}: quantity in lots is 0 (qty={quantity_in_units}, lotsize={lotsize})")
        return
    
    side = 'SELL' if is_long else 'BUY'
    
    # For holdings, always use DELIVERY product type
    product_type = item.product_type if is_position else 'DELIVERY'
    
    try:
        # Create order
        order = Order(
            user_id=item.user_id,
            instrument_token=item.instrument_token,
            symbol=item.symbol,
            exch_seg=item.exch_seg,
            instrumenttype=item.instrumenttype,
            product_type=product_type,
            quantity=qty_in_lots,
            order_type='MARKET',
            side=side,
            price=close_price,
            status=OrderStatus.completed,
            average_price=close_price,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        db.add(order)
        db.commit()  # Must commit to get order.oid
        db.refresh(order)
        
        # Create trade
        trade = Trade(
            user_id=order.user_id,
            order_id=order.oid,
            instrument_token=order.instrument_token,
            symbol=order.symbol,
            exch_seg=order.exch_seg,
            instrumenttype=order.instrumenttype,
            product_type=order.product_type,
            quantity=order.quantity,
            order_type=order.order_type,
            side=order.side,
            price=close_price,
            invested=order.quantity * close_price * lotsize,
            created_at=datetime.utcnow()
        )
        db.add(trade)
        db.commit()  # Must commit to get trade.id
        db.refresh(trade)
        
        # Update position/holding - this function commits internally
        # We accept this because order and trade are already committed
        # If this fails, we have order+trade but position not updated
        # This is recoverable (position will be updated on next trade)
        update_positions_on_trade(db, trade)
        
        # Clear caches after successful operations
        if item.user_id in _portfolio_cache:
            del _portfolio_cache[item.user_id]
        
        cache_key = f"{token_key.exch_type}_{token_key.token}"
        if cache_key in _active_positions_cache:
            del _active_positions_cache[cache_key]
        
        # FIX #3: Clean up lock if no more positions for this token
        if cache_key not in _active_positions_cache:
            _token_locks.pop(cache_key, None)
        
        # Broadcast updates via WebSocket
        loop = smart_stream_manager._loop
        if loop and loop.is_running():
            asyncio.run_coroutine_threadsafe(
                smart_stream_manager.broadcast_portfolio_update(item.user_id), 
                loop
            )
        
        item_type = "position" if is_position else "holding"
        logger.info(f"{reason} triggered for {item.symbol} ({item_type}): Entry={item.avg_price:.2f}, LTP={close_price:.2f}, Created {side} order for {qty_in_lots} lots")
    
    except Exception as e:
        logger.error(f"Error closing {'position' if is_position else 'holding'} {item.id}: {e}")
        db.rollback()
        raise
