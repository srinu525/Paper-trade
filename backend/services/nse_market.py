"""
NSE market data integration.

Fetches the public NSE "live analysis" tables used by nseindia.com market-data
pages and stores daily snapshots in SQLite (kept for 10 days by default).

Endpoints (from the publication pages):
  - 52-Week High    /api/live-analysis-data-52weekhighstock
  - 52-Week Low     /api/live-analysis-data-52weeklowstock
  - Upper/Lower Band Hitters /api/live-analysis-price-band-hitter
  - Most Active     /api/live-analysis-most-active-securities?index=volume
  - Volume Gainers  /api/live-analysis-volume-gainers
  - Top Gainers/Losers /api/live-analysis-variations?index=gainers|loosers

NSE requires a valid browser-like session (cookies) before the JSON endpoints
respond, so we keep a shared requests.Session and refresh its cookies every hour.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import threading
import time as _time
from datetime import date, datetime

import pandas as pd
import requests

from db import SessionLocal
from models import NseMarketSnapshot

logger = logging.getLogger(__name__)

NSE_BASE = "https://www.nseindia.com"
NSE_HOME = f"{NSE_BASE}/"
NSE_MARKET_REF = f"{NSE_BASE}/market-data/most-active-equities"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)

HISTORY_DAYS = 10
CACHE_SECONDS = 60
SESSION_REFRESH_SECONDS = 3600

# ---------------------------------------------------------------------------
# Daily bhavcopy (whole-equity-market CSV published after close on nsearchives).
# One file per trading day, no per-symbol requests -> no API rate limits.
# ---------------------------------------------------------------------------
BHAV_BASE = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{}.csv"
_bhav_http = None


def _bhav_session() -> requests.Session:
    global _bhav_http
    if _bhav_http is None:
        _bhav_http = requests.Session()
        _bhav_http.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"})
    return _bhav_http


def fetch_bhavcopy(trade_date: str):
    """Fetch NSE daily bhavcopy for a date (YYYY-MM-DD).

    Returns a list of EQ-series rows (symbol, ohlc, close, volume, turnover in
    lakhs) or None when the file is not available (holiday / not yet published).
    """
    try:
        d = datetime.strptime(trade_date, "%Y-%m-%d")
    except ValueError:
        return None
    url = BHAV_BASE.format(d.strftime("%d%m%Y"))
    try:
        resp = _bhav_session().get(url, timeout=30)
    except requests.exceptions.RequestException as e:
        logger.warning("Bhavcopy fetch failed for %s: %s", trade_date, e)
        return None
    if resp.status_code != 200:
        return None
    try:
        df = pd.read_csv(io.StringIO(resp.content.decode("latin-1")))
    except Exception as e:
        logger.warning("Bhavcopy parse failed for %s: %s", trade_date, e)
        return None
    df.columns = [str(c).strip().upper() for c in df.columns]
    if "SYMBOL" not in df.columns or "CLOSE_PRICE" not in df.columns:
        return None
    rows = []
    for _, r in df.iterrows():
        if str(r.get("SERIES", "")).strip() != "EQ":
            continue
        try:
            rows.append({
                "symbol": str(r["SYMBOL"]).strip().upper(),
                "trade_date": datetime.strptime(str(r["DATE1"]).strip(), "%d-%b-%Y").strftime("%Y-%m-%d"),
                "open": float(r["OPEN_PRICE"]),
                "high": float(r["HIGH_PRICE"]),
                "low": float(r["LOW_PRICE"]),
                "close": float(r["CLOSE_PRICE"]),
                "volume": float(r.get("TTL_TRD_QNTY", r.get("TTL_TRADED_QTY", 0)) or 0),
                "turnover_lacs": float(r.get("TURNOVER_LACS", 0) or 0),
            })
        except (TypeError, ValueError, KeyError):
            continue
    return rows

def _parse_number(value) -> float:
    """Convert an NSE display value to an absolute number.

    Live-analysis endpoints return values like "145.30 Cr", "6,453.11 Cr",
    "26.62 L" or plain numbers. The UI formatters expect absolute rupees /
    counts, so drop separators and expand the unit suffix.
    """
    if value is None or isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().replace(",", "").replace("\u00a0", "")
    if not s or s == "-":
        return 0.0
    multiplier = 1.0
    upper = s.upper()
    for suffix, mult in (("CR", 1e7), ("L", 1e5), ("K", 1e3)):
        if upper.endswith(suffix):
            multiplier = mult
            s = s[:-len(suffix)].strip()
            break
    try:
        return float(s) * multiplier
    except ValueError:
        return 0.0


def _normalize_rows(rows):
    """Normalize money/volume fields to numbers so all tables format alike."""
    if not isinstance(rows, list):
        return rows
    pairs = (
        ("turnover", "turnovercsv"),
        ("totalTradedVol", "totalTradedVolcsv"),
        ("totalTradedValue", "totalTradedValuecsv"),
        ("totalTradedVolume", "totalTradedVolumecsv"),
        ("volume", None),
        ("trade_quantity", None),
    )
    for row in rows:
        if not isinstance(row, dict):
            continue
        for key, raw_key in pairs:
            if key not in row:
                continue
            raw = row.get(raw_key) if raw_key else None
            row[key] = _parse_number(raw) if raw not in (None, "", "-") else _parse_number(row[key])
    return rows


# slug -> (api path, extractor, display label)
def _extract_data(resp):
    return resp.get("data", []) if isinstance(resp, dict) else []


def _extract_band(side):
    def extract(resp):
        return resp.get(side, {}).get("AllSec", {}).get("data", []) if isinstance(resp, dict) else []
    return extract


def _extract_variations(index):
    def extract(resp):
        return resp.get(index, {}).get("data", []) if isinstance(resp, dict) else []
    return extract


# Valid "index" slices for the Gainers/Losers variations endpoint (site default is NIFTY).
VARIATION_INDEXES = ["NIFTY", "BANKNIFTY", "NIFTYNEXT50", "SecGtr20", "SecLwr20", "FOSec", "allSec"]
VARIATION_INDEX_LABELS = {
    "NIFTY": "NIFTY 50",
    "BANKNIFTY": "BANK NIFTY",
    "NIFTYNEXT50": "NIFTY NEXT 50",
    "SecGtr20": "Securities > Rs 20",
    "SecLwr20": "Securities < Rs 20",
    "FOSec": "F&O Securities",
    "allSec": "All Securities",
}


MARKETS = {
    "52week_high": ("/api/live-analysis-data-52weekhighstock", _extract_data, "52-Week High"),
    "52week_low": ("/api/live-analysis-data-52weeklowstock", _extract_data, "52-Week Low"),
    "upper_band_hitters": ("/api/live-analysis-price-band-hitter", _extract_band("upper"), "Upper Band Hitters"),
    "lower_band_hitters": ("/api/live-analysis-price-band-hitter", _extract_band("lower"), "Lower Band Hitters"),
    "most_active": ("/api/live-analysis-most-active-securities?index=volume", _extract_data, "Most Active Equities"),
    "volume_gainers": ("/api/live-analysis-volume-gainers", _extract_data, "Volume Gainers"),
    "gainers": ("/api/live-analysis-variations?index=gainers", _extract_variations("NIFTY"), "Top Gainers"),
    "losers": ("/api/live-analysis-variations?index=loosers", _extract_variations("NIFTY"), "Top Losers"),
}

_lock = threading.Lock()
_session = None
_session_created = 0.0
_cache = {}  # slug -> (timestamp, rows)


def _get_session() -> requests.Session:
    global _session, _session_created
    now = _time.time()
    with _lock:
        if _session is not None and (now - _session_created) < SESSION_REFRESH_SECONDS:
            return _session
        s = requests.Session()
        s.headers.update({
            "User-Agent": USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/json,*/*",
        })
        # Bootstrap cookies: the homepage and a market-data page set the cookies
        # that the JSON API endpoints require.
        for url in (NSE_HOME, NSE_MARKET_REF):
            try:
                s.get(url, timeout=15)
            except Exception:
                continue
        _session = s
        _session_created = now
        return _session


def _normalize_variation_index(index: str | None) -> str:
    """Map a user-supplied index to NSE's exact key (case-insensitive)."""
    up = {k.upper(): k for k in VARIATION_INDEXES}
    return up.get((index or "NIFTY").upper(), "NIFTY")


