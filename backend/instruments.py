
# backend/instruments.py
from __future__ import annotations

import asyncio
import os
import time
from dataclasses import dataclass
from threading import RLock
from typing import List, Dict, Any, Optional

import pandas as pd
import requests
from logzero import logger
from services.smart_stream import manager

OPENAPI_SCRIP_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"

KEEP_COLS = [
    "token",          # Angel token as string
    "symbol",         # e.g., RELIANCE-EQ, NIFTY24AUGFUT
    "name",           # Readable name
    "exch_seg",       # NSE/BSE/NFO/BFO
    "instrumenttype", # '', FUTSTK, FUTIDX, OPTSTK, OPTIDX
    "expiry",
    "strike",
    "lotsize",
]


@dataclass
class InstrumentsCache:
    csv_path: str = "./instruments.csv"
    url: str = OPENAPI_SCRIP_URL
    min_refresh_secs: int = 12 * 60 * 60  # only used if you call refresh(force=False)

    def csv_mtime(self) -> float:
        try:
            return os.path.getmtime(self.csv_path)
        except OSError:
            return 0.0

    def csv_mtime_iso(self) -> str:
        try:
            import datetime as dt
            return dt.datetime.utcfromtimestamp(self.csv_mtime()).isoformat() + "Z"
        except Exception:
            return ""

    def _needs_refresh(self) -> bool:
        age = time.time() - self.csv_mtime()
        return age > self.min_refresh_secs or self.csv_mtime() == 0.0

    def refresh(self, force: bool = False) -> None:
        """Download the scrip master and write atomically to CSV only."""
        if not force and not self._needs_refresh():
            return
        logger.info("Downloading Angel OpenAPI scrip master…")
        try:
            resp = requests.get(self.url, timeout=120, stream=True)
            resp.raise_for_status()
            total_size = int(resp.headers.get('content-length', 0))

            if manager._loop and not manager._loop.is_closed():
                try:
                    asyncio.run_coroutine_threadsafe(
                        manager.broadcast_progress({"type": "download_progress", "status": "started", "progress": 0}),
                        manager._loop
                    )
                except Exception:
                    pass

            data = []
            downloaded = 0
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    data.append(chunk)
                    downloaded += len(chunk)
                    if total_size > 0:
                        progress = int((downloaded / total_size) * 100)
                        if manager._loop and not manager._loop.is_closed():
                            try:
                                asyncio.run_coroutine_threadsafe(
                                    manager.broadcast_progress({"type": "download_progress", "status": "downloading", "progress": progress}),
                                    manager._loop
                                )
                            except Exception:
                                pass

            import json
            full_data = b''.join(data)
            data = json.loads(full_data.decode('utf-8'))

            if not isinstance(data, list):
                raise RuntimeError("Unexpected scrip master format")

            df = pd.DataFrame(data)
            for col in KEEP_COLS:
                if col not in df.columns:
                    df[col] = None

            df = df.drop_duplicates(subset=["token"])
            df["token"] = df.get("token", "").astype(str)
            df["exch_seg"] = df.get("exch_seg", "").astype(str)
            df["instrumenttype"] = df.get("instrumenttype", "").fillna("").astype(str)
            df["symbol"] = df.get("symbol", "").astype(str)
            df["name"] = df.get("name", "").astype(str)

            os.makedirs(os.path.dirname(self.csv_path) or ".", exist_ok=True)
            tmp = f"{self.csv_path}.tmp"
            df.to_csv(tmp, index=False)
            os.replace(tmp, self.csv_path)
            logger.info(f"Saved {len(df):,} instruments to {self.csv_path}")

            if manager._loop and not manager._loop.is_closed():
                try:
                    asyncio.run_coroutine_threadsafe(
                        manager.broadcast_progress({"type": "download_progress", "status": "completed", "progress": 100}),
                        manager._loop
                    )
                except Exception:
                    pass
        except Exception as e:
            logger.exception("Failed to refresh scrip master")
            if manager._loop and not manager._loop.is_closed():
                try:
                    asyncio.run_coroutine_threadsafe(
                        manager.broadcast_progress({"type": "download_progress", "status": "failed", "error": str(e)}),
                        manager._loop
                    )
                except Exception:
                    pass
            if not os.path.exists(self.csv_path):
                raise
            logger.warning("Keeping existing instruments.csv due to refresh failure")


# ---- In-process DataFrame cache (keyed by file mtime) ----
_DF_CACHE = {"path": None, "mtime": 0.0, "df": None}
_DF_LOCK = RLock()


