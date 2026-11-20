# Application Architecture

FastAPI + Python backend and React (Vite) frontend that automates trading through the Angel One SmartAPI: order placement, live LTP streaming, automatic target/stop-loss exits, trading-view webhooks, and settlement.

## System Topology

```
Browser (React + Vite)
  │  REST API + WebSocket
  ▼
Backend (FastAPI, uvicorn :5000)
  │  ├─ SQLite          (users, orders, trades, positions, holdings)
  │  ├─ instruments.csv (symbol master, cached in memory)
  │  └─ Angel One SmartAPI (REST + SmartWebSocketV2)
```

- **In production** the React app is served by Nginx from `frontend/dist`; `location /api/` proxies to FastAPI, and `/api/ws` upgrades to the backend WebSocket (see `docs/DEPLOYMENT.md`).
- **In development** Vite serves the UI on `:5173` and the browser talks to the backend via `VITE_BACKEND_URL` (or a proxy).

## Stack

| Layer    | Technology |
|----------|-----------|
| Backend  | Python 3.11+, FastAPI, SQLAlchemy, uvicorn |
| Frontend | React 18, Vite, plain CSS |
| DB       | SQLite (`backend/data/app.db`, WAL mode) |
| Broker   | Angel One SmartAPI (REST + WebSocket) |
| Live data| Angel One SmartWebSocketV2 (single shared connection) |

## Key Endpoints

| Endpoint | Purpose |
|----------|---------|
| `/auth/register`, `/auth/login`, `/auth/logout` | User accounts |
| `/preferences` | Per-user order-form settings (GET/PUT) |
| `/watchlist` | Per-user watchlist |
| `/orders`, `/trades`, `/positions`, `/holdings` | Trading data |
| `/portfolio/summary` | Aggregate P&L (cached 30s) |
| `/tradingview` | Webhook entry point (API-key auth) |
| `/symbols`, `/refresh-symbols` | Instrument CSV search / refresh |
| `/ws` | Client WebSocket (live LTP + portfolio updates) |
| `/refresh-session` | Refresh the Angel One session |

## Authentication & Sessions

- Passwords hashed (bcrypt); JWT tokens issued on login.
- **6-hour idle expiry**: backend validates `last_activity` on every authenticated call and expires the session after 6 hours of inactivity (`core/security.py`). The frontend also auto-logouts after 6 hours and on any 401.
- `POST /auth/logout` clears the session and resets per-user state (order-form, algo config, trading mode to manual, watchlist).
- **Webhook auth**: each user has a unique API key (`backend/scripts/generate_api_key.py`), stored hashed. Lookups are cached with a 5-minute TTL. Webhooks are only accepted when the user has enabled algo mode.
- Angel One API session (API_KEY/CLIENT_CODE/TOTP) is a separate, shared credential refreshed via `/refresh-session`.

## Instruments (CSV-only)

The instrument master lives in `backend/instruments.csv` (downloaded from the Angel One OpenAPI Scrip Master) and is **the single source of truth** — there is no instrument table in the DB.

- `get_instrument(token|symbol)`, `get_lotsize(token)`, `search_symbols(q, kind, exch, limit)` operate on a cached in-memory DataFrame.
- The Database `Instrument` model is deprecated and kept only for backward compatibility.
- The file is auto-refreshed on the first `/symbols` call of the day; force-refresh with `/refresh-symbols`.

## Live Data & Target Monitoring

### WebSocket fan-out
- One shared SmartWebSocketV2 connection (`services/smart_stream.py`).
- Frontend clients register tokens they watch; subscription is deduplicated and reference-counted.
- Every LTP update is fanned out to subscribed clients and, for monitored tokens, passed to the target monitor.

### Persistent position subscriptions
- The target monitor must keep working with **no frontend connected**. On startup (and immediately when any trade creates/updates a position with trailing params), `subscribe_position_tokens()` queries all open positions **and** holdings that have trailing parameters and subscribes to their tokens under an internal `_system_positions_` client.
- This is event-driven on purpose: startup + trade events cover 100% of position sources, so no periodic 30s resync is needed.

