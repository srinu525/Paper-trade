import bcrypt
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from datetime import datetime, timedelta
from typing import Optional
from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session
from .config import settings
from db import get_db
from models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

def hash_password(p: str) -> str: return bcrypt.hashpw(p.encode("utf-8")[:72], bcrypt.gensalt()).decode("utf-8")
def verify_password(p: str, hashed: str) -> bool: return bcrypt.checkpw(p.encode("utf-8")[:72], hashed.encode("utf-8"))

def create_access_token(subject: str, expires_minutes: int = settings.ACCESS_TOKEN_EXPIRE_MINUTES) -> str:
    expire = datetime.utcnow() + timedelta(minutes=expires_minutes)
    token = jwt.encode({"sub": subject, "exp": expire}, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return token

def verify_token(token: str) -> dict:
    """Verify JWT token and return payload"""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

def get_current_user_optional(db: Session = Depends(get_db), token: str = Depends(oauth2_scheme)) -> Optional[User]:
    """Get current user if token is valid, otherwise return None"""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        email: Optional[str] = payload.get("sub")
        if not email:
            return None
    except JWTError:
        return None

    user = db.query(User).filter(User.email == email).first()
    if not user:
        return None

    # Check if session is still valid (6 hours)
    if user.last_activity:
        time_diff = datetime.utcnow() - user.last_activity
        if time_diff.total_seconds() > 6 * 3600:  # 6 hours in seconds
            # Clear session data
            user.session_token = None
            db.commit()
            return None

    # Update last activity
    user.last_activity = datetime.utcnow()
    db.commit()
    return user

def get_current_user(db: Session = Depends(get_db), token: str = Depends(oauth2_scheme)) -> User:
    creds_exc = HTTPException(status_code=401, detail="Session expired. Please login again.")
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        email: Optional[str] = payload.get("sub")
        if not email:
            raise creds_exc
    except JWTError:
        raise creds_exc

    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise creds_exc

    # Check if session is still valid (6 hours)
    if user.last_activity:
        time_diff = datetime.utcnow() - user.last_activity
        if time_diff.total_seconds() > 6 * 3600:  # 6 hours in seconds
            # Clear session data
            user.session_token = None
            db.commit()
            raise HTTPException(status_code=401, detail="Session expired. Please login again.")

    # Update last activity
    user.last_activity = datetime.utcnow()
    db.commit()
    return user
