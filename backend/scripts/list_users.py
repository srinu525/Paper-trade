import sys
import os

# Add the parent directory of 'scripts' to the Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import SessionLocal
from models import User

def list_users():
    """
    Lists all users in the database with their email and whether they have an API key.
    """
    db = SessionLocal()
    try:
        users = db.query(User).all()
        
        if not users:
            print("No users found in the database.")
            return
        
        print(f"\nFound {len(users)} user(s):\n")
        print(f"{'ID':<5} {'Email':<30} {'Has API Key':<15}")
        print("-" * 50)
        
        for user in users:
            has_key = "Yes" if user.api_key_hash else "No"
            print(f"{user.id:<5} {user.email:<30} {has_key:<15}")
        
        print("\nTo generate an API key for a user, run:")
        print("python backend/scripts/generate_api_key.py <user_email>")
        
    finally:
        db.close()

if __name__ == "__main__":
    list_users()
