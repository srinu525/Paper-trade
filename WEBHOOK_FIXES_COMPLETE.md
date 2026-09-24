# Webhook Fixes - Complete Summary

## Issues Fixed

### 1. Webhook Using Wrong Symbol Price ✅
**Problem**: When triggering orders via webhook with a symbol different from watchlist symbols, the system was using the watchlist symbol's market price instead of the actual symbol's price.

**Root Causes**:
- Inconsistent symbol resolution (token vs trading symbol)
- LTP cache only contained watchlist symbols
- Exchange segment format mismatches (NSE vs NSE_EQ)
- **CRITICAL**: Database fallback returned stale prices
- Insufficient logging to debug price sources

**Solutions**:
- Enhanced symbol resolution in webhook handler with proper logging
- **CRITICAL FIX**: Removed database fallback for market orders
- Added `require_fresh` parameter to force fresh API fetch
- Market orders always fetch fresh from Angel One API
- Added exchange segment normalization
- Comprehensive logging at every step

### 2. Exchange Segment Normalization ✅
**Problem**: System had inconsistent exchange formats causing lookup failures.

**Formats**:
- CSV: "NSE", "BSE", "NFO"
- Schemas: "NSE_EQ", "BSE_EQ", "NSE_FNO", "BSE_FNO"
- EXCHANGE_TYPES: "NSE", "NFO", "BSE", "BFO"

**Solution**:
- Extended EXCHANGE_MAP to handle all variations
- Created `normalize_exchange()` helper function
- Consistent normalization across the codebase

## Files Modified

### 1. `backend/routers/tradingview.py`
**Changes**:
- Added logging when webhook receives symbol
- Improved instrument lookup (token first, then symbol)
- Explicitly use canonical token from CSV
- Log resolved instrument details (symbol, token, exchange)

**Key Code**:
```python
logger.info(f"Webhook received with symbol: {symboltoken}")
instrument = get_instrument(token=str(symboltoken))
if not instrument:
    instrument = get_instrument(symbol=str(symboltoken))
symboltoken = instrument['token']  # Use canonical token
logger.info(f"Webhook resolved to instrument: {instrument['symbol']} (token: {symboltoken}, exchange: {instrument.get('exch_seg')})")
```

### 2. `backend/services/order_service.py`
**Changes**:
- Added `require_fresh` parameter to `_get_ltp()`
- **CRITICAL**: Removed database fallback (stale data risk)
- Market orders use `require_fresh=True` (always fresh from API)
- Limit orders use `require_fresh=False` (can use cache)
- Added exchange normalization
- Enhanced logging at each LTP lookup step
- Cache updated after successful API fetch
- Emergency fallback to cache only if API fails

**Key Code**:
```python
def _get_ltp(self, instrument_token, exch_seg, tradingsymbol, require_fresh=False):
    from core.constants import normalize_exchange
    normalized_exch = normalize_exchange(exch_seg)
    
    if not require_fresh:
        # Check cache for limit orders
        ltp = smart_stream_manager._last_ltp.get(token_key)
        if ltp:
            return ltp
    
    # Fetch fresh from Angel One API
    ltp = smart_api.ltpData(normalized_exch, tradingsymbol, instrument_token)
    
    # Update cache
    smart_stream_manager._last_ltp[token_key] = ltp
    
    return ltp

# In place_order:
is_market_order = order_create.order_type.upper() == "MARKET"
ltp = self._get_ltp(
    order_create.instrument_token,
    order_create.exch_seg,
    order_create.symbol,
    require_fresh=is_market_order  # Fresh for market, cache OK for limit
)
```

### 3. `backend/core/constants.py`
**Changes**:
- Extended EXCHANGE_MAP with variations
- Added `normalize_exchange()` helper function

**Key Code**:
```python
EXCHANGE_MAP = {
    "NSE": ExchangeTypes.NSE,
    "NFO": ExchangeTypes.NFO,
    "BSE": ExchangeTypes.BSE,
    "BFO": ExchangeTypes.BFO,
    "NSE_EQ": ExchangeTypes.NSE,
    "BSE_EQ": ExchangeTypes.BSE,
    "NSE_FNO": ExchangeTypes.NFO,
    "BSE_FNO": ExchangeTypes.BFO,
}

def normalize_exchange(exch_seg: str) -> str:
    """Normalize exchange segment to base format."""
    # Handles NSE_EQ -> NSE, NSE_FNO -> NFO, etc.
```

