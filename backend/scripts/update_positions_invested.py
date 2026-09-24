#!/usr/bin/env python3

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db import SessionLocal
from models import Position

def update_positions_invested():
    db = SessionLocal()
    try:
        positions = db.query(Position).all()
        updated_count = 0
        for position in positions:
            if position.invested is None or position.invested == 0.0:
                position.invested = position.net_quantity * position.avg_price
                updated_count += 1
        db.commit()
        print(f"Updated invested field for {updated_count} positions.")
    except Exception as e:
        print(f"Error updating positions: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    update_positions_invested()
