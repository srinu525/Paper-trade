"""
Strong-uptrend equity scanner.

Daily candles for the NSE cash-equity universe are ingested from NSE's public
bhavcopy files (one CSV per trading day, published after close on
nsearchives.nseindia.com). This avoids Angel One's rate-limited historical API
entirely: a full 500-day backfill is a few hundred file downloads instead of
thousands of per-symbol requests, and the daily incremental update is a single
file.

The scanner ranks every symbol on momentum, price structure and volume:

  - Trend            EMA20 > EMA50 > EMA200, close above EMA20
  - Structure        close within ~5% of the rolling 252-session high and
                     making higher highs (close > 20-sessions-ago > 40-sessions-ago)
  - Strength         RSI(14) in [55, 75]; relative strength vs the market > 1
                     over 3 and 6 months. The market benchmark is the median
                     return of the most-liquid stocks (NIFTY history is not
                     reachable programmatically).
  - Liquidity        avg 20-session turnover >= threshold (default Rs 5 Cr/day)
  - Confirmation     last session green with volume >= 1.5x prior-20 average

Every criterion sums into a 0-100 score; the scheduler runs a full pass after
market close and persists the ranked list in `scanner_results` (exposed via
GET /scanner/results). Ingested bhavcopy dates are tracked in `bhavcopy_log`
so re-runs only fetch what is missing.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import statistics
import time
from datetime import date, datetime, timedelta

import pandas as pd
from sqlalchemy import func
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from core.config import settings
from db import SessionLocal
from instruments import _load_df
from models import BhavcopyLog, DailyCandle, ScannerResult
from services.nse_market import fetch_bhavcopy

logger = logging.getLogger(__name__)


def _date_str(d: date) -> str:
    return d.strftime("%Y-%m-%d")


# ---------------------------------------------------------------------------
# Universe
# ---------------------------------------------------------------------------

def build_universe(max_symbols: int | None = None) -> list[dict]:
    """NSE cash-equity instruments (symbol ends with -EQ) from the scrip master."""
    csv_path = settings.INSTRUMENTS_CSV
    if not os.path.exists(csv_path):
        return []
    df = _load_df(csv_path)
    eq = df[
        (df["exch_seg"] == "NSE")
        & (df["instrumenttype"].isin(["", "EQ"]))
        & (df["symbol"].str.upper().str.endswith("-EQ", na=False))
    ].drop_duplicates(subset=["token"])
    rows = eq.sort_values(["symbol"]).to_dict(orient="records")
    if max_symbols:
        rows = rows[: int(max_symbols)]
    return [
        {"token": str(r.get("token", "")), "symbol": str(r.get("symbol", "")), "name": str(r.get("name", ""))}
        for r in rows
        if r.get("token")
    ]


def build_symbol_map() -> dict:
    """Map bhavcopy SYMBOL (e.g. RELIANCE) -> Angel instrument dict."""
    csv_path = settings.INSTRUMENTS_CSV
    if not os.path.exists(csv_path):
        return {}
    df = _load_df(csv_path)
    eq = df[
        (df["exch_seg"] == "NSE")
        & (df["instrumenttype"].isin(["", "EQ"]))
        & (df["symbol"].str.upper().str.endswith("-EQ", na=False))
    ].drop_duplicates(subset=["token"])
    mapping = {}
    for r in eq.to_dict(orient="records"):
        sym = str(r.get("symbol", "")).strip()
        base = sym[:-3].strip().upper() if sym.upper().endswith("-EQ") else sym.strip().upper()
        if not base or not str(r.get("token", "")):
            continue
        inst = {"token": str(r["token"]), "symbol": sym, "name": str(r.get("name", ""))}
        mapping.setdefault(base, inst)
    return mapping


# ---------------------------------------------------------------------------
# Candle ingestion (NSE bhavcopy)
# ---------------------------------------------------------------------------

def _log_day(trade_date: str, row_count: int) -> None:
    db = SessionLocal()
    try:
        rec = db.query(BhavcopyLog).filter_by(trade_date=trade_date).first()
        if rec is None:
            rec = BhavcopyLog(trade_date=trade_date, row_count=row_count)
            db.add(rec)
        else:
            rec.row_count = row_count
        _commit_with_retry(db, f"log {trade_date}")
    finally:
        db.close()


def _commit_with_retry(db, label: str, attempts: int = 6, delay: float = 3.0) -> None:
    """Commit swallowing transient SQLite write errors (WAL contention on
    Windows / disk busy), retrying with backoff before giving up."""
    import sqlite3

    for attempt in range(1, attempts + 1):
        try:
            db.commit()
            return
        except sqlite3.OperationalError as e:
            if "disk I/O error" not in str(e) and "database is locked" not in str(e):
                raise
            db.rollback()
            if attempt == attempts:
                raise
            logger.warning("SQLite write error (%s) on %s, retry %d/%d", e, label, attempt, attempts)
            time.sleep(delay)


def _upsert_day(trade_date: str, rows: list, symbol_map: dict) -> int:
    """Store one day of bhavcopy rows for symbols present in the scrip master.

    `INSERT OR IGNORE` keeps this idempotent and safe against concurrent
    scanner runs (two processes backfilling the same dates only write rows that
    don't exist yet).
    """
    params = []
    for r in rows:
        inst = symbol_map.get((r.get("symbol") or "").strip().upper())
        if not inst:
            continue
        params.append({
            "instrument_token": inst["token"],
            "exch_seg": "NSE",
            "symbol": inst["symbol"],
            "name": inst["name"],
            "trade_date": r.get("trade_date") or trade_date,
            "open_price": r["open"],
            "high_price": r["high"],
            "low_price": r["low"],
            "close_price": r["close"],
            "volume": r["volume"],
        })
    if not params:
        return 0
    db = SessionLocal()
    try:
        stmt = sqlite_insert(DailyCandle).on_conflict_do_nothing()
        db.execute(stmt, params)
        _commit_with_retry(db, f"candles {trade_date}")
        return len(params)
    finally:
        db.close()


def ingest_bhavcopies(start_date: date, end_date: date, symbol_map: dict, min_trading_days: int) -> dict:
    """Backfill daily candles from bhavcopy for the window, skipping logged dates.

    Returns {ingested: {date: rows}, trading_days, added_rows}.
    """
    db = SessionLocal()
    try:
        logged = {
            r[0]: r[1]
            for r in db.query(BhavcopyLog.trade_date, BhavcopyLog.row_count)
            .filter(BhavcopyLog.trade_date.between(_date_str(start_date), _date_str(end_date)))
            .all()
        }
    finally:
        db.close()

    ingested = {}
    trading_days = 0
    added_rows = 0
    d = end_date
    while d >= start_date and trading_days < min_trading_days:
        iso = _date_str(d)
        if iso in logged:
            trading_days += 1 if logged[iso] > 0 else 0
            d -= timedelta(days=1)
            continue

        rows = fetch_bhavcopy(iso)
        if rows:
            # NSE's archive serves the previous trading day's file for holidays
            # and occasionally for dates whose own file is missing. Trust the
            # file's DATE1 rather than the URL date, otherwise holidays get
            # duplicate candles stored under them (and corrupt gap analysis).
            actual_dates = {
                str(r.get("trade_date") or "").strip()
                for r in rows
                if r.get("trade_date")
            }
            if actual_dates != {iso}:
                logger.warning(
                    "Skipping bhavcopy for %s: file actually contains %s",
                    iso,
                    ", ".join(sorted(actual_dates)) or "unknown date",
                )
                if (end_date - d).days >= 2:
                    _log_day(iso, -1)
                d -= timedelta(days=1)
                continue
            added = _upsert_day(iso, rows, symbol_map)
            row_count = len(rows)
            _log_day(iso, row_count)
            ingested[iso] = row_count
            added_rows += added
            trading_days += 1
        else:
            # Only finalize "no data" for dates older than ~2 days; recent dates
            # are left unlogged so a later run retries them (today's file is
            # published after market close and becomes available the next day).
            if (end_date - d).days >= 2:
                _log_day(iso, -1)
        d -= timedelta(days=1)

    return {"ingested": ingested, "trading_days": trading_days, "added_rows": added_rows}


# ---------------------------------------------------------------------------
# Indicators & scan
# ---------------------------------------------------------------------------

def candle_frame(token: str, min_days: int) -> pd.DataFrame:
    """Stored candles for a token, ascending, trimmed to the newest `min_days`."""
    db = SessionLocal()
    try:
        rows = (
            db.query(DailyCandle)
            .filter_by(instrument_token=token)
            .order_by(DailyCandle.trade_date.asc())
            .all()
        )
    finally:
        db.close()
    df = pd.DataFrame([
        {
            "trade_date": r.trade_date,
            "open": r.open_price,
            "high": r.high_price,
            "low": r.low_price,
            "close": r.close_price,
            "volume": r.volume,
        }
        for r in rows
    ])
    if df.empty:
        return df
    df = df.drop_duplicates(subset=["trade_date"])
    return df.iloc[-min_days:] if len(df) > min_days else df


def ema(s: pd.Series, span: int) -> pd.Series:
    return s.ewm(span=span, adjust=False).mean()


def rsi14(close: pd.Series) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / 14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, 1e-9)
    return 100 - (100 / (1 + rs))


def build_benchmark(top: int = 250) -> dict:
    """Market return benchmark = mean 3m/6m return of the most-liquid stocks.

    Returns {"ret_3m": float|None, "ret_6m": float|None}.
    """
    db = SessionLocal()
    try:
        latest = db.query(func.max(DailyCandle.trade_date)).scalar()
        if not latest:
            return {"ret_3m": None, "ret_6m": None}
        rows = (
            db.query(DailyCandle.instrument_token, DailyCandle.close_price, DailyCandle.volume)
            .filter_by(trade_date=latest)
            .all()
        )
    finally:
        db.close()
    ranked = sorted(rows, key=lambda r: (r[1] or 0) * (r[2] or 0), reverse=True)[:top]
    rets_3, rets_6 = [], []
    for token, _, _ in ranked:
        df = candle_frame(token, 160)
        if len(df) > 64:
            c = df["close"]
            rets_3.append(float(c.iloc[-1]) / float(c.iloc[-65]) - 1.0)
        if len(df) > 127:
            c = df["close"]
            rets_6.append(float(c.iloc[-1]) / float(c.iloc[-128]) - 1.0)
    return {
        "ret_3m": statistics.mean(rets_3) if rets_3 else None,
        "ret_6m": statistics.mean(rets_6) if rets_6 else None,
    }


def scan_one(instrument: dict, df: pd.DataFrame, bench: dict | None = None) -> dict | None:
    """Score a single symbol. None when there aren't enough bars or it's filtered."""
    bars = len(df)
    if bars < settings.SCANNER_MIN_BARS:
        return None

    close = df["close"]
    last = float(close.iloc[-1])
    if last <= 0 or last < settings.SCANNER_MIN_PRICE:
        return None

    e20 = float(ema(close, 20).iloc[-1])
    e50 = float(ema(close, 50).iloc[-1])
    e200 = float(ema(close, 200).iloc[-1])
    rsi = float(rsi14(close).iloc[-1])
    high252 = float(df["high"].tail(252).max())
    avg_value_cr = float((close.tail(20) * df["volume"].tail(20)).mean()) / 1e7
    avg_vol20 = float(df["volume"].iloc[-21:-1].mean()) if bars > 21 else 0.0
    last_vol = float(df["volume"].iloc[-1]) if pd.notna(df["volume"].iloc[-1]) else 0.0
    last_green = float(close.iloc[-1]) > float(df["open"].iloc[-1])
    prev_close = float(close.iloc[-2]) if bars > 1 else last
    s20 = float(close.iloc[-21]) if bars > 21 else None
    s40 = float(close.iloc[-41]) if bars > 41 else None

    rs_3m = rs_6m = None
    if bench:
        b3, b6 = bench.get("ret_3m"), bench.get("ret_6m")
        if b3 is not None and bars > 64:
            rs_3m = (1 + last / float(close.iloc[-65])) / (1 + b3)
        if b6 is not None and bars > 127:
            rs_6m = (1 + last / float(close.iloc[-128])) / (1 + b6)

    pct_off_high = last / high252 if high252 > 0 else 0.0

    ema_trend = e20 > e50 > e200
    price_above = last > e20
    near_high = pct_off_high >= settings.SCANNER_NEAR_HIGH_PCT
    higher_highs = s20 is not None and s40 is not None and last > s20 > s40
    rsi_ok = settings.SCANNER_RSI_MIN <= rsi <= settings.SCANNER_RSI_MAX
    liquid = avg_value_cr >= settings.SCANNER_MIN_AVG_VALUE_CR
    rs_ok = (rs_3m is None or rs_3m >= settings.SCANNER_RS_MIN) and (rs_6m is None or rs_6m >= settings.SCANNER_RS_MIN)
    volume_ok = last_green and avg_vol20 > 0 and last_vol >= settings.SCANNER_VOL_BUMP * avg_vol20

    score = 0
    if ema_trend:
        score += 20
    if price_above:
        score += 5
    if near_high:
        score += 15 + min(5, max(0, int(round((pct_off_high - settings.SCANNER_NEAR_HIGH_PCT) / 0.05))))
    if higher_highs:
        score += 15
    if rs_3m is not None and rs_3m >= settings.SCANNER_RS_MIN:
        score += 10
    if rs_6m is not None and rs_6m >= settings.SCANNER_RS_MIN:
        score += 10
    if rsi_ok:
        score += 5
    if volume_ok:
        score += 5
    if liquid:
        score += 5

    passes_all = (
        ema_trend and price_above and near_high and higher_highs
        and rsi_ok and liquid and rs_ok
    )

    change_pct = round((last / prev_close - 1) * 100, 2) if prev_close > 0 else None
    return {
        "token": instrument.get("token", ""),
        "symbol": instrument.get("symbol", ""),
        "name": instrument.get("name", ""),
        "last_price": round(last, 2),
        "change_pct": change_pct,
        "high_252": round(high252, 2),
        "pct_off_high": round(pct_off_high, 4),
        "ema20": round(e20, 2),
        "ema50": round(e50, 2),
        "ema200": round(e200, 2),
        "rsi14": round(rsi, 2),
        "rs_nifty_3m": round(rs_3m, 3) if rs_3m is not None else None,
        "rs_nifty_6m": round(rs_6m, 3) if rs_6m is not None else None,
        "avg_value_cr": round(avg_value_cr, 2),
        "last_green": bool(last_green),
        "vol_ratio": round(last_vol / avg_vol20, 2) if avg_vol20 > 0 else None,
        "bars": bars,
        "score": score,
        "passes_all": bool(passes_all),
        "signals": {
            "ema_trend": bool(ema_trend),
            "price_above": bool(price_above),
            "near_high": bool(near_high),
            "higher_highs": bool(higher_highs),
            "rsi_ok": bool(rsi_ok),
            "liquid": bool(liquid),
            "rs_ok": bool(rs_ok),
            "volume_ok": bool(volume_ok),
        },
    }


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def store_results(rows: list, trade_date: str) -> None:
    payload = json.dumps(rows, ensure_ascii=False, default=str)
    db = SessionLocal()
    try:
        rec = db.query(ScannerResult).filter_by(trade_date=trade_date).first()
        if rec is None:
            rec = ScannerResult(trade_date=trade_date, data=payload)
            db.add(rec)
        else:
            rec.data = payload
        db.commit()
    finally:
        db.close()


def latest_results() -> dict | None:
    db = SessionLocal()
    try:
        rec = (
            db.query(ScannerResult)
            .order_by(ScannerResult.trade_date.desc())
            .first()
        )
        if rec is None:
            return None
        return {
            "trade_date": rec.trade_date,
            "created_at": rec.created_at.isoformat() + "Z" if rec.created_at else None,
            "results": json.loads(rec.data or "[]"),
        }
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Full scan
# ---------------------------------------------------------------------------

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LOCK_PATH = os.path.join(_BASE_DIR, "scanner_run.lock")


def _acquire_lock() -> bool:
    """Exclusive lock so two scanner runs (scheduler vs manual) never collide."""
    if os.path.exists(_LOCK_PATH):
        try:
            with open(_LOCK_PATH) as f:
                pid = int(f.read().strip() or "0")
            if pid and _pid_alive(pid):
                return False
        except (ValueError, OSError):
            pass
        _release_lock()  # stale lock from a run that was killed
    try:
        fd = os.open(_LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return True
    except FileExistsError:
        return False


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError, PermissionError):
        return False


def _release_lock() -> None:
    try:
        os.remove(_LOCK_PATH)
    except OSError:
        pass


def run_scan(max_symbols: int | None = None, workers: int | None = None) -> dict:
    """Backfill/increment candles from bhavcopy, score every symbol and persist."""
    if not _acquire_lock():
        logger.warning("Scanner already running (lock held); skipping run_scan.")
        return {
            "trade_date": _date_str(date.today()),
            "universe": 0,
            "updated": 0,
            "candidates": 0,
            "rate_limited": False,
            "skip": True,
            "results": [],
        }
    try:
        return _run_scan_inner(max_symbols, workers)
    finally:
        _release_lock()


def _run_scan_inner(max_symbols: int | None, workers: int | None) -> dict:
    to_date = date.today()
    start_date = to_date - timedelta(days=settings.SCANNER_LOOKBACK_DAYS)

    symbol_map = build_symbol_map()
    universe = build_universe(max_symbols)
    if not universe or not symbol_map:
        return {
            "trade_date": _date_str(to_date),
            "universe": len(universe),
            "updated": 0,
            "candidates": 0,
            "rate_limited": False,
            "results": [],
        }

    ingestion = ingest_bhavcopies(
        start_date, to_date, symbol_map,
        min_trading_days=settings.SCANNER_MIN_BARS + 140,
    )
    bench = build_benchmark()

    min_days = settings.SCANNER_MIN_BARS + 60
    results = []
    for instr in universe:
        df = candle_frame(instr["token"], min_days)
        row = scan_one(instr, df, bench)
        if row:
            results.append(row)
    results.sort(key=lambda r: (-r["score"], -r["pct_off_high"], r["symbol"]))

    store_results(results, _date_str(to_date))
    logger.info(
        "Scanner run finished: universe=%d new_candle_rows=%d trading_days=%d candidates=%d",
        len(universe), ingestion["added_rows"], ingestion["trading_days"], len(results),
    )
    return {
        "trade_date": _date_str(to_date),
        "scanned_at": datetime.utcnow().isoformat() + "Z",
        "benchmark": "liquid-universe mean" if bench.get("ret_3m") is not None else None,
        "universe": len(universe),
        "updated": ingestion["added_rows"],
        "ingested_days": ingestion["trading_days"],
        "candidates": len(results),
        "rate_limited": False,
        "results": results,
    }


async def run_scanner_job() -> None:
    """Scheduler entrypoint: run the full scan off the event loop."""
    try:
        await asyncio.to_thread(run_scan)
    except Exception as e:
        logger.warning("Scanner daily job failed: %s", e)