def fetch_one(data_type: str, force: bool = False, index: str | None = None) -> dict:
    """Fetch a single market table (cached for CACHE_SECONDS). Returns rows list.

    For gainers/losers, `index` selects the slice (NIFTY, BANKNIFTY, ... allSec).
    Defaults to NIFTY to match what nseindia.com shows by default.
    """
    if data_type not in MARKETS:
        raise KeyError(f"Unknown market data type: {data_type}")

    is_variation = data_type in ("gainers", "losers")
    idx = None
    if is_variation:
        idx = _normalize_variation_index(index)
        cache_key = f"{data_type}|{idx}"
    else:
        cache_key = data_type

    now = _time.time()
    with _lock:
        if not force and _cache.get(cache_key) and now - _cache[cache_key][0] < CACHE_SECONDS:
            return _cache[cache_key][1]

    path, extractor, _label = MARKETS[data_type]
    session = _get_session()
    resp = session.get(
        f"{NSE_BASE}{path}",
        headers={"Referer": NSE_MARKET_REF},
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json()
    if is_variation:
        rows = payload.get(idx, {}).get("data", []) if isinstance(payload, dict) else []
    else:
        rows = extractor(payload)

    rows = _normalize_rows(rows)

    with _lock:
        _cache[cache_key] = (now, rows)
    return rows


def fetch_all(force: bool = False) -> dict:
    """Fetch all market tables. Returns {slug: rows}."""
    result = {}
    for slug in MARKETS:
        try:
            result[slug] = fetch_one(slug, force=force)
        except Exception as e:
            logger.warning("NSE fetch failed for %s: %s", slug, e)
            result[slug] = []
    return result


def get_market_status(force: bool = False) -> dict:
    """Return NSE's own market clock/status (authoritative IST time)."""
    now = _time.time()
    with _lock:
        if not force and _cache.get("__status__") and now - _cache["__status__"][0] < CACHE_SECONDS:
            return _cache["__status__"][1]
    session = _get_session()
    try:
        resp = session.get(
            f"{NSE_BASE}/api/marketStatus",
            headers={"Referer": NSE_HOME},
            timeout=20,
        )
        resp.raise_for_status()
        state = resp.json().get("marketState", [])
    except Exception as e:
        logger.warning("NSE market status fetch failed: %s", e)
        state = []
    cm = next((m for m in state if m.get("market") == "Capital Market"), (state[0] if state else {}))
    out = {
        "market": cm.get("market", "Capital Market"),
        "market_status": cm.get("marketStatus"),
        "trade_date": cm.get("tradeDate"),  # NSE IST clock, e.g. "22-Sep-2026 13:56"
        "message": cm.get("marketStatusMessage"),
        "index_last": cm.get("last"),
        "index_change": cm.get("variation"),
        "index_pct": cm.get("percentChange"),
    }
    with _lock:
        _cache["__status__"] = (now, out)
    return out


def list_available_types() -> dict:
    """Return slug -> label mapping."""
    return {slug: label for slug, (_p, _e, label) in MARKETS.items()}


# ---------------------------------------------------------------------------
# Persistence (daily snapshots)
# ---------------------------------------------------------------------------

def store_snapshot(data_type: str, rows: list, trade_date: str | None = None) -> None:
    trade_date = trade_date or date.today().isoformat()
    payload = json.dumps(rows, ensure_ascii=False, default=str)
    db = SessionLocal()
    try:
        snap = (
            db.query(NseMarketSnapshot)
            .filter_by(data_type=data_type, trade_date=trade_date)
            .first()
        )
        if snap is None:
            snap = NseMarketSnapshot(data_type=data_type, trade_date=trade_date, data=payload)
            db.add(snap)
        else:
            snap.data = payload
        snap.fetched_at = datetime.utcnow()
        db.commit()
    finally:
        db.close()


def store_all_snapshots(force: bool = True) -> dict:
    """Fetch all tables and persist today's snapshot for each. Returns counts."""
    data = fetch_all(force=force)
    today = date.today().isoformat()
    counts = {}
    for slug, rows in data.items():
        store_snapshot(slug, rows, today)
        counts[slug] = len(rows)
    logger.info("NSE snapshot stored for %s: %s", today, counts)
    return {"date": today, "counts": counts}


def missing_types_today() -> list:
    today = date.today().isoformat()
    return missing_types_for(today)


def missing_types_for(trade_date: str) -> list:
    db = SessionLocal()
    try:
        existing = set(
            r[0]
            for r in db.query(NseMarketSnapshot.data_type)
            .filter_by(trade_date=trade_date)
            .all()
        )
    finally:
        db.close()
    return [slug for slug in MARKETS if slug not in existing]


async def try_initial_snapshot() -> None:
    """Run once at startup (in a thread) if today's snapshot is incomplete."""
    try:
        missing = missing_types_today()
        if not missing:
            return
        await asyncio.to_thread(store_all_snapshots, True)
    except Exception as e:
        logger.warning("Initial NSE snapshot failed: %s", e)


def get_history(data_type: str, days: int = HISTORY_DAYS) -> list:
    """Return stored snapshots for the last `days` trading dates (oldest first)."""
    limit = max(1, min(int(days), 30))
    db = SessionLocal()
    try:
        rows = (
            db.query(NseMarketSnapshot)
            .filter_by(data_type=data_type)
            .order_by(NseMarketSnapshot.trade_date.desc())
            .limit(limit)
            .all()
        )
        out = []
        for r in reversed(rows):
            try:
                data = json.loads(r.data or "[]")
            except Exception:
                data = []
            out.append({
                "date": r.trade_date,
                "count": len(data),
                "data": data,
                "fetched_at": (r.fetched_at.isoformat() + "Z") if r.fetched_at else None,
            })
        return out
    finally:
        db.close()


def prune_history(keep: int = HISTORY_DAYS) -> int:
    """Delete snapshots older than `keep` days so the DB doesn't grow unbounded."""
    db = SessionLocal()
    try:
        # Keep the most recent `keep` distinct dates overall, remove everything older.
        recent_dates = [
            r[0]
            for r in db.query(NseMarketSnapshot.trade_date)
            .distinct()
            .order_by(NseMarketSnapshot.trade_date.desc())
            .limit(keep)
            .all()
        ]
        if not recent_dates:
            return 0
        deleted = (
            db.query(NseMarketSnapshot)
            .filter(NseMarketSnapshot.trade_date.notin_(recent_dates))
            .delete(synchronize_session=False)
        )
        db.commit()
        return deleted
    finally:
        db.close()