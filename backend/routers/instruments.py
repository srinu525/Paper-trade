from __future__ import annotations

import os
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from logzero import logger

from core.config import settings
from instruments import InstrumentsCache, search_symbols
from schemas import HealthResponse, Kind
from services.smart_stream import manager

router = APIRouter()

# One cache instance for the process
_cache = InstrumentsCache(
    csv_path=settings.INSTRUMENTS_CSV,
    url=settings.OPENAPI_SCRIP_URL,
)

@router.get("/health", response_model=HealthResponse)
def health():
    exists = os.path.exists(_cache.csv_path)
    return HealthResponse(
        ok=True,
        time=datetime.utcnow().isoformat() + "Z",
        csv=_cache.csv_path,
        exists=exists,
        updated_at=_cache.csv_mtime_iso() if exists else "",
    )

@router.post("/download-symbols")
def download_symbols():
    try:
        _cache.refresh(force=True)
        # Force smart stream reconnection to ensure fresh connection
        manager.force_reconnect()
        return {"ok": True, "csv": _cache.csv_path, "updated_at": _cache.csv_mtime_iso()}
    except Exception as e:
        logger.exception("Manual download failed")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/refresh-symbols")
def refresh_symbols():
    """Refresh symbols and reconnect smart stream"""
    try:
        _cache.refresh(force=True)
        # Force smart stream reconnection
        manager.force_reconnect()
        return {"ok": True, "message": "Symbols refreshed and smart stream reconnected", "csv": _cache.csv_path, "updated_at": _cache.csv_mtime_iso()}
    except Exception as e:
        logger.exception("Refresh failed")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/reconnect-stream")
def reconnect_stream():
    """Reconnect smart stream only"""
    try:
        manager.force_reconnect()
        return {"ok": True, "message": "Smart stream reconnected"}
    except Exception as e:
        logger.exception("Reconnect failed")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/symbols")
def symbols(
    q: str = Query("", description="Search text (>=2 chars recommended)"),
    kind: Kind = Kind.equity,
    exch: str = Query("", description="NSE/BSE for equity; NFO/BFO for derivatives"),
    limit: int = Query(50, ge=1, le=10000),
):
    if not os.path.exists(_cache.csv_path):
        raise HTTPException(status_code=404, detail="Instruments not found. Call POST /download-symbols first.")
    try:
        items = search_symbols(_cache.csv_path, q=q, kind=kind.value, exch=exch, limit=limit)
        return {"count": len(items), "items": items, "csv_updated_at": _cache.csv_mtime_iso()}
    except Exception as e:
        logger.exception("Search failed")
        raise HTTPException(status_code=500, detail=str(e))
