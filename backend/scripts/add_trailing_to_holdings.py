#!/usr/bin/env python3
"""
Add trailing stop-loss columns to holdings table.
This enables target monitoring for delivery holdings after settlement.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db import engine
from sqlalchemy import text
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def add_trailing_columns():
    """Add trailing stop-loss columns to holdings table"""
    
    columns_to_add = [
        ("activation_point", "FLOAT"),
        ("stop_loss_points", "FLOAT"),
        ("break_even_points", "FLOAT"),
        ("trailing_jump", "FLOAT"),
        ("trailing_high", "FLOAT"),
        ("is_trailing_active", "INTEGER DEFAULT 0"),
    ]
    
    with engine.connect() as conn:
        for column_name, column_type in columns_to_add:
            try:
                # Check if column exists
                result = conn.execute(text("PRAGMA table_info(holdings)"))
                columns = [row[1] for row in result]
                
                if column_name not in columns:
                    logger.info(f"Adding column {column_name} to holdings table...")
                    conn.execute(text(f"ALTER TABLE holdings ADD COLUMN {column_name} {column_type}"))
                    conn.commit()
                    logger.info(f"✅ Added {column_name}")
                else:
                    logger.info(f"⏭️  Column {column_name} already exists")
                    
            except Exception as e:
                logger.error(f"❌ Error adding column {column_name}: {e}")
                raise
    
    logger.info("✅ All trailing columns added successfully!")

if __name__ == "__main__":
    logger.info("Adding trailing stop-loss columns to holdings table...")
    add_trailing_columns()
    logger.info("Migration complete!")
