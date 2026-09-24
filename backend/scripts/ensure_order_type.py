#!/usr/bin/env python3
"""
Ensure the orders table has the 'order_type' column. Safe to run multiple times.
Run from project root or backend directory:
  python backend\scripts\ensure_order_type.py
"""
import sys
import pathlib
import sqlite3

# Try to import settings from backend.core.config when running from project root
# or from core.config when running from backend dir.
ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    # try backend package layout
    from core.config import settings
except Exception:
    try:
        from backend.core.config import settings
    except Exception as e:
        print('Failed to import settings:', e)
        sys.exit(1)

db_path = settings.DB_PATH
print('Using DB path:', db_path)

conn = sqlite3.connect(db_path)
cur = conn.cursor()
cur.execute("PRAGMA table_info('orders')")
cols = [r[1] for r in cur.fetchall()]
print('orders columns:', cols)
if 'order_type' not in cols:
    print('Adding order_type column...')
    cur.execute("ALTER TABLE orders ADD COLUMN order_type TEXT")
    conn.commit()
    print('order_type added')
else:
    print('order_type already exists')
conn.close()
