# Angel One LTP API Integration

This document describes the integration of Angel One's LTP (Last Traded Price) API to fetch real-time OHLC data.

## Backend Changes

### New Endpoint: `/ltp/{symbol_token}`
- **Method**: GET
- **Parameters**:
  - `symbol_token`: The instrument token
  - `exchange`: Exchange (default: NSE)
  - `tradingsymbol`: Trading symbol (optional)
- **Response**: OHLC data with LTP from Angel One API

### New Endpoint: `/refresh-session`
- **Method**: POST
- **Purpose**: Refresh Angel One API session when authentication expires
- **Response**: Status message

### Configuration Required
Add these environment variables to your `.env` file:
```
API_KEY=your_angel_one_api_key
CLIENT_CODE=your_client_code
PWD=your_password
TOTP_SECRET=your_totp_secret
```

## Frontend Changes

### New Functions in AuthClient.js
- `getLTP(token, symbolToken, exchange, tradingSymbol)`: Fetch LTP data directly
- `refreshAngelSession(token)`: Refresh Angel One API session

### Updated Watchlist Component
- Automatic session refresh on authentication errors
- New refresh session button (🔑 icon)
- Improved error handling with fallback mechanisms
- Real-time OHLC data display from Angel One API

## Data Format

The Angel One API returns data in this format:
```json
{
  "exchange": "NSE",
  "tradingsymbol": "SBIN-EQ",
  "symboltoken": "3045",
  "open": "18600",
  "high": "19125",
  "low": "18500",
  "close": "18780",
  "ltp": "19100"
}
```

The frontend automatically converts string values to numbers for display.

## Usage

1. Ensure Angel One API credentials are configured in `.env`
2. Start the backend server
3. In the frontend, add instruments to watchlist
4. OHLC data will be fetched automatically from Angel One API
5. Use the refresh buttons if data is not updating

## Error Handling

- Automatic session refresh on authentication errors
- Fallback to existing OHLC endpoints if Angel One API fails
- Manual session refresh button for troubleshooting
- Retry mechanism with exponential backoff

## Benefits

- Real-time OHLC data directly from Angel One
- No dependency on local database for live data
- Automatic session management
- Robust error handling and fallbacks