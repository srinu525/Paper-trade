from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from pydantic import BaseModel
from db import get_db
from models import User, Holding
from core.security import get_current_user
from core.constants import product_display
from instruments import get_lotsize

router = APIRouter()

class UpdateHoldingTrailingRequest(BaseModel):
    activation_point: float | None = None
    stop_loss_points: float | None = None
    break_even_points: float | None = None
    trailing_jump: float | None = None

@router.get("")
async def get_holdings(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    holdings = db.query(Holding).filter(Holding.user_id == current_user.id).all()
    
    # Batch load lotsizes to avoid N+1 queries
    tokens = {h.instrument_token for h in holdings}
    lotsizes = {token: get_lotsize(token) for token in tokens}
    
    return {"holdings": [
        {
            "id": h.id,
            "instrument_token": h.instrument_token,
            # compatibility keys expected by frontend
            "symboltoken": str(h.instrument_token),
            "symbol": h.symbol,
            "exch_seg": h.exch_seg,
            "exchange": h.exch_seg,
            "instrumenttype": h.instrumenttype,
            "product_type": product_display(h.product_type),
            "quantity": h.quantity,
            "avg_price": h.avg_price,
            "invested": h.invested,
            "current_value": h.current_value,
            "realized_pnl": h.realized_pnl,
            "lotsize": lotsizes.get(h.instrument_token, 1),
            # Trailing stop-loss parameters
            "activation_point": h.activation_point,
            "stop_loss_points": h.stop_loss_points,
            "break_even_points": h.break_even_points,
            "trailing_jump": h.trailing_jump,
            "trailing_high": h.trailing_high,
            "is_trailing_active": h.is_trailing_active,
        } for h in holdings
    ]}


@router.patch("/{holding_id}/trailing")
async def update_holding_trailing(
    holding_id: int,
    req: UpdateHoldingTrailingRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update trailing stop-loss parameters for a holding"""
    holding = db.query(Holding).filter(
        Holding.id == holding_id,
        Holding.user_id == current_user.id
    ).first()
    
    if not holding:
        raise HTTPException(status_code=404, detail="Holding not found")
    
    # Update trailing parameters
    if req.activation_point is not None:
        holding.activation_point = req.activation_point
    if req.stop_loss_points is not None:
        holding.stop_loss_points = req.stop_loss_points
    if req.break_even_points is not None:
        holding.break_even_points = req.break_even_points
    if req.trailing_jump is not None:
        holding.trailing_jump = req.trailing_jump
    
    db.commit()
    db.refresh(holding)
    
    # Trigger subscription update for target monitoring
    from services.smart_stream import manager as smart_stream_manager
    import asyncio
    loop = asyncio.get_event_loop()
    if loop and loop.is_running():
        asyncio.run_coroutine_threadsafe(
            smart_stream_manager.subscribe_position_tokens(),
            loop
        )
    
    return {"message": "Trailing parameters updated", "holding_id": holding_id}
