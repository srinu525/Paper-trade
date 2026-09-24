"""
Script to recreate the SQLite database schema from the current SQLAlchemy models.
WARNING: This will delete the existing database file and all data.

Usage:
    python backend/scripts/recreate_db.py
"""

import os
import sys
import pathlib
from sqlalchemy import create_engine

# Add project root to sys.path for imports
project_root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project_root))

from db import Base
import models  # Import models to register with Base metadata

import os

from core.config import settings

def recreate_database():
    # Delete existing database file if it exists
    if os.path.exists(settings.DB_PATH):
        print(f"Deleting existing database file: {settings.DB_PATH}")
        os.remove(settings.DB_PATH)

    # Create new engine and create all tables
    engine = create_engine(f"sqlite:///{settings.DB_PATH}", echo=True)
    print("Creating new database schema...")
    Base.metadata.create_all(engine)
    print("Database schema created successfully.")

if __name__ == "__main__":
    recreate_database()
