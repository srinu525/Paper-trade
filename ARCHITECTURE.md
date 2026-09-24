# Application Architecture & Request Flow

## Current Setup (With Ngrok)

```
┌─────────────────────────────────────────────────────────────────┐
│                         Browser                                  │
│  (Running at: https://your-ngrok-url.ngrok-free.app)           │
│                                                                  │
│  Frontend (React + Vite)                                        │
│  - Reads VITE_BACKEND_URL from .env                            │
│  - Makes API calls to backend                                   │
└────────────────────┬────────────────────────────────────────────┘
                     │
                     │ HTTP/HTTPS Requests
                     │ (e.g., GET /preferences, POST /orders)
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Ngrok Tunnel                                  │
│  Public URL: https://your-ngrok-url.ngrok-free.app             │
│  Forwards to: http://localhost:5000                             │
└────────────────────┬────────────────────────────────────────────┘
                     │
                     │ Forwards requests
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────┐
│                Backend (FastAPI + Python)                        │
│  Running at: http://localhost:5000                              │
│                                                                  │
│  Endpoints:                                                      │
│  ✓ /auth/login, /auth/register                                 │
│  ✓ /preferences (GET/PUT)                                       │
│  ✓ /watchlist                                                   │
│  ✓ /orders, /trades, /positions, /holdings                     │
│  ✓ /portfolio/summary                                           │
│  ✓ /ltp/{token}, /refresh-session                              │
│  ✓ /ws (WebSocket)                                              │
└────────────────────┬────────────────────────────────────────────┘
                     │
                     │ API Calls
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────┐
│                  Angel One API                                   │
│  - Live market data (LTP, OHLC)                                 │
│  - Authentication (TOTP)                                         │
│  - SmartAPI WebSocket                                            │
└─────────────────────────────────────────────────────────────────┘
```

## The Problem (Before Fix)

```
Browser
  │
  │ Tries to call: http://localhost:5000/preferences
  │ (But localhost:5000 doesn't exist in browser's context!)
  │
  ▼
❌ Connection Failed
   Browser's localhost ≠ Your computer's localhost
```

## The Solution (After Fix)

```
Browser
  │
  │ Calls: https://your-ngrok-url.ngrok-free.app/preferences
  │ (Public URL that works from anywhere!)
  │
  ▼
Ngrok Tunnel
  │
  │ Forwards to: http://localhost:5000/preferences
  │
  ▼
✅ Backend responds with JSON
```

## Request Flow Example

### 1. User Logs In

```
Browser                    Ngrok                     Backend
  │                         │                          │
  │ POST /auth/login        │                          │
  ├────────────────────────>│                          │
  │                         │ Forward                  │
  │                         ├─────────────────────────>│
  │                         │                          │ Validate credentials
  │                         │                          │ Generate JWT token
  │                         │                          │
  │                         │         Response         │
  │                         │<─────────────────────────┤
  │      Response           │                          │
  │<────────────────────────┤                          │
  │ {"access_token": "..."}│                          │
```

### 2. User Loads Preferences

```
Browser                    Ngrok                     Backend
  │                         │                          │
  │ GET /preferences        │                          │
  │ Authorization: Bearer   │                          │
  ├────────────────────────>│                          │
  │                         │ Forward                  │
  │                         ├─────────────────────────>│
  │                         │                          │ Verify JWT
  │                         │                          │ Query database
  │                         │                          │
  │                         │         Response         │
  │                         │<─────────────────────────┤
  │      Response           │                          │
  │<────────────────────────┤                          │
  │ {"preferences": {...}}  │                          │
```

### 3. WebSocket Connection

```
Browser                    Ngrok                     Backend
  │                         │                          │
  │ WS /ws                  │                          │
  ├────────────────────────>│                          │
  │                         │ Upgrade to WebSocket     │
  │                         ├─────────────────────────>│
  │                         │                          │
  │                         │    WebSocket Established │
  │                         │<─────────────────────────┤
  │   WebSocket Connected   │                          │
  │<────────────────────────┤                          │
  │                         │                          │
  │ Subscribe: NSE:3787     │                          │
  ├────────────────────────>│─────────────────────────>│
  │                         │                          │ Subscribe to Angel One
  │                         │                          │
  │                         │      Live Price Updates  │
  │<────────────────────────┤<─────────────────────────┤
  │ {"ltp": 1234.56}        │                          │
```

## Environment Configuration

### Development (Local Only)

```
Frontend .env:
VITE_BACKEND_URL=http://localhost:5000

Backend .env:
HOST=127.0.0.1
PORT=5000
```

**Access:** http://localhost:5173 (frontend) → http://localhost:5000 (backend)

