from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func, case
from pydantic import BaseModel
from db import get_db
from models import User, Trade, Position
from core.security import get_current_user
from core.constants import product_display
from instruments import get_lotsize

router = APIRouter()

class UpdateTargetRequest(BaseModel):
    position_id: int
    target: float

class UpdateStopLossRequest(BaseModel):
    position_id: int
    stop_loss: float

class UpdateTrailingParamsRequest(BaseModel):
    position_id: int
    activation_point: float | None = None
    stop_loss_points: float | None = None
    break_even_points: float | None = None
    trailing_jump: float | None = None

@router.get("")
async def get_positions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Get positions from the Position table
    positions_query = db.query(Position).filter(
        Position.user_id == current_user.id,
        Position.net_quantity != 0
    ).all()

    # Batch load lotsizes to avoid N+1 queries
    tokens = {pos.instrument_token for pos in positions_query if pos.exch_seg == 'NFO'}
    lotsizes = {token: get_lotsize(token) for token in tokens}

    positions = []
    for pos in positions_query:
        lotsize = lotsizes.get(pos.instrument_token, 1) if pos.exch_seg == 'NFO' else 1
        positions.append({
            "id": pos.id,
            "instrument_token": pos.instrument_token,
            "symbol": pos.symbol,
            "exch_seg": pos.exch_seg,
            "instrumenttype": pos.instrumenttype,
            "product": product_display(pos.product_type),
            "quantity": pos.net_quantity,
            "avgPrice": pos.avg_price,
            "pnl": pos.unrealized_pnl,
            "target": pos.target,
            "stop_loss": pos.stop_loss,
            "activation_point": pos.activation_point,
            "stop_loss_points": pos.stop_loss_points,
            "break_even_points": pos.break_even_points,
            "trailing_jump": pos.trailing_jump,
            "is_trailing_active": pos.is_trailing_active,
            "trailing_high": pos.trailing_high,
            "lotsize": lotsize
        })

    return {"positions": positions}

@router.put("/target")
async def update_target(req: UpdateTargetRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    position = db.query(Position).filter(
        Position.user_id == current_user.id,
        Position.id == req.position_id
    ).first()
    
    if not position:
        raise HTTPException(status_code=404, detail="Position not found")
    
    position.target = req.target
    db.commit()
    
    return {"success": True, "target": position.target}

@router.put("/stop_loss")
async def update_stop_loss(req: UpdateStopLossRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    position = db.query(Position).filter(
        Position.user_id == current_user.id,
        Position.id == req.position_id
    ).first()
    
    if not position:
        raise HTTPException(status_code=404, detail="Position not found")
    
    position.stop_loss = req.stop_loss
    db.commit()
    
    return {"success": True, "stop_loss": position.stop_loss}

@router.put("/trailing")
async def update_trailing_params(req: UpdateTrailingParamsRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    position = db.query(Position).filter(
        Position.user_id == current_user.id,
        Position.id == req.position_id
    ).first()
    
    if not position:
        raise HTTPException(status_code=404, detail="Position not found")
    
    # Update fields if provided
    if req.activation_point is not None:
        position.activation_point = req.activation_point
    if req.stop_loss_points is not None:
        position.stop_loss_points = req.stop_loss_points
    if req.break_even_points is not None:
        position.break_even_points = req.break_even_points
    if req.trailing_jump is not None:
        position.trailing_jump = req.trailing_jump
    
    db.commit()
    
    return {
        "success": True,
        "activation_point": position.activation_point,
        "stop_loss_points": position.stop_loss_points,
        "break_even_points": position.break_even_points,
        "trailing_jump": position.trailing_jump
    }
