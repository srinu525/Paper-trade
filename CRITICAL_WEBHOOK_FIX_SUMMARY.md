# Critical Webhook Fix Summary

## What Was Fixed

### The Problem
Webhooks were using WRONG prices - either watchlist symbol prices or STALE database prices instead of the actual symbol's current market price.

### The Root Cause
1. Symbol resolution wasn't consistent
2. LTP lookup had a STALE database fallback
3. Exchange formats weren't normalized
4. No fresh data requirement for market orders

## The Solution

### 1. Fresh Data Requirement (CRITICAL)
**Before**: Cache → Database (STALE!) → API
**After**: API (FRESH!) → Cache update → Emergency cache fallback

```python
# Market orders ALWAYS get fresh data
is_market_order = order_create.order_type.upper() == "MARKET"
ltp = self._get_ltp(
    instrument_token,
    exch_seg,
    symbol,
    require_fresh=is_market_order  # TRUE for market orders
)
```

### 2. Symbol Resolution
- Webhook symbol → Lookup in CSV (token or name)
- Extract canonical token
- Use correct instrument every time

### 3. Exchange Normalization
- NSE_EQ → NSE
- NSE_FNO → NFO
- BSE_EQ → BSE
- BSE_FNO → BFO

## Key Changes

### `backend/services/order_service.py`
```python
def _get_ltp(self, instrument_token, exch_seg, tradingsymbol, require_fresh=False):
    # Normalize exchange
    normalized_exch = normalize_exchange(exch_seg)
    
    # For market orders, skip cache and fetch fresh
    if not require_fresh:
        ltp = smart_stream_manager._last_ltp.get(token_key)
        if ltp:
            return ltp
    
    # ALWAYS fetch fresh from API for market orders
    ltp = smart_api.ltpData(normalized_exch, tradingsymbol, instrument_token)
    
    # Update cache
    smart_stream_manager._last_ltp[token_key] = ltp
    
    return ltp
```

### `backend/routers/tradingview.py`
```python
# Resolve symbol to canonical token
instrument = get_instrument(token=str(symboltoken))
if not instrument:
    instrument = get_instrument(symbol=str(symboltoken))

# Use canonical token
symboltoken = instrument['token']
```

### `backend/core/constants.py`
```python
# Extended exchange map
EXCHANGE_MAP = {
    "NSE": ExchangeTypes.NSE,
    "NFO": ExchangeTypes.NFO,
    "NSE_EQ": ExchangeTypes.NSE,  # NEW
    "NSE_FNO": ExchangeTypes.NFO,  # NEW
    # ... etc
}

def normalize_exchange(exch_seg: str) -> str:
    """Normalize exchange to base format"""
    # NSE_EQ → NSE, NSE_FNO → NFO, etc.
```

## Why This Matters

### Before Fix
```
Webhook: BUY RELIANCE-EQ
System: Checks cache (not found)
System: Checks database (finds price from 2 hours ago: ₹1200)
Order: Placed at ₹1200 (WRONG! Current price is ₹1250)
```

### After Fix
```
Webhook: BUY RELIANCE-EQ
System: Resolves to token 2885
System: Fetches fresh from Angel One API
API: Returns current price ₹1250
Order: Placed at ₹1250 (CORRECT!)
Cache: Updated with ₹1250 for other uses
```

## Testing

```bash
# Test webhook with non-watchlist symbol
curl -X POST http://localhost:5000/tradingview \
  -H "Content-Type: application/json" \
  -d '{
    "api_key": "your_api_key",
    "action": "BUY",
    "symbol": "RELIANCE-EQ",
    "quantity": 1
  }'
```

**Check logs for**:
```
Webhook received with symbol: RELIANCE-EQ
Webhook resolved to instrument: RELIANCE-EQ (token: 2885, exchange: NSE)
Fetching fresh LTP for RELIANCE-EQ (token: 2885, exch: NSE) from Angel One API
LTP for RELIANCE-EQ (token: 2885, exch: NSE) from Angel One API: 1250.00
```

## Impact

✅ Market orders use FRESH prices
✅ No more stale database data
✅ Works with any symbol (not just watchlist)
✅ Exchange format variations handled
✅ Comprehensive logging for debugging
✅ Cache updated for efficiency
✅ Emergency fallback if API fails

## Files Modified

1. `backend/services/order_service.py` - Fresh data requirement
2. `backend/routers/tradingview.py` - Symbol resolution
3. `backend/core/constants.py` - Exchange normalization

## Documentation

- `WEBHOOK_FRESH_LTP_FIX.md` - Fresh data requirement details
- `WEBHOOK_FIXES_COMPLETE.md` - Complete technical documentation
- `WEBHOOK_SAMPLES.md` - Webhook examples
