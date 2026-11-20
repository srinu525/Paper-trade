# Trading Page Starter

Python (Flask) + React (Vite) starter that downloads Angel One OpenAPI Scrip Master to a local CSV and provides a trading page to search + filter by **Equity / Futures / Options** with sub-filters:
- Equity → exch_seg **NSE/BSE** (default **NSE**)
- Futures → instrumenttype **FUTSTK / FUTIDX** with exch_seg **NFO/BFO** (default **NFO**)
- Options → instrumenttype **OPTSTK / OPTIDX** with exch_seg **NFO/BFO** (default **NFO**)

The UI lets you add instruments to a local watchlist and "select" one to send to the backend (stub `/subscribe`).

## 1) Backend

```bash
cd backend
python -m venv .venv && . .venv/Scripts/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env  # edit if needed
python app.py
```

- `GET /refresh-symbols` downloads and caches JSON → `instruments.csv`.
- `GET /symbols?q=RELI&kind=equity&exch=NSE&limit=50` searches with filters.
- `GET /ltp/{symbol_token}` fetches real-time OHLC data from Angel One API.
- `POST /refresh-session` refreshes Angel One API authentication.
- `POST /subscribe` expects `{ "token": "<token>", "exch_seg": "NSE|BSE|NFO|BFO" }` (stub to wire into live feed/history later).

## 2) Frontend

```bash
cd ../frontend
npm install
npm run dev
# open http://localhost:5173
```

Set `VITE_BACKEND_URL` in a `.env` file if your backend is on a different host/port.

## Angel One Integration

The app now integrates with Angel One's LTP API for real-time OHLC data. Configure these in your `.env`:

```bash
API_KEY=your_angel_one_api_key
CLIENT_CODE=your_client_code
PWD=your_password
TOTP_SECRET=your_totp_secret
```

## Notes

- The CSV auto-refreshes roughly twice a day on first `/symbols` call; use `/refresh-symbols` to force.
- Equities sometimes have `instrumenttype` empty; the backend treats empty/`EQ` as equity.
- Derivatives default exchange is **NFO**; equity default exchange is **NSE**.
- Real-time OHLC data is fetched from Angel One API when instruments are added to watchlist.

## Using with Ngrok (Public URL)

If you're getting 404 errors or "Unexpected token '<'" errors when using ngrok:

1. **Update frontend/.env with your ngrok URL:**
   ```bash
   # Windows
   update-ngrok-url.bat
   
   # Linux/Mac
   chmod +x update-ngrok-url.sh
   ./update-ngrok-url.sh
   ```

2. **Or manually edit `frontend/.env`:**
   ```env
   VITE_BACKEND_URL=https://your-ngrok-url.ngrok-free.app
   ```

3. **Restart frontend:**
   ```bash
   cd frontend
   npm run dev
   ```

4. **Clear browser cache** (Ctrl+Shift+R)

## Documentation

Docs live in [`docs/`](docs/):

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — system design, endpoints, data model, sessions, live-data/target-monitor flow, capacity, performance.
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — Ubuntu/EC2 + Nginx + PM2 production setup, SSL, backups, migrations.
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) — common issues and fixes (login, blank page/404, webhooks, targets, DB locks).
- [docs/FEATURES.md](docs/FEATURES.md) — targets & trailing stop-loss, holdings monitoring, webhooks reference, UI, verification.

For tunnels (ngrok/cloudflare) see [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) section "Blank page / 404 / `Unexpected token '<'`".
