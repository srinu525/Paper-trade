from sqlalchemy.orm import Session
from models import Position, Holding, FundTransaction, RealizedPnL
from db import get_db
from datetime import datetime

def settle_position_pnl(db: Session, user_id: int, position: Position, closing_price: float, closed_quantity: int = None, prev_quantity: int = None):
    """Settle P&L for a position when one or more lots are closed.

    Args:
        db: DB session
        user_id: id of the user
        position: Position ORM instance (current state may be pre- or post-update)
        closing_price: price at which the close occurred
        closed_quantity: number of lots closed (positive integer). If None, treat as full close.
        prev_quantity: position.net_quantity before the trade; used to determine direction. If None, uses position.net_quantity.
    """
    if prev_quantity is None:
        prev_quantity = position.net_quantity

    if closed_quantity is None:
        closed_quantity = abs(prev_quantity)

    if closed_quantity <= 0:
        return 0.0

    # Determine whether this is a long close (SELL) or short close (BUY)
    if prev_quantity > 0:
        # Closing a long position by selling
        buy_avg = position.avg_price
        sell_avg = closing_price
        realized_pnl = (sell_avg - buy_avg) * closed_quantity
        # Reduce net quantity
        position.net_quantity = prev_quantity - closed_quantity
    else:
        # Closing a short position by buying
        buy_avg = closing_price
        sell_avg = position.avg_price
        realized_pnl = (sell_avg - buy_avg) * (-1) * closed_quantity if prev_quantity < 0 else 0.0
        # For prev_quantity < 0, realized_pnl should be (position.avg_price - closing_price) * closed_quantity
        if prev_quantity < 0:
            realized_pnl = (position.avg_price - closing_price) * closed_quantity
        position.net_quantity = prev_quantity + closed_quantity

    # Create RealizedPnL record
    pnl_record = RealizedPnL(
        user_id=user_id,
        symbol=position.symbol,
        exchange=position.exch_seg,
        product=position.product_type,
        quantity=closed_quantity,
        buy_avg=buy_avg,
        sell_avg=sell_avg,
        realized_pnl=realized_pnl
    )
    db.add(pnl_record)

    # Create fund transaction
    transaction = FundTransaction(
        user_id=user_id,
        transaction_type="settlement",
        amount=realized_pnl,
        description=f"Position settlement: {position.symbol} ({closed_quantity} @ {closing_price})",
        reference_id=f"pos_{position.id}"
    )
    db.add(transaction)

    # Update position fields; if fully closed, reset avg_price and trailing parameters
    if position.net_quantity == 0:
        position.unrealized_pnl = 0
        position.avg_price = 0.0
        # Reset all trailing parameters to avoid carrying over old values to new positions
        position.activation_point = None
        position.stop_loss_points = None
        position.break_even_points = None
        position.trailing_jump = None
        position.trailing_high = None
        position.is_trailing_active = 0
    position.invested = position.net_quantity * position.avg_price
    position.updated_at = datetime.utcnow()

    db.commit()
    return realized_pnl

def settle_holding_pnl(db: Session, user_id: int, holding: Holding, selling_price: float, quantity_sold: int):
    """Settle P&L when holdings are sold"""
    if quantity_sold > holding.quantity:
        raise ValueError("Cannot sell more than available quantity")
    
    # Calculate realized P&L for sold quantity
    pnl = (selling_price - holding.avg_price) * quantity_sold
    
    # Create detailed P&L record for all transactions
    pnl_record = RealizedPnL(
        user_id=user_id,
        symbol=holding.symbol,
        exchange=holding.exch_seg,
        product=holding.product_type,
        quantity=quantity_sold,
        buy_avg=holding.avg_price,
        sell_avg=selling_price,
        realized_pnl=pnl
    )
    db.add(pnl_record)
    
    # Create fund transaction
    transaction = FundTransaction(
        user_id=user_id,
        transaction_type="settlement",
        amount=pnl,
        description=f"Holding sale: {holding.symbol} ({quantity_sold} @ {selling_price})",
        reference_id=f"hold_{holding.id}"
    )
    db.add(transaction)
    
    # Update holding quantity
    holding.quantity -= quantity_sold
    holding.invested = holding.quantity * holding.avg_price
    
    # Remove holding if fully sold
    if holding.quantity == 0:
        db.delete(holding)
    
    db.commit()
    return pnl

def get_total_settled_pnl(db: Session, user_id: int) -> float:
    """Get total settled P&L from fund transactions"""
    result = db.query(FundTransaction).filter(
        FundTransaction.user_id == user_id,
        FundTransaction.transaction_type == "settlement"
    ).all()
    
    return sum(t.amount for t in result)