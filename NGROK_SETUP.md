# Ngrok Public URL Setup Guide

## Problem
When using ngrok to expose your local backend, the frontend gets HTML error pages (404) instead of JSON because:
1. Frontend is still pointing to `localhost:5000` 
2. Ngrok requires proper CORS and URL configuration
3. Some routes weren't properly exposed

## Solution

### Step 1: Update Frontend Environment

Edit `frontend/.env`:
```env
# Replace with your ngrok URL (without trailing slash)
VITE_BACKEND_URL=https://your-ngrok-url.ngrok-free.app
```

**Example:**
```env
VITE_BACKEND_URL=https://unstopped-mardell-irresistibly.ngrok-free.app
```

### Step 2: Rebuild Frontend

```bash
cd frontend
npm run build
# Or if running dev server:
npm run dev
```

The dev server will automatically pick up the new environment variable.

### Step 3: Start Backend with Ngrok

```bash
# Terminal 1: Start backend
cd backend
.venv\Scripts\activate  # Windows
# source .venv/bin/activate  # Linux/Mac
python main.py

# Terminal 2: Start ngrok
ngrok http 5000
```

Copy the ngrok URL (e.g., `https://abc123.ngrok-free.app`) and update `frontend/.env` with it.

### Step 4: Verify All Endpoints

The backend now exposes these endpoints:
- ✅ `/auth/login` - Authentication
- ✅ `/auth/register` - Registration
- ✅ `/preferences` - User preferences (GET/PUT)
- ✅ `/watchlist` - Watchlist management
- ✅ `/orders` - Order management
- ✅ `/trades` - Trade history
- ✅ `/positions` - Current positions
- ✅ `/holdings` - Holdings
- ✅ `/portfolio/summary` - Portfolio summary
- ✅ `/ltp/{token}` - Live price data
- ✅ `/refresh-session` - Refresh Angel One session
- ✅ `/ws` - WebSocket connection

## Testing

1. Open browser console (F12)
2. Check Network tab
3. All API calls should return JSON, not HTML
4. Look for 200 status codes instead of 404

## Common Issues

### Issue 1: Still getting 404 errors
**Solution:** Clear browser cache and hard reload (Ctrl+Shift+R)

### Issue 2: CORS errors
**Solution:** Backend already has `allow_origins=["*"]` configured. If still seeing errors, check ngrok is running.

### Issue 3: WebSocket not connecting
**Solution:** Ngrok free tier supports WebSockets. Ensure you're using `wss://` protocol:
```javascript
// AuthClient.js handles this automatically
buildWebSocketUrl('/ws')
```

### Issue 4: Ngrok "Visit Site" warning page
**Solution:** Add ngrok skip header in backend:
```python
# Already configured in main.py CORS middleware
```

## Production Deployment

For production, don't use ngrok. Instead:

1. **Deploy backend to cloud** (AWS, DigitalOcean, etc.)
2. **Get a real domain** (e.g., `api.yourdomain.com`)
3. **Update frontend .env:**
   ```env
   VITE_BACKEND_URL=https://api.yourdomain.com
   ```
4. **Build and deploy frontend:**
   ```bash
   cd frontend
   npm run build
   # Upload dist/ folder to hosting (Netlify, Vercel, S3, etc.)
   ```

## Quick Fix Checklist

- [ ] Backend running on port 5000
- [ ] Ngrok running: `ngrok http 5000`
- [ ] Frontend `.env` updated with ngrok URL
- [ ] Frontend rebuilt or dev server restarted
- [ ] Browser cache cleared
- [ ] All API calls returning JSON (check Network tab)

## Environment Variables Reference

### Backend `.env`
```env
API_KEY=your_angel_one_api_key
CLIENT_CODE=your_client_code
PWD=your_password
TOTP_SECRET=your_totp_secret
SECRET_KEY=your-secret-key-for-jwt
HOST=0.0.0.0
PORT=5000
```

### Frontend `.env`
```env
# Local development
VITE_BACKEND_URL=http://localhost:5000

# Ngrok tunnel
VITE_BACKEND_URL=https://your-ngrok-url.ngrok-free.app

# Production
VITE_BACKEND_URL=https://api.yourdomain.com
```

## Ngrok Pro Tips

1. **Free tier limitations:**
   - URL changes every restart
   - 40 connections/minute limit
   - Session timeout after 2 hours

2. **Paid tier benefits:**
   - Custom subdomain (e.g., `myapp.ngrok.io`)
   - No connection limits
   - No session timeout

3. **Alternative to ngrok:**
   - **localtunnel:** `npx localtunnel --port 5000`
   - **serveo:** `ssh -R 80:localhost:5000 serveo.net`
   - **cloudflared:** Cloudflare Tunnel (free, no limits)

## Cloudflare Tunnel (Better Alternative)

```bash
# Install cloudflared
# Windows: Download from https://developers.cloudflare.com/cloudflare-one/connections/connect-apps/install-and-setup/installation/

# Start tunnel
cloudflared tunnel --url http://localhost:5000

# Copy the URL (e.g., https://abc-def-ghi.trycloudflare.com)
# Update frontend/.env with this URL
```

Benefits over ngrok:
- ✅ No connection limits
- ✅ No session timeout
- ✅ Faster
- ✅ Free forever

## Troubleshooting Commands

```bash
# Check if backend is running
curl http://localhost:5000/health

# Check if ngrok is forwarding
curl https://your-ngrok-url.ngrok-free.app/health

# Test authentication
curl -X POST https://your-ngrok-url.ngrok-free.app/auth/login \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=test@example.com&password=test123"

# Check WebSocket
# Open browser console and run:
# new WebSocket('wss://your-ngrok-url.ngrok-free.app/ws')
```