def _parse_expiry_series(raw: pd.Series) -> pd.Series:
    """Robust expiry parsing without deprecation warnings; returns normalized dates."""
    s = raw.astype(str).str.strip()

    # pandas >= 2.0 supports format="mixed"
    try:
        parsed = pd.to_datetime(s, errors="coerce", format="mixed")
    except TypeError:
        # Fallback for older pandas: try common formats
        formats = [
            "%Y-%m-%d",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%dT%H:%M:%S",
            "%d-%b-%Y",      # 24-Aug-2024
            "%d-%B-%Y",      # 24-August-2024
            "%d-%m-%Y",
            "%d/%m/%Y",
            "%Y%m%d",
        ]
        parsed = pd.Series(pd.NaT, index=s.index)
        for fmt in formats:
            mask = parsed.isna()
            if not mask.any():
                break
            parsed.loc[mask] = pd.to_datetime(s[mask], format=fmt, errors="coerce")

    return parsed.dt.normalize()


def _load_df(csv_path: str) -> pd.DataFrame:
    with _DF_LOCK:
        mtime = os.path.getmtime(csv_path) if os.path.exists(csv_path) else 0.0
        if (
            _DF_CACHE["df"] is not None
            and _DF_CACHE["path"] == csv_path
            and _DF_CACHE["mtime"] == mtime
        ):
            return _DF_CACHE["df"]

        df = pd.read_csv(csv_path, dtype=str).fillna("")
        for col in KEEP_COLS:
            if col not in df.columns:
                df[col] = ""

        if "expiry" in df.columns:
            df["expiry_dt"] = _parse_expiry_series(df["expiry"])
        else:
            df["expiry_dt"] = pd.NaT

        _DF_CACHE.update({"path": csv_path, "mtime": mtime, "df": df})
        return df


def _match_kind(df: pd.DataFrame, kind: str) -> pd.DataFrame:
    k = (kind or "equity").lower()
    if k == "equity":
        # Cash market rows; indices sometimes come as INDEX
        return df[(df["exch_seg"].isin(["NSE", "BSE"])) & (df["instrumenttype"].isin(["", "EQ", "INDEX"]))]
    if k == "futures":
        return df[df["instrumenttype"].isin(["FUTSTK", "FUTIDX"])]
    if k == "options":
        return df[df["instrumenttype"].isin(["OPTSTK", "OPTIDX"])]
    return df


def _match_exch(df: pd.DataFrame, kind: str, exch: str) -> pd.DataFrame:
    e = (exch or "").upper().strip()
    if (kind or "equity").lower() == "equity":
        return df[df["exch_seg"] == (e or "NSE")]
    else:
        return df[df["exch_seg"] == (e or "NFO")]


def _match_query(df: pd.DataFrame, q: str) -> pd.DataFrame:
    q = (q or "").strip().lower()
    if not q:
        return df
    # Case-insensitive "starts with" on both symbol and name
    sym = df["symbol"].str.lower().str.startswith(q, na=False)
    nam = df["name"].str.lower().str.startswith(q, na=False)
    return df[sym | nam]



def search_symbols(csv_path: str, q: str = "", kind: str = "equity", exch: str = "", limit: int = 50) -> List[Dict[str, Any]]:
    """Search the saved instruments CSV."""
    if not os.path.exists(csv_path):
        raise FileNotFoundError("CSV not found. Download first.")

    df = _load_df(csv_path)
    df = _match_kind(df, kind)
    df = _match_exch(df, kind, exch)
    df = _match_query(df, q)

    if "token" in df.columns:
        df = df.drop_duplicates(subset=["token"])

    if (kind or "equity").lower() == "equity":
        df = df.sort_values(["symbol"], ascending=True).head(max(1, int(limit)))
    else:
        df = df.sort_values(["expiry_dt", "symbol"], ascending=[True, True]).head(max(1, int(limit)))

    keep = ["token", "symbol", "name", "exch_seg", "instrumenttype", "expiry", "strike", "lotsize"]
    return df[keep].to_dict(orient="records")


def get_instrument(token: str = None, symbol: str = None, csv_path: str = "./instruments.csv") -> Optional[Dict[str, Any]]:
    """Get instrument by token or symbol from CSV."""
    if not token and not symbol:
        return None
    
    if not os.path.exists(csv_path):
        logger.warning(f"CSV file not found at {csv_path}")
        return None
    
    try:
        df = _load_df(csv_path)
        
        if token:
            result = df[df["token"] == str(token)]
        elif symbol:
            result = df[df["symbol"] == str(symbol)]
        
        if not result.empty:
            row = result.iloc[0]
            return {
                "token": row["token"],
                "symbol": row["symbol"],
                "name": row["name"],
                "exch_seg": row["exch_seg"],
                "instrumenttype": row["instrumenttype"],
                "expiry": row.get("expiry", ""),
                "strike": row.get("strike", ""),
                "lotsize": row.get("lotsize", ""),
            }
    except Exception as e:
        logger.exception(f"Error searching CSV for instrument: {e}")
    
    return None


def get_lotsize(token: str, csv_path: str = "./instruments.csv") -> int:
    """Get lotsize for an instrument token from CSV."""
    instrument = get_instrument(token=token, csv_path=csv_path)
    if instrument and instrument.get("lotsize"):
        try:
            return int(float(instrument["lotsize"]))
        except (ValueError, TypeError):
            pass
    return 1
