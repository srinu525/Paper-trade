# Trading Features

Current behavior of the trading system: automatic target exits, trailing stop-loss, holdings monitoring, and webhooks.

## Trailing Stop-Loss (AP / SL / BE / TJ)

Four fields, **all in points from entry price**, stored on `positions` and `holdings`. Editable inline in both tables (click a cell, Enter to save, Esc to cancel).

| Field | Meaning | Long example (entry 100) |
|-------|---------|--------------------------|
| **AP** Activation Point | level that triggers trailing logic | `AP=5` → triggers at 105 |
| **SL** Stop Loss | hard stop, close immediately | `SL=5` → close at 95 |
| **BE** Break Even | move SL to this level when AP hit (if TJ empty) | `BE=3` → SL moves to 103 |
| **TJ** Trailing Jump | distance to trail SL by | `TJ=2` → SL trails 2 pts below high |

TJ behaviour on AP hit:
- `null`/empty → move SL to BE once, mark trailing active.
- `0` → close the position immediately at AP.
- `> 0` → activate trailing, track highest (long) / lowest (short) price, keep SL = extreme ∓ TJ.

### Logic

```
1. LTP <= SL price (long) / >= SL price (short)  → close immediately
2. LTP hits AP and TJ is empty                    → move SL to BE, mark active
3. LTP hits AP and TJ > 0                          → activate trailing, start tracking
4. LTP hits AP and TJ = 0                          → close immediately at AP
```

SL price calculation: long `entry - SL`, short `entry + SL`. Note: after a BE move, `stop_loss_points` can become negative (known debt — see `docs/ARCHITECTURE.md`).

### Product types & settlement

| Product | Settlement | Monitoring |
|---------|------------|-----------|
| INTRADAY | squared off 3:15 PM | until 3:15 PM same day |
| DELIVERY / CARRYFORWARD / CNC | moved to **holdings** 3:30 PM | continues indefinitely |

At 3:30 PM settlement (`backend/scripts/settle_positions.py`), delivery positions move to `holdings` and **all trailing state is copied** (`trailing_high`, `is_trailing_active`, AP/SL/BE/TJ), so target monitoring continues seamlessly. Intraday-only target auto-close was later superseded by the full trailing system for intraday; delivery relies on the trailing columns.

### Target monitor behaviour

- Event-driven on each LTP change for a subscribed token (no polling).
- Keeps working with the frontend closed: `subscribe_position_tokens()` runs on server startup and whenever a trade creates a position/holding with trailing params (an internal `_system_positions_` client keeps the subscription alive).
- Restart-safe: state is persisted in SQLite and re-subscribed on startup; the only risk is price moving during the few-second restart window.
- Watch for `[TargetMonitor]` log lines to confirm checks:
  ```
  [TargetMonitor] LTP update for token 12345: 125.50, checking 2 position(s)
  [TargetMonitor] Activation Point REACHED for ...: AP=5, AP_price=124.75, LTP=125.50, TJ=3
  ```

### Auto-close & quantity conversion

On SL/TJ triggers the monitor places a market order converting position units back to lots:

```python
if lotsize > 1: qty_in_lots = abs(pos.net_quantity) // lotsize
else:           qty_in_lots = abs(pos.net_quantity)
side = 'SELL' if is_long else 'BUY'   # long closes SELL, short closes BUY
```

Positions store `net_quantity` in **underlying units** (lots × lotsize; + = long, − = short). Orders/trades store **lots**. Verified for equity, derivatives, multi-lot and position flips by `test_quantity_calculations.py`.

## Webhooks (TradingView → `/tradingview`)

Places orders from any HTTP client, targeting the user whose API key is sent.

### Setup

1. Generate a per-user key: `python backend/scripts/generate_api_key.py` (store hashed; never share/commit).
2. User must enable **Algo mode** in the order form.
3. Point TradingView's alert webhook at `https://<host>/api/tradingview` (or `:5000/tradingview` in dev).

### Payload

```json
{
  "api_key": "user_key",          // required — identifies the user
  "action": "BUY",                // required — BUY | SELL
  "symbol": "RELIANCE-EQ",        // optional — token or trading symbol
  "quantity": 10,                 // optional
  "exchange": "NSE",              // optional
  "product_type": "INTRADAY"      // optional
}
```

- Every field except `api_key`/`action` can fall back to the user's saved order-form preferences.
- **Symbol fallback**: if omitted, the webhook reuses the symbol/token of the user's **last order** (place at least one manual order first).
- Trailing params (AP/SL/BE/TJ) saved in the order form are applied automatically to webhook positions.
- **Orders are always MARKET** and get a **fresh LTP from the Angel One API** (never stale cache/DB data).

### Behavior rules

- Symbol resolution: webhook symbol (token → trading symbol) → CSV → last order → clear 404 if nothing matches.
- Exchange normalization applies (`NSE_EQ → NSE`, `NSE_FNO → NFO`, etc.).
- Every step is logged (`Webhook received`, `Webhook resolved to instrument ...`, `LTP ... from Angel One API`).
- Security: one key per user, full data isolation, keys hashed, algo-mode gate, all orders logged/auditable.

### Example TradingView alert message

```json
{
  "api_key": "{{strategy.api_key}}",
  "action": "{{strategy.order.action}}",
  "symbol": "{{ticker}}",
  "quantity": {{strategy.order.contracts}}
}
```

### Common webhook responses

- `200` → order accepted with `order` object.
- `401` → missing/invalid API key.
- `400` → invalid action, or missing order-form preferences.
- `403` → algo mode not enabled.
- `404` → instrument not found in DB/CSV.

## Frontend UI

- **Positions & Holdings tables** are feature-parity: inline ordering form (row click, qty/price, BUY/SELL), inline trailing-param editing with calculated prices `20 (1020)`, color-coded P&L, and a Trail column showing `✓ SL-points (price)` when trailing is active.
- **Watchlist** shows symbol + live LTP with up/down colour; it no longer fetches OHLC detail on selection. `POST /refresh-session` still refreshes the Angel One session/stream.
- Live updates arrive over `/ws` (`portfolio_update_received`, `ltpMap`).

## Verification / testing

- `python test_quantity_calculations.py` — quantity math, 8 cases.
- Manual smoke tests: place intraday order with trailing params, close the frontend, watch `backend/logs/...` for `[TargetMonitor]`; restart the backend and confirm `Subscribed to X position tokens`.
- Webhook checks can be scripted with the payload shapes above; watch the logs for the fresh-LTP lookup line.

## Instrument lookups (dev quick-reference)

```python
from instruments import get_instrument, get_lotsize, search_symbols
inst = get_instrument(token="3045")     # or symbol="RELIANCE-EQ"
lotsize = get_lotsize("3045")           # 1 if not found
search_symbols(q="RELI", kind="equity", exch="NSE", limit=50)
```