### Target monitor (`services/target_monitor.py`)
- Event-driven on each LTP tick for the affected token (no 1s polling loop).
- Applies the trailing logic: hard SL, activation point (AP), break-even (BE) move, trailing jump (TJ) — see `docs/FEATURES.md`.
- **Concurrency safety**: per-token `asyncio.Lock` prevents two simultaneous LTP events from double-closing the same position. Locks are removed when a token no longer has monitored positions (prevents unbounded growth).
- `_active_positions_cache` is per-token (independent timestamps).
- DB writes are batched: a single commit per logical operation with `try/except` + rollback. The stream flushes LTP writes to the DB on a 5s batch schedule instead of per tick.
- When a position/holding is closed a MARKET order is created, the underlying P&L is settled, and a portfolio update is broadcast to the owner's WebSocket.

### Restart behavior
Positions and their trailing state (`trailing_high`, `is_trailing_active`, AP/SL/BE/TJ) persist in SQLite. On restart the startup hook re-subscribes to all monitored tokens and monitoring resumes seamlessly. The only gap is price movement during the (usually <10s) restart window.

## Order Flow

```
Order placed (UI or webhook)
  → order_service.place_order()
      MARKET → LTP fetched FRESH from Angel One (never from stale cache/DB)
      LIMIT  → cache ok
  → order record created
  → on completion: trade created, position updated
  → if trailing params present → subscribe_position_tokens() (immediate)
```

- **Webhook orders are always MARKET** — they always use a fresh LTP, never saved order-form prices.
- Exchange segments are normalized (`NSE_EQ/NSE_FNO` → `NSE/NFO`) via `normalize_exchange()`.

### Quantity model (lots vs underlying units)
- **Orders/Trades** store quantity in **lots** (or shares for equity, lotsize=1).
- **Positions/Holdings** store `net_quantity` in **underlying units** (`lots × lotsize`), positive = LONG, negative = SHORT.
- Close orders compute `qty_in_lots = abs(net_quantity) // lotsize` and use the opposite side (SELL closes LONG, BUY closes SHORT). Verified for equity, derivatives, multi-lot, and position flips in `test_quantity_calculations.py`.

## Data Model (SQLite)

- `users` — email, password hash, api_key_hash, session_token, last_activity
- `preferences` — per-user key/value order-form settings
- `watchlist` — per-user instruments
- `orders` / `trades` — order lifecycle and executions (indexed `(user_id, status)`)
- `positions` — open intraday/delivery positions with trailing columns (`activation_point`, `stop_loss_points`, `break_even_points`, `trailing_jump`, `trailing_high`, `is_trailing_active`) — indexed `(user_id, net_quantity)`
- `holdings` — post-settlement delivery positions, same trailing columns
- `ltp` — last price cache (indexed `(instrument_token, exch_seg)`)

P&L is updated via SQLite triggers on trade inserts.

## Multi-User & Capacity

- Full per-user isolation: every table is scoped by `user_id`; each user has a unique webhook API key.
- Token subscriptions are **shared**: one Angel One subscription per unique token, checked against every user's positions.
- Angel One limits ~1000 subscribed tokens total; recommended to stay in the 500-800 range (≈50-100 active users with 10-50 positions each).
- SQLite is the first bottleneck under concurrent writes — migrate to PostgreSQL at 50+ users; add Redis for LTP caching at 100+; multiple Angel One accounts / horizontal scaling at 200+.

## Performance State

**Applied**
- Composite DB indexes; WAL mode + connection pooling (SQLite).
- Batch LTP writes (5s flush) — ~500x fewer DB writes.
- Batch lotsize loading (N+1 query fix) in positions/orders/holdings/trades.
- Portfolio summary cached 30s.
- Webhook API-key lookup cached 5min TTL.
- Target monitor optimised to only query positions/holdings with trailing params.

**Known technical debt**
- `update_positions_on_trade()` commits internally; order+trade are committed before position update so a position failure leaves a recoverable state. Ideal fix: make it side-effect-only and let the caller commit once.
- Stop-loss stored as *points from entry* (can be negative after BE move). Industry standard is storing the absolute stop price — cleaner comparisons, less sign confusion. Suggested migration: add `stop_loss_price`, port data, then drop the point columns.
- Target monitor still hits the DB per LTP update. Future: in-memory position engine that only touches DB on state changes.