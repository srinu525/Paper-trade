import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from db import SessionLocal

def add_target_column():
    """Add target column to positions table with default value of 3"""
    db = SessionLocal()
    try:
        # Check if column exists
        result = db.execute(text("PRAGMA table_info(positions)"))
        columns = [row[1] for row in result]
        
        if 'target' not in columns:
            print("Adding target column to positions table...")
            db.execute(text("ALTER TABLE positions ADD COLUMN target REAL DEFAULT 3.0 NOT NULL"))
            db.commit()
            print("Target column added successfully!")
        else:
            print("Target column already exists.")
    except Exception as e:
        print(f"Error adding target column: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    add_target_column()
