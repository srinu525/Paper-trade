import os
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from core.security import get_current_user
from services.angel_one_service import fetch_candles, refresh_session as refresh_angel_one_session

router = APIRouter()

# Max days per request for each interval (per Angel One docs)
INTERVAL_MAX_DAYS = {
    "ONE_MINUTE": 30,
    "THREE_MINUTE": 60,
    "FIVE_MINUTE": 100,
    "TEN_MINUTE": 100,
    "FIFTEEN_MINUTE": 200,
    "THIRTY_MINUTE": 200,
    "ONE_HOUR": 400,
    "ONE_DAY": 2000,
}

VALID_EXCHANGES = {"NSE", "NFO", "BSE", "BFO", "MCX"}

class CandleRequest(BaseModel):
    exchange: str          # NSE / NFO / BSE / BFO / MCX
    symboltoken: str
    interval: str          # ONE_MINUTE ... ONE_DAY
    fromdate: str = ""     # "yyyy-MM-dd hh:mm" (optional, defaults to maxDays window)
    todate: str = ""       # "yyyy-MM-dd hh:mm" (optional, defaults to now)

def _clamp_dates(fromdate: str, todate: str, max_days: int):
    """Fill/format dates and clamp the window to the API's max days limit."""
    fmt = "%Y-%m-%d %H:%M"
    now = datetime.now()
    to = datetime.strptime(todate, fmt) if todate else now
    frm = datetime.strptime(fromdate, fmt) if fromdate else (to - timedelta(days=max_days))
    if (to - frm) > timedelta(days=max_days):
        frm = to - timedelta(days=max_days)
    return frm.strftime(fmt), to.strftime(fmt)

@router.post("/ohlc/candles")
def get_candles(req: CandleRequest, current_user=Depends(get_current_user)):
    """Fetch historical candle data for a watchlist instrument via Angel One Historical API.

    Defined as a sync endpoint so the blocking rate-limit/cooldown waits inside
    `fetch_candles` run in a threadpool and never hold up the asyncio event loop.
    """
    exchange = req.exchange.strip().upper()
    interval = req.interval.strip().upper()
    if exchange not in VALID_EXCHANGES:
        raise HTTPException(status_code=400, detail=f"Invalid exchange: {exchange}")
    if interval not in INTERVAL_MAX_DAYS:
        raise HTTPException(status_code=400, detail=f"Invalid interval: {interval}")

    fromdate, todate = _clamp_dates(req.fromdate, req.todate, INTERVAL_MAX_DAYS[interval])
    data = fetch_candles(
        exchange=exchange,
        symboltoken=str(req.symboltoken),
        interval=interval,
        fromdate=fromdate,
        todate=todate,
    )
    candles = data.get("data") or []
    return {"status": True, "candles": candles, "interval": interval, "exchange": exchange}

@router.post("/refresh-session")
async def refresh_session(current_user=Depends(get_current_user)):
    """Refresh Angel One API session"""
    try:
        refresh_angel_one_session()
        return {"status": True, "message": "Session refreshed successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
