import sys
import os
from sqlalchemy import create_engine, inspect, text

# Add the parent directory of 'scripts' to the Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import SQLALCHEMY_DATABASE_URL

def add_api_key_hash_column():
    """
    Checks if the 'api_key_hash' column exists in the 'users' table
    and adds it if it does not.
    """
    engine = create_engine(SQLALCHEMY_DATABASE_URL)
    
    with engine.connect() as connection:
        inspector = inspect(engine)
        columns = inspector.get_columns('users')
        column_names = [c['name'] for c in columns]
        
        if 'api_key_hash' in column_names:
            print("INFO: Column 'api_key_hash' already exists in 'users' table.")
            return

        print("Column 'api_key_hash' not found. Adding it to the 'users' table...")
        try:
            # Use raw SQL for ALTER TABLE, as SQLAlchemy ORM doesn't directly support it
            # without a migration framework like Alembic.
            with connection.begin(): # Starts a transaction
                connection.execute(text('ALTER TABLE users ADD COLUMN api_key_hash VARCHAR(255)'))
                connection.execute(text('CREATE UNIQUE INDEX ix_users_api_key_hash ON users (api_key_hash)'))
            
            print("SUCCESS: Successfully added the 'api_key_hash' column and a unique index.")
        except Exception as e:
            print(f"ERROR: An error occurred while altering the table: {e}")
            print("Please ensure you have permissions to alter the table.")

if __name__ == "__main__":
    add_api_key_hash_column()
