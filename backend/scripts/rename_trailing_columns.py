"""
Rename trailing columns from *_price to *_points
"""
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import SessionLocal, engine
from sqlalchemy import text

def rename_trailing_columns():
    db = SessionLocal()
    try:
        with engine.connect() as conn:
            # Check if old columns exist
            result = conn.execute(text("PRAGMA table_info(positions)"))
            existing_columns = {row[1] for row in result}
            
            # SQLite doesn't support RENAME COLUMN directly in older versions
            # We need to check if the new columns already exist
            
            if 'stop_loss_price' in existing_columns and 'stop_loss_points' not in existing_columns:
                # Copy data from old column to new column
                conn.execute(text("ALTER TABLE positions ADD COLUMN stop_loss_points FLOAT"))
                conn.execute(text("UPDATE positions SET stop_loss_points = stop_loss_price"))
                print("✓ Created stop_loss_points column and copied data")
            elif 'stop_loss_points' in existing_columns:
                print("✓ stop_loss_points column already exists")
            
            if 'break_even_price' in existing_columns and 'break_even_points' not in existing_columns:
                conn.execute(text("ALTER TABLE positions ADD COLUMN break_even_points FLOAT"))
                conn.execute(text("UPDATE positions SET break_even_points = break_even_price"))
                print("✓ Created break_even_points column and copied data")
            elif 'break_even_points' in existing_columns:
                print("✓ break_even_points column already exists")
            
            conn.commit()
            
            print("\n✓ Column renaming complete!")
            print("Note: Old columns (stop_loss_price, break_even_price) are kept for backward compatibility")
            print("You can manually drop them later if needed")
            
    except Exception as e:
        print(f"Error renaming columns: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    rename_trailing_columns()
