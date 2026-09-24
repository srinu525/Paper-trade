# Login Troubleshooting Guide

## Current Issue
Login request is being sent but backend is not responding.

## Steps to Fix

### 1. Check if Backend is Running

Open Command Prompt and run:
```bash
netstat -ano | findstr :5000
```

If you see output, the backend is running. If not, you need to start it.

### 2. Start the Backend

Navigate to the backend folder and run:
```bash
cd backend
python main.py
```

You should see output like:
```
INFO:     Uvicorn running on http://0.0.0.0:5000
```

### 3. Test Backend Directly

Open a browser and go to:
```
http://localhost:5000/health
```

You should see a JSON response like:
```json
{"ok": true, "exists": true, ...}
```

### 4. Restart Frontend

After confirming backend is running:
```bash
cd frontend
npm run dev
```

### 5. Test Login

- Access via ngrok URL: https://unstopped-mardell-irresistibly.ngrok-free.dev/
- Or access via local network: http://YOUR_IP:5173/

Try logging in with:
- Email: test@gmail.com
- Password: (your password - at least 6 characters)

If user doesn't exist, click "Create account" to register first.

## Common Issues

### "Previously it worked fine"
If login worked before but doesn't now, the backend process likely stopped. Restart it.

### Mixed Content Error
If you see "Mixed Content" error in browser console, you're using HTTPS (ngrok) but trying to access HTTP backend directly. Solution: Use relative URLs (already configured) and make sure Vite dev server is running.

### "Cannot connect to server"
- Backend not running on port 5000
- Firewall blocking port 5000
- Wrong IP address in .env file (if not using ngrok)

## Network Access Setup

### For ngrok (HTTPS tunnel):
1. Backend: Running on localhost:5000
2. Frontend: Running on localhost:5173 with proxy configured
3. Access: Use your ngrok URL
4. VITE_BACKEND_URL should be empty (uses relative URLs)

### For local network access:
1. Find your IP: Run `ipconfig` in Command Prompt, note IPv4 Address
2. Update frontend/.env:
   ```
   VITE_BACKEND_URL=http://YOUR_IP:5000
   ```
3. Restart frontend: Ctrl+C then `npm run dev`
4. Access from other devices: http://YOUR_IP:5173/

## Check Browser Console

Press F12 in browser and look for error messages. Common errors:

1. **"Failed to fetch"** - Backend not running or wrong URL
2. **"Mixed Content"** - Using HTTPS page with HTTP backend (use proxy)
3. **"CORS error"** - Backend CORS not configured (already fixed in .env)
4. **"Incorrect email or password"** - User doesn't exist, try registering first
5. **No error, just stops** - Backend not running on port 5000

## Current Configuration

### Backend (.env):
- PORT=5000
- HOST=0.0.0.0
- FRONTEND_ORIGINS=*

### Frontend (.env):
- VITE_BACKEND_URL= (empty - uses proxy/relative URLs)

### Vite Proxy:
Configured to forward all API requests to http://localhost:5000
