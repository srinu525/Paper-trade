from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from dotenv import load_dotenv

load_dotenv(os.path.join(ROOT, ".env"))
load_dotenv(os.path.join(os.path.dirname(ROOT), ".env"))

from services.angel_one_service import fetch_candles, get_smart_api


def fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M")


def main():
    p = argparse.ArgumentParser(description="Test Angel One historical candle fetch speed")
    p.add_argument("--exchange", default="NSE")
    p.add_argument("--token", default="3045", help="Angel symbol token, e.g. 3045 for SBIN-EQ")
    p.add_argument("--interval", default="ONE_MINUTE")
    p.add_argument("--days", type=int, default=1)
    p.add_argument("--runs", type=int, default=1)
    args = p.parse_args()

    to_dt = datetime.now()
    from_dt = to_dt - timedelta(days=args.days)
    fromdate, todate = fmt(from_dt), fmt(to_dt)

    print(f"exchange={args.exchange} token={args.token} interval={args.interval}")
    print(f"from={fromdate} to={todate} runs={args.runs}")

    t0 = time.perf_counter()
    get_smart_api()
    t1 = time.perf_counter()
    print(f"session_ready_sec={t1 - t0:.3f}")

    for i in range(1, args.runs + 1):
        start = time.perf_counter()
        try:
            data = fetch_candles(args.exchange, args.token, args.interval, fromdate, todate)
            elapsed = time.perf_counter() - start
            candles = data.get("data") or []
            first = candles[0][0] if candles else None
            last = candles[-1][0] if candles else None
            print(
                f"run={i} ok candles={len(candles)} elapsed_sec={elapsed:.3f} "
                f"first={first} last={last}"
            )
        except Exception as e:
            elapsed = time.perf_counter() - start
            print(f"run={i} error elapsed_sec={elapsed:.3f} error={e}")


if __name__ == "__main__":
    main()