### Development (With Ngrok)

```
Frontend .env:
VITE_BACKEND_URL=https://your-ngrok-url.ngrok-free.app

Backend .env:
HOST=0.0.0.0  # Important! Must bind to 0.0.0.0 for ngrok
PORT=5000
```

**Access:** https://your-ngrok-url.ngrok-free.app (both frontend & backend)

### Production

```
Frontend .env:
VITE_BACKEND_URL=https://api.yourdomain.com

Backend .env:
HOST=0.0.0.0
PORT=5000
```

**Access:** https://yourdomain.com (frontend) → https://api.yourdomain.com (backend)

## Data Flow

```
┌──────────────┐
│   Browser    │
│              │
│  - Auth Token│
│  - Watchlist │
│  - UI State  │
└──────┬───────┘
       │
       │ API Calls (REST)
       │ WebSocket (Live Data)
       │
       ▼
┌──────────────┐
│   Backend    │
│              │
│  - SQLite DB │
│  - Sessions  │
│  - Orders    │
└──────┬───────┘
       │
       │ Market Data API
       │ WebSocket Stream
       │
       ▼
┌──────────────┐
│  Angel One   │
│              │
│  - Live LTP  │
│  - OHLC Data │
│  - Auth      │
└──────────────┘
```

## Database Schema

```
┌─────────────┐
│    Users    │
├─────────────┤
│ id          │
│ email       │
│ password    │
└──────┬──────┘
       │
       │ 1:N
       │
       ▼
┌─────────────────┐     ┌──────────────┐     ┌──────────────┐
│  Preferences    │     │   Watchlist  │     │    Orders    │
├─────────────────┤     ├──────────────┤     ├──────────────┤
│ user_id         │     │ user_id      │     │ user_id      │
│ key             │     │ symbol       │     │ symbol       │
│ value           │     │ token        │     │ quantity     │
└─────────────────┘     │ exch_seg     │     │ price        │
                        └──────────────┘     │ status       │
                                             └──────┬───────┘
                                                    │
                                                    │ 1:N
                                                    │
                        ┌──────────────┐           ▼
                        │   Holdings   │     ┌──────────────┐
                        ├──────────────┤     │    Trades    │
                        │ user_id      │     ├──────────────┤
                        │ symbol       │     │ user_id      │
                        │ quantity     │     │ order_id     │
                        │ avg_price    │     │ symbol       │
                        └──────────────┘     │ quantity     │
                                             │ price        │
                        ┌──────────────┐     └──────────────┘
                        │  Positions   │
                        ├──────────────┤
                        │ user_id      │
                        │ symbol       │
                        │ quantity     │
                        │ avg_price    │
                        └──────────────┘
```

## Security Flow

```
1. User Registration
   ├─> Hash password (bcrypt)
   ├─> Store in database
   └─> Return success

2. User Login
   ├─> Verify password
   ├─> Generate JWT token (expires in 7 days)
   └─> Return token

3. Protected Endpoints
   ├─> Extract JWT from Authorization header
   ├─> Verify token signature
   ├─> Decode user_id
   ├─> Load user from database
   └─> Execute endpoint logic

4. Angel One Integration
   ├─> Generate TOTP from secret
   ├─> Login to Angel One API
   ├─> Store session token
   └─> Use for market data requests
```

## Performance Optimizations

1. **Caching**
   - Portfolio summary cached for 10 seconds
   - Instruments CSV cached until stale

2. **WebSocket**
   - Single connection for all subscriptions
   - Batched token subscriptions
   - Automatic reconnection

3. **Database**
   - Indexed queries on user_id
   - Triggers for automatic P&L calculation
   - Connection pooling

4. **Compression**
   - GZip middleware for responses > 1KB
   - Reduces bandwidth by ~70%

## Monitoring & Debugging

### Backend Logs
```bash
# View logs
tail -f backend/logs/$(date +%Y-%m-%d)/app.log

# Check PM2 logs (if using PM2)
pm2 logs trading-backend
```

### Frontend Console
```javascript
// Check backend URL
console.log(import.meta.env.VITE_BACKEND_URL)

// Check WebSocket connection
// Look for: "WebSocket connected for progress updates"
```

### Network Tab
- All API calls should return JSON
- Status codes should be 200 (success) or 401 (unauthorized)
- No 404 errors

## Scaling Considerations

### Current Limitations
- SQLite (single file database)
- Single backend instance
- No load balancing

### Future Improvements
1. **Database:** Migrate to PostgreSQL
2. **Caching:** Add Redis for sessions
3. **Load Balancing:** Multiple backend instances
4. **CDN:** Serve frontend from CDN
5. **Monitoring:** Add Prometheus + Grafana
