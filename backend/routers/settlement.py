from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from db import get_db
from models import User, Position, Holding
from core.security import get_current_user
from core.constants import is_delivery_product
from datetime import datetime, timezone
from services.smart_stream import manager as smart_stream_manager
import asyncio
import logging

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/settle-positions")
async def settle_positions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Settle all delivery positions to holdings for the current user.
    Also cleans up zero-quantity positions.
    """
    try:
        # First, clean up zero-quantity positions
        zero_positions = db.query(Position).filter(
            Position.user_id == current_user.id,
            Position.net_quantity == 0
        ).all()
        
        cleaned_count = 0
        if zero_positions:
            logger.info(f"Cleaning up {len(zero_positions)} zero-quantity positions")
            for pos in zero_positions:
                db.delete(pos)
                cleaned_count += 1
            db.commit()
        
        # Get all delivery positions for this user
        delivery_positions = [
            p for p in db.query(Position).filter(
                Position.user_id == current_user.id,
                Position.net_quantity != 0
            ).all() 
            if is_delivery_product(p.product_type)
        ]

        if not delivery_positions and cleaned_count == 0:
            return {
                "message": "No positions to settle or clean up",
                "settled_count": 0,
                "cleaned_count": 0
            }

        logger.info(f"Found {len(delivery_positions)} delivery positions to settle for user {current_user.id}")

        settled_count = 0
        settled_symbols = []
        
        for position in delivery_positions:
            try:
                logger.info(f"Settling position: {position.symbol}, qty={position.net_quantity}")
                
                # Check if holding already exists
                existing_holding = db.query(Holding).filter(
                    Holding.user_id == current_user.id,
                    Holding.instrument_token == position.instrument_token,
                    Holding.product_type == position.product_type
                ).first()

                if existing_holding:
                    # Merge with existing holding
                    abs_qty = abs(position.net_quantity)
                    total_quantity = existing_holding.quantity + abs_qty
                    total_invested = existing_holding.invested + (abs_qty * position.avg_price)
                    avg_price = total_invested / total_quantity if total_quantity != 0 else 0

                    existing_holding.quantity = total_quantity
                    existing_holding.avg_price = avg_price
                    existing_holding.invested = total_invested
                    existing_holding.current_value = total_invested
                    
                    # Copy trailing parameters if position has them and holding doesn't
                    if position.activation_point is not None and existing_holding.activation_point is None:
                        existing_holding.activation_point = position.activation_point
                        existing_holding.stop_loss_points = position.stop_loss_points
                        existing_holding.break_even_points = position.break_even_points
                        existing_holding.trailing_jump = position.trailing_jump
                        existing_holding.trailing_high = position.trailing_high
                        existing_holding.is_trailing_active = position.is_trailing_active
                    
                    existing_holding.updated_at = datetime.now(timezone.utc)
                    logger.info(f"Merged with existing holding: {position.symbol}")
                else:
                    # Create new holding
                    abs_qty = abs(position.net_quantity)
                    holding = Holding(
                        user_id=current_user.id,
                        instrument_token=position.instrument_token,
                        symbol=position.symbol,
                        exch_seg=position.exch_seg,
                        instrumenttype=position.instrumenttype,
                        product_type=position.product_type,
                        quantity=abs_qty,
                        avg_price=position.avg_price,
                        invested=abs_qty * position.avg_price,
                        current_value=abs_qty * position.avg_price,
                        realized_pnl=0.0,
                        activation_point=position.activation_point,
                        stop_loss_points=position.stop_loss_points,
                        break_even_points=position.break_even_points,
                        trailing_jump=position.trailing_jump,
                        trailing_high=position.trailing_high,
                        is_trailing_active=position.is_trailing_active,
                        created_at=datetime.now(timezone.utc)
                    )
                    db.add(holding)
                    logger.info(f"Created new holding: {position.symbol}")

                # Remove the position
                db.delete(position)
                db.commit()
                
                settled_count += 1
                settled_symbols.append(position.symbol)
                
            except Exception as e:
                logger.error(f"Error settling position {position.symbol}: {e}")
                db.rollback()
                continue

        # Broadcast portfolio update
        try:
            loop = smart_stream_manager._loop
            if loop and loop.is_running():
                asyncio.run_coroutine_threadsafe(
                    smart_stream_manager.broadcast_portfolio_update(current_user.id),
                    loop
                )
                logger.info(f"Broadcasted portfolio update for user {current_user.id}")
        except Exception as e:
            logger.error(f"Failed to broadcast portfolio update: {e}")

        return {
            "message": f"Successfully settled {settled_count} positions to holdings and cleaned up {cleaned_count} zero-quantity positions",
            "settled_count": settled_count,
            "cleaned_count": cleaned_count,
            "settled_symbols": settled_symbols
        }

    except Exception as e:
        logger.error(f"Error in settle_positions: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
