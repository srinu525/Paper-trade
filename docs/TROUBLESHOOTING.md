# Troubleshooting

Work through these in order. Verify the running state before touching code.

## 1. Is the backend up?

```bash
netstat -ano | findstr :5000        # Windows
# or on the server:
pm2 status
curl http://localhost:5000/health   # expect JSON {"ok": true, ...}
```

If not running:

```bash
cd backend
.venv\Scripts\activate             # Windows
# source .venv/bin/activate        # Linux/Mac
python main.py                     # expect: Uvicorn running on http://0.0.0.0:5000
```

If the server won't start at all, run it in the foreground to see the traceback, or `pm2 logs trading-backend --lines 50`.

## 2. Is the frontend reachable?

- Dev: `cd frontend && npm run dev` → open http://localhost:5173.
- Prod: `sudo nginx -t` and check `frontend/dist` exists (rebuild with `npm run build` if missing).

## 3. Blank page / 404 / "Unexpected token '<'" errors

**Symptoms:** browser console shows `SyntaxError: Unexpected token '<', "<!DOCTYPE "... is not valid JSON` or HTTP 404 on API calls. Cause: the frontend is hitting a URL that returns an HTML error page instead of JSON.

**Fixes (in order):**

1. Confirm the backend URL. The browser must reach the backend via a URL it can resolve — in dev that's `http://localhost:5000`, with ngrok/cloudflare tunnel `https://<tunnel-url>`, or `/api` when Nginx-proxied.
   - `frontend/.env` → `VITE_BACKEND_URL` (no trailing slash, https for tunnels).
   - Use the included helpers: Windows `update-ngrok-url.bat`, Linux/Mac `update-ngrok-url.sh`.
2. **Restart the frontend** after editing `.env` (`Ctrl+C`, `npm run dev`), because Vite caches env at boot.
3. **Hard-refresh the browser** (`Ctrl+Shift+R`) — old bundles/URLs get cached.
4. If still broken, test each hop:
   - `curl http://localhost:5000/health`
   - `curl https://<tunnel>/health` (tunnel running? does it forward?)
   - API calls in DevTools Network tab should return `200` + `application/json`, never `text/html`.

**"Mixed Content" errors** mean an https page is calling an http backend. Fix by using the https tunnel URL (or `/api` behind Nginx). **CORS errors** with tunnels are usually because the backend `allow_origins` doesn't cover the new origin; check `core/config.py`.

## 4. Login and authentication failures

- "Incorrect email or password" → the user doesn't exist; register first.
- **Session expired (401)**: sessions time out after 6 hours of inactivity; log in again. The app auto-logouts and shows a banner.
- **WebSocket spam:** `WebSocket auth failed: 401: Invalid token` — expected when the Angel One session expires; the system auto-reconnects and suppresses noise after 3 lines. Force a refresh with `POST /refresh-session` if stale data persists.

## 5. Webhooks not placing / wrong prices

- `Invalid API key` → regenerate with `python backend/scripts/generate_api_key.py`; never commit keys.
- `Algo trading is not enabled for this user` → enable the "Algo" checkbox in the order form.
- `Instrument with token/symbol X not found` → the symbol isn't in `instruments.csv` (refresh with `/refresh-symbols`) or in the DB last-order fallback (webhooks *without* a symbol reuse the last order's symbol — place at least one manual order first).
- **Order placed at the wrong price**: webhook orders are always MARKET and must hit `LTP fetched ... from Angel One API` in the logs. If you still see saved preference prices, the running backend predates the fix — restart it (`pm2 restart trading-backend`).
- Check `backend/logs/YYYY-MM-DD/app.log` for `[SmartStream]` and `[TargetMonitor]` lines to confirm LTP is being received and positions are being evaluated.

## 6. Targets / trailing stop-loss not triggering

1. Does the position have trailing params set (AP/SL/BE/TJ columns in UI)? The monitor only watches positions **or** holdings that have at least one of `activation_point` / `stop_loss_points` set.
2. Is the token subscribed? Log should show `[SmartStream] Subscribed to X position tokens`. This happens on server start and on every new qualifying trade — no frontend needs to be open.
3. Are LTP updates arriving? `[TargetMonitor] LTP update for token ... checking N position(s)`.
4. After a code change, restart the backend so the startup subscription runs.
5. Position stuck with `net_quantity = 0` → it was already closed or settled; the monitor filters those out.

If RESTARTING leaves positions unmonitored, check for a real column missing: `no such column: holdings.activation_point` means a migration hasn't run (see `docs/DEPLOYMENT.md` → Database migrations).

## 7. Performance / database issues

- **"database is locked"**: confirm WAL is active — `sqlite3 backend/data/app.db "PRAGMA journal_mode;"` should return `wal`. If not, delete `app.db-wal`/`app.db-shm`, restart, and tables/indexes are rebuilt on startup.
- **Slow endpoints**: verify indexes exist — `SELECT name FROM sqlite_master WHERE type='index';` should show `ix_order_user_status`, `ix_position_user_qty`, `ix_ltp_token_exch`. Slow queries can be surfaced with a timing middleware.
- LTP writes are batched; the log line `[SmartStream] Flushed N LTP updates to database` should appear every ~5s, not hundreds per second.
- SQLite is the concurrency ceiling. At sustained load, migrate to PostgreSQL (see `docs/ARCHITECTURE.md` → Multi-User & Capacity).

## 8. Common quick wins

- Backend + tunnel + frontend all need restarting after an env/URL change.
- Remove trailing slashes in `VITE_BACKEND_URL`.
- Use https for tunnels (ngrok gives one).
- After npm build on the server, repoint nginx's root and `systemctl reload nginx` (browser cache will often show the old bundle otherwise).

## Monitoring

- Backend logs: `pm2 logs trading-backend --lines 100` (prod) or `backend/logs/YYYY-MM-DD/app.log`.
- Nginx: `sudo tail -f /var/log/nginx/error.log`.
- Browser: DevTools → Network (status codes) and Console (mixed content, CORS).
- Alert-worthy signals: unique subscribed tokens >800, `database is locked` in logs, `no such column` on startup.