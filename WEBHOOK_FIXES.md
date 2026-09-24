# Webhook Fixes - Symbol Fallback & Trailing Parameters

## Issues Fixed

### 1. Symbol Fallback Not Working
**Problem**: When symbol was not provided in webhook, getting error "Instrument with token/symbol None not found" instead of using a saved preference.

**Root Cause**: The order form doesn't save the selected symbol to preferences - it's stored in the watchlist context. The previous implementation was looking for non-existent preference keys.

**Solution**: Changed the fallback logic to:
1. First check if symbol is provided in webhook payload
2. If not, query the user's last order from the database
3. Use the instrument token from that last order
4. If no orders exist, return a clear error message

**Code Changes**: `backend/routers/tradingview.py`
- Removed preference-based symbol lookup
- Added database query for last order
- Improved error message to guide users

### 2. Trailing Parameters Not Applied to Webhook Orders
**Problem**: Trailing stop-loss parameters (AP, SL, BE, TJ) from order form were not being applied to positions created via webhook orders.

**Root Cause**: The webhook router was not extracting trailing parameters from user preferences and passing them to the OrderCreate schema.

**Solution**: 
1. Extract trailing parameters from user preferences (keys: `orderForm_activationPoint`, `orderForm_stopLossPrice`, `orderForm_breakEvenPrice`, `orderForm_trailingJump`)
2. Parse them as floats with proper error handling
3. Pass them to OrderCreate schema
4. OrderService already had support for these fields and passes them to position creation

**Code Changes**: `backend/routers/tradingview.py`
- Added extraction of 4 trailing parameters from preferences
- Added try-except blocks for safe float parsing
- Added logging to track trailing params
- Passed all 4 parameters to OrderCreate constructor

### 3. NoneType Comparison Error in Target Monitor
**Problem**: Getting errors like "Error processing position 7: '>' not supported between instances of 'float' and 'NoneType'"

**Root Cause**: The `_check_stop_loss` and `_check_activation_point` functions were not checking if the trailing parameters were None before performing comparisons.

**Solution**: Added None checks at the start of both functions to return early if required parameters are missing.

**Code Changes**: `backend/services/target_monitor.py`
- Added None check in `_check_stop_loss` function
- Added None check in `_check_activation_point` function

## Testing

### Test 1: Webhook Without Symbol (After Manual Order)
```powershell
# First place a manual order through UI to establish last order
# Then test webhook without symbol
Invoke-RestMethod -Uri "http://localhost:5000/webhook/tradingview" -Method POST -ContentType "application/json" -Body '{"api_key": "your_api_key", "action": "BUY"}'
```

**Expected**: Order should be placed using the symbol from your last order.

### Test 2: Webhook With Symbol
```powershell
Invoke-RestMethod -Uri "http://localhost:5000/webhook/tradingview" -Method POST -ContentType "application/json" -Body '{"api_key": "your_api_key", "action": "BUY", "symbol": "64856"}'
```

**Expected**: Order should be placed with the specified symbol.

### Test 3: Verify Trailing Parameters Applied
1. Set trailing parameters in order form UI (AP=5, SL=6, BE=4, TJ=2)
2. Place webhook order
3. Check position in UI - should show the trailing parameters
4. Check backend logs - should see: "Webhook trailing params from preferences: AP=5.0, SL=6.0, BE=4.0, TJ=2.0"

## Files Modified

1. `backend/routers/tradingview.py`
   - Changed symbol fallback logic to use last order
   - Added trailing parameters extraction from preferences
   - Added trailing parameters to OrderCreate

2. `backend/services/target_monitor.py`
   - Added None checks in `_check_stop_loss`
   - Added None check in `_check_activation_point`

3. `WEBHOOK_SAMPLES.md`
   - Added documentation for symbol fallback behavior
   - Added documentation for trailing parameters
   - Updated setup steps

## Behavior Summary

### Symbol Resolution Priority
1. Symbol provided in webhook payload (highest priority)
2. Symbol from user's last order
3. Error if no orders exist (clear message to user)

### Trailing Parameters
- Always loaded from order form preferences
- Applied to every position created via webhook
- Same behavior as manual orders through UI
- All 4 parameters (AP, SL, BE, TJ) supported

## Notes

- Users must place at least one manual order before using webhook without symbol
- Trailing parameters are optional - webhook works without them
- All trailing values are in POINTS from entry price
- Error handling ensures webhook doesn't fail if trailing params are invalid
