# Watchlist Cleanup - Removed OHLC Display

## Changes Made

### 1. Frontend - Watchlist Component
**File**: `frontend/src/components/Watchlist.jsx`

**Removed**:
- OHLC data state (`ohlcData`)
- `fetchOhlcData()` function
- OHLC data fetching on item change
- High/Low hit detection logic
- Display of Open, High, Low, Close values
- Display of price change and percentage change from close

**Kept**:
- LTP (Last Traded Price) display with color animation
- Symbol and token display
- Refresh button (now only refreshes session and stream)
- Remove button

**Result**: Cleaner, simpler watchlist showing only symbol, token, and current LTP.

### 2. Frontend - AuthClient
**File**: `frontend/src/lib/AuthClient.js`

**Removed**:
- `getLTP()` function - was fetching OHLC data from backend
- `getOHLC()` function - wrapper around getLTP

**Result**: Removed unused API client functions.

### 3. Backend - OHLC Router
**File**: `backend/routers/ohlc.py`

**Removed**:
- `/ltp/{symbol_token}` endpoint - was fetching LTP/OHLC from Angel One API
- `/ohlc/{instrument_token}` legacy endpoint - was redirecting to LTP endpoint

**Kept**:
- `/refresh-session` endpoint - still used by watchlist refresh button

**Result**: Removed unused backend endpoints while keeping session refresh functionality.

## Why These Changes?

1. **Simplified UI**: The watchlist now shows only essential information (symbol and LTP)
2. **Reduced API Calls**: No more OHLC data fetching on every symbol change
3. **Better Performance**: Less state management and fewer re-renders
4. **Cleaner Code**: Removed unused functions and endpoints

## What Still Works

- Real-time LTP updates via WebSocket
- LTP color animation (green for up, red for down)
- Symbol selection for order placement
- Watchlist add/remove functionality
- Session and stream refresh

## Testing

After these changes, verify:
1. Watchlist displays symbol and LTP correctly
2. LTP updates in real-time with color changes
3. Refresh button still works (refreshes session and stream)
4. Order form still works when symbol is selected
5. No console errors in browser or backend

## Files Modified

1. `frontend/src/components/Watchlist.jsx` - Removed OHLC display and logic
2. `frontend/src/lib/AuthClient.js` - Removed getLTP and getOHLC functions
3. `backend/routers/ohlc.py` - Removed LTP and OHLC endpoints

## Migration Notes

- No database changes required
- No breaking changes to other components
- WebSocket LTP streaming continues to work as before
- All other features (orders, positions, holdings) unaffected
