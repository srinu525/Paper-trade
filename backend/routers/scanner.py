from fastapi import APIRouter, Depends, HTTPException, Query

from core.security import get_current_user
from services import scanner

router = APIRouter()


@router.get("/scanner/results")
def scanner_results(
    limit: int = Query(200, ge=1, le=1000),
    passes_only: bool = Query(False, description="Only rows that pass every criterion"),
    user=Depends(get_current_user),
):
    """Latest stored scan (persisted by the scheduler or POST /scanner/run)."""
    latest = scanner.latest_results()
    if latest is None:
        raise HTTPException(status_code=404, detail="No scan results yet. Run POST /scanner/run first.")
    rows = latest["results"]
    if passes_only:
        rows = [r for r in rows if r.get("passes_all")]
    latest["results"] = rows[:limit]
    return latest


@router.post("/scanner/run")
def run_scanner(
    max_symbols: int | None = Query(None, ge=1, description="Cap universe size (default: all NSE cash equities)"),
    workers: int | None = Query(None, ge=1, le=16, description="Concurrent Angel One fetches"),
    user=Depends(get_current_user),
):
    """Manually trigger a full scan (backfill/increment candles, score, persist)."""
    try:
        return scanner.run_scan(max_symbols=max_symbols, workers=workers)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Scanner run failed: {e}")


@router.get("/scanner/universe")
def scanner_universe(user=Depends(get_current_user)):
    """Universe size for the next scan."""
    instruments = scanner.build_universe()
    return {"universe": len(instruments)}