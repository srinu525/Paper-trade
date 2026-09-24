#!/usr/bin/env python3
"""
Migration script to add stop_loss column to positions table if it doesn't exist.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import Column, Float, inspect, text
from db import engine, Base
from models import Position

def add_stop_loss_column():
    """Add stop_loss column to positions table if it doesn't exist."""
    inspector = inspect(engine)
    
    # Check if positions table exists
    if 'positions' not in inspector.get_table_names():
        print("Positions table does not exist yet. Creating tables...")
        Base.metadata.create_all(engine)
        print("Tables created successfully!")
        return
    
    # Check if stop_loss column already exists
    columns = [col['name'] for col in inspector.get_columns('positions')]
    
    if 'stop_loss' in columns:
        print("stop_loss column already exists in positions table")
        return
    
    # Add the stop_loss column
    print("Adding stop_loss column to positions table...")
    with engine.connect() as conn:
        # For SQLite
        if 'sqlite' in str(engine.url):
            conn.execute(text('ALTER TABLE positions ADD COLUMN stop_loss FLOAT NOT NULL DEFAULT 2.0'))
        # For PostgreSQL
        elif 'postgresql' in str(engine.url):
            conn.execute(text('ALTER TABLE positions ADD COLUMN stop_loss FLOAT NOT NULL DEFAULT 2.0'))
        # For MySQL
        elif 'mysql' in str(engine.url):
            conn.execute(text('ALTER TABLE positions ADD COLUMN stop_loss FLOAT NOT NULL DEFAULT 2.0'))
        
        conn.commit()
    
    print("stop_loss column added successfully!")

if __name__ == "__main__":
    add_stop_loss_column()
