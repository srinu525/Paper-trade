#!/usr/bin/env python3

import sys
import os
import sqlite3
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db import SessionLocal
from models import Position

def add_invested_column():
    # Get database path from settings
    from core.config import settings
    db_path = settings.DB_PATH

    # Connect to SQLite database
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        # Check if invested column exists
        cursor.execute("PRAGMA table_info(positions)")
        columns = [column[1] for column in cursor.fetchall()]

        if 'invested' not in columns:
            print("Adding invested column to positions table...")
            cursor.execute("ALTER TABLE positions ADD COLUMN invested FLOAT DEFAULT 0.0")
            conn.commit()
            print("Invested column added successfully.")
        else:
            print("Invested column already exists.")

        # Update invested values for existing positions
        db = SessionLocal()
        try:
            positions = db.query(Position).all()
            updated_count = 0
            for position in positions:
                position.invested = position.net_quantity * position.avg_price
                updated_count += 1
            db.commit()
            print(f"Updated invested field for {updated_count} positions.")
        except Exception as e:
            print(f"Error updating positions: {e}")
            db.rollback()
        finally:
            db.close()

    except Exception as e:
        print(f"Error: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    add_invested_column()
