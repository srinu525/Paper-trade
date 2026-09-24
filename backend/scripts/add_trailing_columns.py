"""
Add new trailing stop-loss columns to positions table
"""
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import SessionLocal, engine
from sqlalchemy import text

def add_trailing_columns():
    db = SessionLocal()
    try:
        # Add new columns
        with engine.connect() as conn:
            # Check if columns exist before adding
            result = conn.execute(text("PRAGMA table_info(positions)"))
            existing_columns = {row[1] for row in result}
            
            if 'activation_point' not in existing_columns:
                conn.execute(text("ALTER TABLE positions ADD COLUMN activation_point FLOAT"))
                print("✓ Added activation_point column")
            
            if 'stop_loss_price' not in existing_columns:
                conn.execute(text("ALTER TABLE positions ADD COLUMN stop_loss_price FLOAT"))
                print("✓ Added stop_loss_price column")
            
            if 'break_even_price' not in existing_columns:
                conn.execute(text("ALTER TABLE positions ADD COLUMN break_even_price FLOAT"))
                print("✓ Added break_even_price column")
            
            if 'trailing_jump' not in existing_columns:
                conn.execute(text("ALTER TABLE positions ADD COLUMN trailing_jump FLOAT"))
                print("✓ Added trailing_jump column")
            
            if 'trailing_high' not in existing_columns:
                conn.execute(text("ALTER TABLE positions ADD COLUMN trailing_high FLOAT"))
                print("✓ Added trailing_high column")
            
            if 'is_trailing_active' not in existing_columns:
                conn.execute(text("ALTER TABLE positions ADD COLUMN is_trailing_active INTEGER DEFAULT 0"))
                print("✓ Added is_trailing_active column")
            
            conn.commit()
            print("\n✓ All trailing columns added successfully!")
            
    except Exception as e:
        print(f"Error adding columns: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    add_trailing_columns()
