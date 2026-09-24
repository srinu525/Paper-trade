# Quick Fix for "Unexpected token '<'" Errors

## The Problem
You're seeing these errors in the browser console:
```
Failed to load preferences: SyntaxError: Unexpected token '<', "<!DOCTYPE "... is not valid JSON
PUT https://your-ngrok-url/preferences 404 (Not Found)
```

This means the frontend is receiving HTML (404 error pages) instead of JSON from the backend.

## The Solution (3 Steps)

### Step 1: Update Frontend URL

**Option A: Use the script (Easiest)**
```bash
# Windows
update-ngrok-url.bat

# Linux/Mac
chmod +x update-ngrok-url.sh
./update-ngrok-url.sh
```

**Option B: Manual edit**
Edit `frontend/.env`:
```env
VITE_BACKEND_URL=https://unstopped-mardell-irresistibly.ngrok-free.app
```
(Replace with YOUR actual ngrok URL)

### Step 2: Restart Frontend

```bash
cd frontend

# Stop the dev server (Ctrl+C)
# Then restart:
npm run dev
```

### Step 3: Clear Browser Cache

Press `Ctrl + Shift + R` (Windows/Linux) or `Cmd + Shift + R` (Mac)

## Verify It's Working

1. Open browser console (F12)
2. Go to Network tab
3. Refresh the page
4. Look for API calls (preferences, positions, holdings, etc.)
5. They should show:
   - ✅ Status: 200 (not 404)
   - ✅ Response: JSON data (not HTML)

## Still Not Working?

### Check 1: Is Backend Running?
```bash
# Open http://localhost:5000/health in browser
# Should show: {"ok": true, "exists": true}
```

### Check 2: Is Ngrok Running?
```bash
# Open https://your-ngrok-url.ngrok-free.app/health in browser
# Should show: {"ok": true, "exists": true}
```

### Check 3: Is Frontend Using Correct URL?
```bash
# Check browser console for this log:
# [AuthClient] login() - BACKEND_BASE: https://your-ngrok-url.ngrok-free.app
```

### Check 4: Restart Everything
```bash
# Terminal 1: Backend
cd backend
.venv\Scripts\activate
python main.py

# Terminal 2: Ngrok
ngrok http 5000

# Terminal 3: Frontend
cd frontend
npm run dev
```

## Common Mistakes

❌ **Mistake 1:** Forgot to update `frontend/.env`
✅ **Fix:** Run `update-ngrok-url.bat` or manually edit the file

❌ **Mistake 2:** Didn't restart frontend after changing .env
✅ **Fix:** Stop (Ctrl+C) and restart `npm run dev`

❌ **Mistake 3:** Browser cached old URL
✅ **Fix:** Hard reload with `Ctrl + Shift + R`

❌ **Mistake 4:** Ngrok URL has trailing slash
✅ **Fix:** Remove trailing slash: `https://abc.ngrok-free.app` (not `https://abc.ngrok-free.app/`)

❌ **Mistake 5:** Using http instead of https
✅ **Fix:** Ngrok provides https by default, use it: `https://abc.ngrok-free.app`

## Alternative: Use Cloudflare Tunnel (Better than Ngrok)

Cloudflare Tunnel is free with no limits:

```bash
# Install cloudflared
# Download from: https://developers.cloudflare.com/cloudflare-one/connections/connect-apps/install-and-setup/installation/

# Start tunnel
cloudflared tunnel --url http://localhost:5000

# Copy the URL (e.g., https://abc-def.trycloudflare.com)
# Update frontend/.env with this URL
```

Benefits:
- ✅ No connection limits
- ✅ No session timeout
- ✅ URL stays same for 24 hours
- ✅ Faster than ngrok

## Test Commands

```bash
# Test backend locally
curl http://localhost:5000/health

# Test backend via ngrok
curl https://your-ngrok-url.ngrok-free.app/health

# Test login
curl -X POST https://your-ngrok-url.ngrok-free.app/auth/login \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=test@example.com&password=test123"
```

## Expected vs Actual

### ❌ What You're Seeing (Wrong)
```
Response: <!DOCTYPE html><html>...404 Not Found...</html>
Status: 404
Content-Type: text/html
```

### ✅ What You Should See (Correct)
```
Response: {"preferences": {"orderForm_transactionType": "BUY"}}
Status: 200
Content-Type: application/json
```

## Need More Help?

See detailed guides:
- [NGROK_SETUP.md](NGROK_SETUP.md) - Complete ngrok setup
- [DEPLOYMENT.md](DEPLOYMENT.md) - Production deployment
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md) - General troubleshooting

## Summary

The fix is simple:
1. Update `frontend/.env` with your ngrok URL
2. Restart frontend dev server
3. Clear browser cache

That's it! 🎉
