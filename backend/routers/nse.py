import os
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query, Depends

from core.config import settings
from core.security import get_current_user
from instruments import _load_df
from services import nse_market

router = APIRouter()


@router.get("/nse/instrument")
def resolve_instrument(
    symbol: str = Query(..., min_length=1, description="NSE ticker shown in the tables"),
    user=Depends(get_current_user),
):
    """Resolve a NSE table ticker to a tradable Angel instrument (or null)."""
    csv_path = settings.INSTRUMENTS_CSV
    if not os.path.exists(csv_path):
        raise HTTPException(status_code=409, detail="Instruments not found. Call POST /download-symbols first.")
    sym = symbol.strip().upper()
    if not sym:
        return {"symbol": symbol, "instrument": None}
    try:
        df = _load_df(csv_path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load instruments: {e}")
    eq = df[
        (df["exch_seg"].isin(["NSE", "BSE"]))
        & (df["instrumenttype"].isin(["", "EQ", "INDEX"]))
    ]
    matches = eq[
        (eq["name"].str.upper() == sym)
        | (eq["symbol"].str.upper() == sym)
        | (eq["symbol"].str.upper() == sym + "-EQ")
    ].drop_duplicates(subset=["token"])
    if matches.empty:
        return {"symbol": symbol, "instrument": None}
    # Prefer a cash equity row (symbol ends with -EQ) over index rows
    prefs = matches[matches["symbol"].str.upper().str.endswith("-EQ", na=False)]
    row = prefs.iloc[0] if not prefs.empty else matches.iloc[0]
    instrument = {
        k: str(row[k]) if k in row.index else ""
        for k in ("token", "symbol", "name", "exch_seg", "instrumenttype", "expiry", "strike", "lotsize")
    }
    return {"symbol": symbol, "instrument": instrument}


@router.get("/nse/market-data")
def all_market_data(
    force: bool = Query(False, description="Bypass cache and hit NSE directly"),
    user=Depends(get_current_user),
):
    """Live snapshot of every NSE market-data table (cached ~60s)."""
    now = datetime.utcnow().isoformat() + "Z"
    try:
        _status = nse_market.get_market_status()
    except Exception:
        _status = {}
    payload = {}
    for slug, rows in nse_market.fetch_all(force=force).items():
        payload[slug] = {
            "label": nse_market.MARKETS[slug][2],
            "count": len(rows),
            "rows": rows,
        }
    return {
        "fetched_at": now,
        "as_of": _status.get("trade_date") or None,
        "market": _status.get("market_status"),
        "data": payload,
    }


@router.get("/nse/market-data/{data_type}")
def one_market_data(
    data_type: str,
    force: bool = Query(False, description="Bypass cache and hit NSE directly"),
    index: str | None = Query(
        None,
        description="Index slice for gainers/losers (NIFTY, BANKNIFTY, NIFTYNEXT50, SecGtr20, SecLwr20, FOSec, allSec)",
    ),
    user=Depends(get_current_user),
):
    if data_type not in nse_market.MARKETS:
        raise HTTPException(status_code=404, detail=f"Unknown market data type: {data_type}")
    now = datetime.utcnow().isoformat() + "Z"
    try:
        rows = nse_market.fetch_one(data_type, force=force, index=index)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"NSE fetch failed: {e}")
    try:
        _status = nse_market.get_market_status()
    except Exception:
        _status = {}
    return {
        "fetched_at": now,
        "as_of": _status.get("trade_date") or None,
        "market": _status.get("market_status"),
        "data_type": data_type,
        "index": index or "NIFTY",
        "label": nse_market.MARKETS[data_type][2],
        "count": len(rows),
        "rows": rows,
    }


@router.get("/nse/history")
def history_all(
    days: int = Query(nse_market.HISTORY_DAYS, ge=1, le=30),
    user=Depends(get_current_user),
):
    """Historical daily snapshots for every table type."""
    return {
        slug: nse_market.get_history(slug, days=days)
        for slug in nse_market.MARKETS
    }


@router.get("/nse/history/{data_type}")
def history_one(
    data_type: str,
    days: int = Query(nse_market.HISTORY_DAYS, ge=1, le=30),
    user=Depends(get_current_user),
):
    if data_type not in nse_market.MARKETS:
        raise HTTPException(status_code=404, detail=f"Unknown market data type: {data_type}")
    return {"data_type": data_type, "days": nse_market.get_history(data_type, days=days)}


@router.get("/nse/status")
def market_status(user=Depends(get_current_user)):
    """NSE's official market clock / liveliness."""
    try:
        status = nse_market.get_market_status(force=False)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"NSE status failed: {e}")
    status["fetched_at"] = datetime.utcnow().isoformat() + "Z"
    return status


@router.post("/nse/snapshot")
def snapshot_now(user=Depends(get_current_user)):
    """Force-fetch and store today's snapshot for all tables."""
    try:
        result = nse_market.store_all_snapshots(force=True)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"NSE snapshot failed: {e}")
    result["pruned"] = nse_market.prune_history()
    return result