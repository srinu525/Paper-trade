from __future__ import annotations

from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from core.security import create_access_token, get_current_user, hash_password, verify_password
from db import get_db
from models import User, Watchlist
from schemas import RegisterBody, TokenResponse

router = APIRouter()

@router.post("/register", response_model=TokenResponse)
def register(body: RegisterBody, db: Session = Depends(get_db)):
    email = body.email.lower().strip()
    if len(body.password) < 6:
        raise HTTPException(status_code=400, detail="Password too short")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    
    token = create_access_token(email)
    user = User(
        email=email, 
        password_hash=hash_password(body.password),
        session_token=token,
        last_activity=datetime.utcnow()
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    
    # Create empty watchlist for the user
    wl = Watchlist(user_id=user.id, items="[]")
    db.add(wl)
    db.commit()
    
    return TokenResponse(access_token=token)

@router.post("/login", response_model=TokenResponse)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    email = form_data.username.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    
    token = create_access_token(email)
    
    # Update session info
    user.session_token = token
    user.last_activity = datetime.utcnow()
    db.commit()
    
    return TokenResponse(access_token=token)

@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "email": user.email}

@router.post("/logout")
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Manual logout - clears session and resets all user data to defaults"""
    try:
        # Clear session
        user.session_token = None
        user.last_activity = None
        
        # Reset all user data to defaults
        from .models import OrderFormData, AlgoConfig, TradingMode, Watchlist
        
        # Reset form data
        form_data = db.query(OrderFormData).filter(OrderFormData.user_id == user.id).first()
        if form_data:
            db.delete(form_data)
        
        # Reset algo config
        algo_config = db.query(AlgoConfig).filter(AlgoConfig.user_id == user.id).first()
        if algo_config:
            db.delete(algo_config)
        
        # Reset trading mode to manual
        trading_mode = db.query(TradingMode).filter(TradingMode.user_id == user.id).first()
        if trading_mode:
            trading_mode.is_algo_mode = "false"
        else:
            trading_mode = TradingMode(user_id=user.id, is_algo_mode="false")
            db.add(trading_mode)
        
        # Clear watchlist
        watchlist = db.query(Watchlist).filter(Watchlist.user_id == user.id).first()
        if watchlist:
            watchlist.items = "[]"
        
        db.commit()
        return {"message": "Logged out successfully. All settings reset to defaults."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Logout failed: {str(e)}")