## How It Works Now

### Webhook Flow
1. **Receive webhook** with symbol (token or trading symbol)
2. **Log received symbol**
3. **Lookup instrument** in CSV (try token, then symbol)
4. **Extract canonical token** from instrument
5. **Normalize exchange** (NSE_EQ → NSE)
6. **Fetch FRESH LTP** (for market orders):
   - Skip cache and database
   - Fetch directly from Angel One API
   - Update cache with fresh data
   - Emergency fallback to cache if API fails
7. **Log every step** for debugging
8. **Place order** with correct, fresh price

### Exchange Normalization
```
NSE_EQ  → NSE
BSE_EQ  → BSE
NSE_FNO → NFO
BSE_FNO → BFO
NSE     → NSE (unchanged)
NFO     → NFO (unchanged)
```

## Testing

### Test 1: Webhook with Non-Watchlist Symbol
```bash
curl -X POST http://localhost:5000/tradingview \
  -H "Content-Type: application/json" \
  -d '{
    "api_key": "your_api_key",
    "action": "BUY",
    "symbol": "RELIANCE-EQ",
    "quantity": 1
  }'
```

**Expected Logs**:
```
Webhook received with symbol: RELIANCE-EQ
Looking up instrument for: RELIANCE-EQ
Webhook resolved to instrument: RELIANCE-EQ (token: 2885, exchange: NSE)
Fetching fresh LTP for RELIANCE-EQ (token: 2885, exch: NSE) from Angel One API
LTP for RELIANCE-EQ (token: 2885, exch: NSE) from Angel One API: 1234.56
```

### Test 2: Webhook with Token
```bash
curl -X POST http://localhost:5000/tradingview \
  -H "Content-Type: application/json" \
  -d '{
    "api_key": "your_api_key",
    "action": "BUY",
    "symbol": "2885",
    "quantity": 1
  }'
```

**Expected**: Same result as Test 1

### Test 3: Webhook with Exchange Variation
```bash
curl -X POST http://localhost:5000/tradingview \
  -H "Content-Type: application/json" \
  -d '{
    "api_key": "your_api_key",
    "action": "BUY",
    "symbol": "RELIANCE-EQ",
    "quantity": 1,
    "exchange": "NSE_EQ"
  }'
```

**Expected**: Exchange normalized to "NSE", order placed successfully

### Test 4: Exchange Normalization
```python
from backend.core.constants import normalize_exchange

assert normalize_exchange("NSE_EQ") == "NSE"
assert normalize_exchange("NSE") == "NSE"
assert normalize_exchange("NSE_FNO") == "NFO"
assert normalize_exchange("BSE_EQ") == "BSE"
assert normalize_exchange("BSE_FNO") == "BFO"
```

## Benefits

1. **Accurate Pricing**: Market orders always use fresh, current prices from API
2. **No Stale Data**: Database fallback removed for market orders
3. **Flexibility**: Works with token or trading symbol
4. **Robustness**: Handles exchange format variations
5. **Debuggability**: Comprehensive logging for troubleshooting
6. **Smart Caching**: Limit orders can use cache, market orders get fresh data
7. **Reliability**: Emergency fallback to cache if API fails
8. **Consistency**: Normalized exchange handling across codebase

## Monitoring

Check logs at `backend/logs/YYYY-MM-DD/app.log` for:
- Symbol resolution steps
- LTP lookup sources (cache/database/API)
- Exchange normalization
- Any errors or warnings

## Next Steps

1. Test with various symbols (equity, futures, options)
2. Test with different exchange formats
3. Monitor logs for any issues
4. Verify orders are placed at correct prices
5. Test with high-frequency webhook calls

## Related Documentation

- `WEBHOOK_FRESH_LTP_FIX.md` - Critical fix for stale database fallback
- `WEBHOOK_SAMPLES.md` - Webhook payload examples
- `backend/routers/tradingview.py` - Webhook endpoint implementation
- `backend/services/order_service.py` - Order placement and LTP logic
- `backend/core/constants.py` - Exchange constants and normalization
