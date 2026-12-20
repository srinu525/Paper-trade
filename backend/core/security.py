import bcrypt
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from datetime import datetime, timedelta
from typing import Optional
from fastapi import Depends, HTTPException
from sqlalchemy import update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from .config import settings
from db import get_db
from models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

SESSION_TIMEOUT_SECONDS = 6 * 3600
# Don't write to SQLite on every API call. An activity timestamp accurate to a
# few minutes is plenty, and this keeps reads from fighting the scanner over the
# single writer lock.
ACTIVITY_TOUCH_SECONDS = 5 * 60


def _touch_activity(db: Session, user: User) -> None:
    """Best-effort last_activity update; never fail the request because of it."""
    try:
        db.execute(
            update(User)
            .where(User.id == user.id)
            .values(last_activity=datetime.utcnow())
        )
        db.commit()
    except OperationalError:
        # Another process (scanner/backfill) holds the write lock. The session
        # is still valid; just skip this activity write and try again later.
        db.rollback()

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
        if time_diff.total_seconds() > SESSION_TIMEOUT_SECONDS:
            # Clear session data
            user.session_token = None
            try:
                db.commit()
            except OperationalError:
                db.rollback()
            return None

    # Update last activity at most once every few minutes
    now = datetime.utcnow()
    if not user.last_activity or (now - user.last_activity).total_seconds() >= ACTIVITY_TOUCH_SECONDS:
        _touch_activity(db, user)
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
        if time_diff.total_seconds() > SESSION_TIMEOUT_SECONDS:
            # Clear session data
            user.session_token = None
            try:
                db.commit()
            except OperationalError:
                db.rollback()
            raise HTTPException(status_code=401, detail="Session expired. Please login again.")

    # Update last activity at most once every few minutes
    now = datetime.utcnow()
    if not user.last_activity or (now - user.last_activity).total_seconds() >= ACTIVITY_TOUCH_SECONDS:
        _touch_activity(db, user)
    return user
