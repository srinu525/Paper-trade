#!/usr/bin/env python3
"""
Script to list all tables in the SQLite database.
"""

import os
import sys
import sqlite3

# Add project root to sys.path for imports
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

# Define DB_PATH as in recreate_db.py
DB_PATH = os.path.join(project_root, "data", "app.db")

def list_tables():
    if not os.path.exists(DB_PATH):
        print(f"Database file does not exist at {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Get all table names
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = cursor.fetchall()

    print(f"Tables in database {DB_PATH}:")
    for table in tables:
        print(f"  - {table[0]}")

    conn.close()

if __name__ == "__main__":
    list_tables()
