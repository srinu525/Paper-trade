import sys
import os
import secrets

# Add the parent directory of 'scripts' to the Python path
# This allows imports from `core`, `models`, etc.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import SessionLocal
from models import User
from core.security import hash_password

def generate_api_key(email: str):
    """
    Generates a new API key for a user and saves its hash to the database.
    """
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if not user:
            print(f"Error: User with email '{email}' not found.")
            return

        # Generate a new API key
        api_key = f"sk_{secrets.token_urlsafe(32)}"
        
        # Hash the key and save it to the user
        user.api_key_hash = hash_password(api_key)
        db.commit()

        print(f"Successfully generated API key for {email}.")
        print(f"API Key: {api_key}")
        print("\nIMPORTANT: This is the only time you will see this key. Please save it in a secure location.")

    finally:
        db.close()

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python backend/scripts/generate_api_key.py <user_email>")
        sys.exit(1)

    user_email = sys.argv[1]
    generate_api_key(user_email)
