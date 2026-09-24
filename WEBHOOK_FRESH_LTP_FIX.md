# Webhook Fresh LTP Fix - Critical Update

## Critical Issue Found
The database fallback for LTP was returning STALE prices. For market orders, we need FRESH data only.

## Problem
When webhooks triggered market orders, the system would:
1. Check cache (watchlist symbols only)
2. **Fall back to database (STALE DATA - WRONG!)**
3. Fall back to Angel One API

This meant non-watchlist symbols could get old prices from the database.

## Solution: Fresh Data Requirement

### Updated `_get_ltp()` Method
Added `require_fresh` parameter:
- **Market orders**: `require_fresh=True` - Skip cache, fetch fresh from API
- **Limit orders**: `require_fresh=False` - Can use cache (price not critical)

### New Logic Flow

**For Market Orders (require_fresh=True)**:
1. Skip cache and database entirely
2. Fetch fresh from Angel One API
3. Update cache with fresh data
4. If API fails, use cache as emergency fallback
5. Return fresh price or None

**For Limit Orders (require_fresh=False)**:
1. Check cache first
2. If not in cache, fetch from API
3. Update cache
4. Return price

### Code Changes

```python
def _get_ltp(self, instrument_token, exch_seg, tradingsymbol, require_fresh=False):
    if not require_fresh:
        # Check cache for limit orders
        ltp = smart_stream_manager._last_ltp.get(token_key)
        if ltp:
            return ltp
    
    # Fetch fresh from Angel One API
    ltp = smart_api.ltpData(...)
    
    # Update cache
    smart_stream_manager._last_ltp[token_key] = ltp
    
    return ltp
```

## Why No Database Fallback?

**Database stores stale data**:
- Could be seconds, minutes, or hours old
- Market orders need current prices
- Using stale prices = wrong execution prices

**Solution**:
- Always fetch fresh from Angel One API for market orders
- Only use cache if API fails (emergency)
- Database removed from LTP lookup entirely

## Benefits

1. **Accurate Pricing**: Market orders always use current prices
2. **No Stale Data**: Database fallback removed
3. **Smart Caching**: Limit orders can use cache
4. **Fresh Updates**: API data updates cache for other uses
5. **Emergency Fallback**: Cache used only if API fails

## Files Modified

- `backend/services/order_service.py`:
  - Added `require_fresh` parameter to `_get_ltp()`
  - Removed database fallback
  - Market orders use `require_fresh=True`
  - Limit orders use `require_fresh=False`
