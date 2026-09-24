"""
Reset endpoint for clearing all trading data and resetting funds.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from db import get_db
from models import Order, Trade, Position, Holding, User, RealizedPnL, FundTransaction
from core.security import get_current_user

router = APIRouter()

@router.post("/reset")
async def reset_all_data(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Reset all trading data and funds for the current user."""
    try:
        user_id = current_user.id
        
        # Delete all user's trading data
        db.query(Order).filter(Order.user_id == user_id).delete()
        db.query(Trade).filter(Trade.user_id == user_id).delete()
        db.query(Position).filter(Position.user_id == user_id).delete()
        db.query(Holding).filter(Holding.user_id == user_id).delete()
        db.query(RealizedPnL).filter(RealizedPnL.user_id == user_id).delete()
        db.query(FundTransaction).filter(FundTransaction.user_id == user_id).delete()
        
        # Reset user's funds to default (100000)
        current_user.funds = 100000.0
        db.add(current_user)
        
        db.commit()
        
        return {
            "message": "All trading data reset successfully",
            "funds": current_user.funds
        }
        
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Reset failed: {str(e)}")