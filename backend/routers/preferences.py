from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Dict

from core.security import get_current_user
from db import get_db
from models import User, UserPreferences

class PreferencesUpdate(BaseModel):
    preferences: Dict[str, str]

router = APIRouter()

@router.get("/preferences")
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return all preferences for the current user as a dict."""
    prefs = db.query(UserPreferences).filter(UserPreferences.user_id == user.id).all()
    return {"preferences": {p.key: p.value for p in prefs}}

@router.put("/preferences")
def put_preferences(prefs: PreferencesUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Upsert multiple preferences in a single request.

    Expected body: { "preferences": { "orderForm_transactionType": "BUY", ... } }
    """
    for key, value in prefs.preferences.items():
        pref_record = db.query(UserPreferences).filter(UserPreferences.user_id == user.id, UserPreferences.key == key).first()
        if not pref_record:
            pref_record = UserPreferences(user_id=user.id, key=key, value=value)
            db.add(pref_record)
        else:
            pref_record.value = value
    db.commit()
    return {"ok": True}
