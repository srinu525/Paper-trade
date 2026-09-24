#!/usr/bin/env python3
"""
Script to list records from a specified table in the SQLite database.
Usage: python list_records.py <table_name>
"""

import os
import sys
import argparse
from sqlalchemy.orm import sessionmaker

# Add project root to sys.path for imports
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from db import engine, Base
from models import User, Watchlist, Instrument, UserPreferences, Order, Trade, Position, Holding

# Map table names to model classes
TABLE_MODELS = {
    'users': User,
    'watchlists': Watchlist,
    'instruments': Instrument,
    'user_preferences': UserPreferences,
    'orders': Order,
    'trades': Trade,
    'positions': Position,
    'holdings': Holding,
}

def list_records(table_name):
    if table_name not in TABLE_MODELS:
        print(f"Unknown table: {table_name}")
        print(f"Available tables: {', '.join(TABLE_MODELS.keys())}")
        return

    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()

    try:
        model = TABLE_MODELS[table_name]
        records = session.query(model).all()

        if not records:
            print(f"No records found in table '{table_name}'.")
            return

        print(f"Records in table '{table_name}':")
        print("-" * 50)

        # Get column names from the model
        columns = [column.name for column in model.__table__.columns]

        # Print header
        print(" | ".join(f"{col:<15}" for col in columns))
        print("-" * (len(columns) * 18))

        # Print records
        for record in records:
            row = []
            for col in columns:
                value = getattr(record, col)
                # Format datetime and float values
                if hasattr(value, 'strftime'):
                    value = value.strftime('%Y-%m-%d %H:%M:%S')
                elif isinstance(value, float):
                    value = f"{value:.2f}"
                row.append(str(value)[:15])  # Truncate long values
            print(" | ".join(f"{val:<15}" for val in row))

    except Exception as e:
        print(f"Error querying table '{table_name}': {e}")
    finally:
        session.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="List records from a database table.")
    parser.add_argument("table_name", help="Name of the table to list records from")
    args = parser.parse_args()

    list_records(args.table_name)
