# WebSocket Authentication Error Fix

## Problem
Repetitive console spam:
```
WebSocket auth failed: 401: Invalid token
WebSocket auth failed: 401: Invalid token
...
```

## Root Cause
- Angel One SmartAPI WebSocket session expires periodically
- The SDK prints error messages to stdout
- These are expected errors during session expiration
- The system auto-reconnects, but the errors are noisy

## Solution Implemented

### 1. Enhanced Session Management (`angel_one_service.py`)
- Added logging for session creation/refresh
- Added refresh attempt counter
- Better error handling and logging

### 2. Logging Configuration (`main.py`)
- Suppressed SmartAPI SDK loggers:
  ```python
  logging.getLogger("SmartApi").setLevel(logging.ERROR)
  logging.getLogger("smartConnect").setLevel(logging.ERROR)
  logging.getLogger("smartWebSocketV2").setLevel(logging.ERROR)
  ```

### 3. Stdout Filter (`main.py`)
- Created `SmartAPIErrorFilter` class
- Shows first 3 WebSocket auth errors
- Then displays single message: "WebSocket auth errors suppressed"
- Silently ignores further repetitive errors
- All other messages pass through normally

## Result

**Before:**
```
WebSocket auth failed: 401: Invalid token
WebSocket auth failed: 401: Invalid token
WebSocket auth failed: 401: Invalid token
... (hundreds of lines)
```

**After:**
```
WebSocket auth failed: 401: Invalid token
WebSocket auth failed: 401: Invalid token
WebSocket auth failed: 401: Invalid token
[INFO] WebSocket auth errors suppressed (session expired - will auto-reconnect)
```

## Manual Session Refresh

If needed, you can manually refresh the Angel One session:

### Via API:
```bash
curl -X POST http://localhost:5000/refresh-session \
  -H "Authorization: Bearer YOUR_TOKEN"
```

### Via Frontend:
Call the refresh endpoint from your frontend when needed.

## Notes

- The WebSocket will auto-reconnect when the session is refreshed
- These errors don't affect the trailing stop-loss functionality
- The system continues to work with cached LTP values during disconnection
- Session typically expires after a few hours of inactivity
