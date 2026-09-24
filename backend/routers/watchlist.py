from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.security import get_current_user
from db import get_db
from models import User, Watchlist
from schemas import WatchlistBody

router = APIRouter()

@router.get("/watchlist")
def get_watchlist(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wl = db.query(Watchlist).filter(Watchlist.user_id == user.id).first()
    if not wl:
        wl = Watchlist(user_id=user.id, items="[]")
        db.add(wl)
        db.commit()
        db.refresh(wl)
    try:
        return {"items": json.loads(wl.items), "updated_at": wl.updated_at.isoformat() + "Z"}
    except Exception:
        return {"items": [], "updated_at": wl.updated_at.isoformat() + "Z"}

@router.put("/watchlist")
def put_watchlist(body: WatchlistBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if len(body.items) > 2000:
        raise HTTPException(status_code=400, detail="Too many items")
    wl = db.query(Watchlist).filter(Watchlist.user_id == user.id).first()
    if not wl:
        wl = Watchlist(user_id=user.id, items="[]")
        db.add(wl)
    wl.items = json.dumps(body.items, ensure_ascii=False)
    wl.updated_at = datetime.utcnow()
    db.commit()
    return {"ok": True, "updated_at": wl.updated_at.isoformat() + "Z"}
