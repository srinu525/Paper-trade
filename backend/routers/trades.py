from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from db import get_db
from models import Trade, User
from core.security import get_current_user
from core.constants import product_display
from instruments import get_lotsize

router = APIRouter()

@router.get("", response_model=List[dict])
@router.get("/", response_model=List[dict])
def get_trades(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    trades = db.query(Trade).filter(Trade.user_id == current_user.id).order_by(Trade.created_at.desc()).all()
    
    # Batch load lotsizes to avoid N+1 queries
    tokens = {trade.instrument_token for trade in trades}
    lotsizes = {token: get_lotsize(token) for token in tokens}
    
    return [
        {
            "id": trade.id,
            "order_id": trade.order_id,
            "instrument_token": trade.instrument_token,
            "symbol": trade.symbol,
            "exch_seg": trade.exch_seg,
            "instrumenttype": trade.instrumenttype,
            "product_type": product_display(trade.product_type),
            "quantity": trade.quantity * lotsizes.get(trade.instrument_token, 1),
            "order_type": trade.order_type,
            "side": trade.side,
            "price": trade.price,
            "invested": trade.invested,
            "created_at": trade.created_at.isoformat() if trade.created_at else None,
        }
        for trade in trades
    ]
