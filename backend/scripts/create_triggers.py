"""
Database triggers to automatically update portfolio when orders/trades change
"""
from sqlalchemy import text
from db import engine

def create_portfolio_update_triggers():
    """Create database triggers for automatic portfolio updates"""
    
    # Trigger to update portfolio when order status changes to completed
    trigger_sql = """
    CREATE TRIGGER IF NOT EXISTS update_portfolio_on_order_complete
    AFTER UPDATE OF status ON orders
    WHEN NEW.status = 'completed' AND OLD.status != 'completed'
    BEGIN
        -- This will be handled by the application layer
        -- Just mark that portfolio needs refresh
        UPDATE users SET last_activity = datetime('now') WHERE id = NEW.user_id;
    END;
    """
    
    # Trigger to update portfolio when trades are inserted
    trade_trigger_sql = """
    CREATE TRIGGER IF NOT EXISTS update_portfolio_on_trade
    AFTER INSERT ON trades
    BEGIN
        -- Mark user for portfolio refresh
        UPDATE users SET last_activity = datetime('now') WHERE id = NEW.user_id;
    END;
    """
    
    with engine.connect() as conn:
        conn.execute(text(trigger_sql))
        conn.execute(text(trade_trigger_sql))
        conn.commit()
        print("Portfolio update triggers created successfully")

if __name__ == "__main__":
    create_portfolio_update_triggers()