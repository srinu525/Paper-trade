from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.security import get_current_user
from db import get_db
from models import User, TradingMode as TradingModeModel

class TradingModeUpdate(BaseModel):
    trading_mode: str

router = APIRouter()

@router.get("/trading-mode")
def get_trading_mode(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return the current trading mode for the user."""
    trading_mode_record = db.query(TradingModeModel).filter(TradingModeModel.user_id == user.id).first()
    if not trading_mode_record:
        # Create a default trading mode if one doesn't exist
        trading_mode_record = TradingModeModel(user_id=user.id, trading_mode="manual")
        db.add(trading_mode_record)
        db.commit()
        db.refresh(trading_mode_record)
    return {"trading_mode": trading_mode_record.trading_mode}

@router.put("/trading-mode")
def put_trading_mode(mode: TradingModeUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Update the trading mode for the current user."""
    if mode.trading_mode not in ["manual", "algo"]:
        raise HTTPException(status_code=400, detail="Invalid trading mode. Must be 'manual' or 'algo'.")

    trading_mode_record = db.query(TradingModeModel).filter(TradingModeModel.user_id == user.id).first()
    if not trading_mode_record:
        trading_mode_record = TradingModeModel(user_id=user.id, trading_mode=mode.trading_mode)
        db.add(trading_mode_record)
    else:
        trading_mode_record.trading_mode = mode.trading_mode
    db.commit()
    return {"ok": True}
