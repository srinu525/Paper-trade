from __future__ import annotations

import os
import sys
sys.path.insert(0, '..')
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from core.config import settings
from db import Base, engine
from routers.auth import router as auth_router
from routers.instruments import router as instruments_router
from routers.watchlist import router as watchlist_router
from routers.preferences import router as preferences_router
from routers.trading_mode import router as trading_mode_router
from routers.nse import router as nse_router
import asyncio
from services.smart_stream import configure_and_start
from routers.ws import router as ws_router
from services.scheduler import start_scheduler
import logging

load_dotenv()

import asyncio
from services import order_updater
import sys

logger = logging.getLogger(__name__)

# Filter out repetitive SmartAPI WebSocket auth errors
class SmartAPIErrorFilter:
    """Filter to suppress repetitive SmartAPI WebSocket auth errors"""
    def __init__(self, stream):
        self.stream = stream
        self.error_count = 0
        self.max_errors_shown = 3
        
    def write(self, message):
        # Suppress repetitive WebSocket auth errors after showing a few
        if "WebSocket auth failed: 401: Invalid token" in message:
            self.error_count += 1
            if self.error_count <= self.max_errors_shown:
                self.stream.write(message)
            elif self.error_count == self.max_errors_shown + 1:
                self.stream.write("[INFO] WebSocket auth errors suppressed (session expired - will auto-reconnect)\n")
            # Silently ignore further errors
            return
        
        # Pass through all other messages
        self.stream.write(message)
    
    def flush(self):
        self.stream.flush()

# Install the filter
sys.stdout = SmartAPIErrorFilter(sys.stdout)

app = FastAPI(title="Trading Backend", version="2.0", redirect_slashes=False)

# Reduce noisy access logs (e.g., frequent /ltp polling). Configure uvicorn loggers to WARNING.
import logging
try:
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.error").setLevel(logging.WARNING)
    logging.getLogger("uvicorn").setLevel(logging.WARNING)
    # Suppress SmartAPI WebSocket auth errors (they're expected when session expires)
    logging.getLogger("SmartApi").setLevel(logging.ERROR)
    logging.getLogger("smartConnect").setLevel(logging.ERROR)
    logging.getLogger("smartWebSocketV2").setLevel(logging.ERROR)
except Exception:
    pass

# Dev helper: log incoming proxy headers for auth routes so we can debug public-tunnel
# forwarding (prints to the uvicorn console). Safe for local debugging; remove later.
@app.middleware("http")
async def _log_proxy_headers(request: Request, call_next):
    try:
        if request.url.path.startswith("/auth"):
            client = request.client.host if request.client else 'unknown'
            print(f"[PROXY LOG] path={request.url.path} client={client} host={request.headers.get('host')} origin={request.headers.get('origin')}")
            for h in ("x-forwarded-for", "x-forwarded-proto", "x-forwarded-host"):
                if h in request.headers:
                    print(f"[PROXY LOG] {h}={request.headers.get(h)}")
    except Exception:
        pass
    return await call_next(request)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,  # Must be False when allow_origins=["*"]
    allow_methods=["*"],
    allow_headers=["*"],
)

# Enable GZip compression for response compression
app.add_middleware(GZipMiddleware, minimum_size=1000)

# Create DB tables (SQLite) on startup
Base.metadata.create_all(bind=engine)

from instruments import InstrumentsCache
_cache = InstrumentsCache(
    csv_path=settings.INSTRUMENTS_CSV,
    url=settings.OPENAPI_SCRIP_URL,
)

@app.get("/health")
def root_health():
    exists = os.path.exists(_cache.csv_path)
    return {"ok": True, "exists": exists}

@app.on_event("startup")
async def _boot_stream():
    loop = asyncio.get_running_loop()
    configure_and_start(loop)
    # Disabled polling - using event-driven order processing
    # asyncio.create_task(order_updater.update_pending_orders())
    # Start the scheduler for daily tasks
    start_scheduler()
    # Target monitor is now event-driven via smart_stream LTP updates
    
    # Subscribe to position tokens on startup (handles existing positions)
    # New positions are auto-subscribed when trades create them (see order_updater.py)
    from services.smart_stream import manager as smart_stream_manager
    await smart_stream_manager.subscribe_position_tokens()

    # Snapshot today's NSE market-data tables if not already stored (off-loop)
    from services.nse_market import try_initial_snapshot
    asyncio.create_task(try_initial_snapshot())

# Routers
from routers import orders, trades, positions, holdings, portfolio, reset, ohlc, settlement
from routers import tradingview

app.include_router(auth_router, prefix="/auth", tags=["auth"])
app.include_router(instruments_router, prefix="", tags=["instruments"])
app.include_router(watchlist_router, prefix="", tags=["watchlist"])
app.include_router(preferences_router, prefix="", tags=["preferences"])
app.include_router(trading_mode_router, prefix="", tags=["trading_mode"])
app.include_router(ws_router, tags=["ws"])
app.include_router(orders.router, prefix="/orders", tags=["orders"])
app.include_router(trades.router, prefix="/trades", tags=["trades"])
app.include_router(positions.router, prefix="/positions", tags=["positions"])
app.include_router(holdings.router, prefix="/holdings", tags=["holdings"])
app.include_router(portfolio.router, prefix="/portfolio", tags=["portfolio"])
app.include_router(settlement.router, prefix="/settlement", tags=["settlement"])
app.include_router(reset.router, prefix="/reset", tags=["reset"])
app.include_router(ohlc.router, prefix="", tags=["ohlc"])
app.include_router(tradingview.router, prefix="/webhook", tags=["webhook"])
app.include_router(nse_router, prefix="", tags=["nse"])

if __name__ == "__main__":
    import uvicorn
    # Disable access_log to avoid printing every HTTP request (e.g., frequent /ltp polling).
    # For production you may want to re-enable or configure proper log handling.
    uvicorn.run("main:app", host=settings.HOST, port=settings.PORT, reload=True, access_log=False)
