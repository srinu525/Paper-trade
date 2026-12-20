import os
import threading
import time
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from core.security import get_current_user
from db import SessionLocal
from models import DailyCandle
from services.angel_one_service import fetch_candles, refresh_session as refresh_angel_one_session

router = APIRouter()

# Small process-local cache for Angel-backed daily history so repeated chart
# loads / multiple sessions don't burn the broker's rate limit. Daily candles
# only change once per session, so a 10-minute TTL is safe.
_DAILY_CACHE_SECONDS = 600
_daily_cache = {}
_daily_cache_lock = threading.Lock()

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


class DailyHistoryRequest(BaseModel):
    exchange: str          # NSE / BSE / NFO / BFO / MCX
    symboltoken: str
    days: int = 365        # calendar days of history to return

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

def _load_local_daily_candles(token: str, exchange: str, days: int):
    """Return stored bhavcopy candles (NSE cash equities) newest-last.

    The scanner ingests one bhavcopy file per trading day, so this serves a
    full history with zero broker calls and therefore no Angel rate-limit risk.
    """
    db = SessionLocal()
    try:
        rows = (
            db.query(DailyCandle)
            .filter(
                DailyCandle.instrument_token == str(token),
                DailyCandle.exch_seg == exchange,
            )
            .order_by(DailyCandle.trade_date.desc())
            .limit(days)
            .all()
        )
    finally:
        db.close()
    rows.reverse()
    return [
        [
            f"{r.trade_date}T00:00:00+05:30",
            r.open_price,
            r.high_price,
            r.low_price,
            r.close_price,
            r.volume,
        ]
        for r in rows
    ]


@router.post("/ohlc/daily-history")
def get_daily_history(req: DailyHistoryRequest, current_user=Depends(get_current_user)):
    """Daily OHLCV for a watchlist instrument, preferring local bhavcopy data.

    NSE cash equities are already stored in `daily_candles` by the scanner, so
    they never touch Angel One's rate-limited historical API. Instruments the
    local store doesn't cover (F&O, BSE, indices) fall back to Angel One.
    """
    exchange = req.exchange.strip().upper()
    if exchange not in VALID_EXCHANGES:
        raise HTTPException(status_code=400, detail=f"Invalid exchange: {exchange}")
    days = max(1, min(int(req.days), INTERVAL_MAX_DAYS["ONE_DAY"]))

    local = _load_local_daily_candles(str(req.symboltoken), exchange, days)
    if local:
        return {
            "status": True,
            "source": "bhavcopy",
            "interval": "ONE_DAY",
            "exchange": exchange,
            "candles": local,
        }

    cache_key = f"angel:{exchange}:{req.symboltoken}:{days}"
    now = time.time()
    with _daily_cache_lock:
        hit = _daily_cache.get(cache_key)
    if hit and now - hit[0] < _DAILY_CACHE_SECONDS:
        return hit[1]

    to = datetime.now()
    frm = to - timedelta(days=days)
    fmt = "%Y-%m-%d %H:%M"
    data = fetch_candles(
        exchange=exchange,
        symboltoken=str(req.symboltoken),
        interval="ONE_DAY",
        fromdate=frm.strftime(fmt),
        todate=to.strftime(fmt),
    )
    result = {
        "status": True,
        "source": "angel",
        "interval": "ONE_DAY",
        "exchange": exchange,
        "candles": data.get("data") or [],
    }
    with _daily_cache_lock:
        _daily_cache[cache_key] = (now, result)
    return result


@router.post("/refresh-session")
async def refresh_session(current_user=Depends(get_current_user)):
    """Refresh Angel One API session"""
    try:
        refresh_angel_one_session()
        return {"status": True, "message": "Session refreshed successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
