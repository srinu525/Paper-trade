from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from db import get_db
from models import User, Position, Holding, Order, OrderStatus, FundTransaction, RealizedPnL
from core.security import get_current_user
from services.settlement_service import get_total_settled_pnl
import time
from typing import Dict, Any
from datetime import timezone, timedelta

# IST timezone
IST = timezone(timedelta(hours=5, minutes=30))

# Simple cache for portfolio data
_portfolio_cache: Dict[int, Dict[str, Any]] = {}
_cache_timeout = 30  # Cache for 30 seconds (increased from 10 for better performance)

router = APIRouter()

@router.get("/summary")
async def get_portfolio_summary(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Check cache first
    cache_key = current_user.id
    current_time = time.time()
    
    if (cache_key in _portfolio_cache and 
        current_time - _portfolio_cache[cache_key].get('timestamp', 0) < _cache_timeout):
        cached_data = _portfolio_cache[cache_key].copy()
        del cached_data['timestamp']
        return cached_data
    DEFAULT_FUNDS = 1000000.0
    
    # Get positions and calculate P&L
    positions = db.query(Position).filter(
        Position.user_id == current_user.id,
        Position.net_quantity != 0
    ).all()
    
    # Get holdings and calculate P&L
    holdings = db.query(Holding).filter(
        Holding.user_id == current_user.id
    ).all()
    
    # Get pending orders that utilize funds
    pending_orders = db.query(Order).filter(
        Order.user_id == current_user.id,
        Order.status == OrderStatus.pending
    ).all()
    
    # Calculate invested amounts and P&L
    positions_invested = sum(abs(pos.invested) for pos in positions)
    holdings_invested = sum(abs(holding.invested) for holding in holdings)
    total_invested = positions_invested + holdings_invested
    
    # Calculate funds utilized by pending orders (not invested yet)
    pending_funds_utilized = sum(order.quantity * order.price for order in pending_orders)
    
    # Calculate total P&L (positions unrealized + holdings realized + settled P&L)
    positions_pnl = sum(pos.unrealized_pnl or 0 for pos in positions)
    holdings_pnl = sum(holding.realized_pnl or 0 for holding in holdings)
    settled_pnl = get_total_settled_pnl(db, current_user.id)
    total_pnl = positions_pnl + holdings_pnl + settled_pnl
    
    # Calculate funds (add settled P&L to available funds)
    funds_available = DEFAULT_FUNDS - total_invested - pending_funds_utilized + settled_pnl
    current_value = total_invested + total_pnl
    
    result = {
        "total_invested": total_invested,
        "positions_invested": positions_invested,
        "holdings_invested": holdings_invested,
        "pending_funds_utilized": pending_funds_utilized,
        "total_pnl": total_pnl,
        "positions_pnl": positions_pnl,
        "holdings_pnl": holdings_pnl,
        "settled_pnl": settled_pnl,
        "funds_available": funds_available,
        "current_value": current_value,
        "default_funds": DEFAULT_FUNDS
    }
    
    # Cache the result
    _portfolio_cache[cache_key] = result.copy()
    _portfolio_cache[cache_key]['timestamp'] = current_time
    
    return result

@router.get("/pending-orders")
async def get_pending_orders(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get all pending orders for the current user"""
    pending_orders = db.query(Order).filter(
        Order.user_id == current_user.id,
        Order.status == OrderStatus.pending
    ).all()
    
    return [
        {
            "oid": order.oid,
            "symbol": order.symbol,
            "side": order.side,
            "quantity": order.quantity,
            "price": order.price,
            "order_type": order.order_type,
            "funds_utilized": order.quantity * order.price,
            "created_at": order.created_at
        } for order in pending_orders
    ]

@router.get("/fund-transactions")
async def get_fund_transactions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get fund transaction history for the current user"""
    transactions = db.query(FundTransaction).filter(
        FundTransaction.user_id == current_user.id
    ).order_by(FundTransaction.created_at.desc()).limit(50).all()
    
    return [
        {
            "id": t.id,
            "transaction_type": t.transaction_type,
            "amount": t.amount,
            "description": t.description,
            "reference_id": t.reference_id,
            "created_at": t.created_at
        } for t in transactions
    ]

@router.get("/realized-pnl")
async def get_realized_pnl(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get realized P&L records for the current user"""
    records = db.query(RealizedPnL).filter(
        RealizedPnL.user_id == current_user.id
    ).order_by(RealizedPnL.created_at.desc()).all()
    
    total_profit = sum(r.realized_pnl for r in records if r.realized_pnl > 0)
    total_loss = sum(r.realized_pnl for r in records if r.realized_pnl < 0)
    
    return {
        "records": [
            {
                "id": r.id,
                "symbol": r.symbol,
                "exchange": r.exchange,
                "product": r.product,
                "quantity": r.quantity,
                "buy_avg": r.buy_avg,
                "sell_avg": r.sell_avg,
                "realized_pnl": r.realized_pnl,
                "created_at": r.created_at.replace(tzinfo=timezone.utc).astimezone(IST).isoformat()
            } for r in records
        ],
        "summary": {
            "total_profit": total_profit,
            "total_loss": total_loss,
            "net_pnl": total_profit + total_loss
        }
    }