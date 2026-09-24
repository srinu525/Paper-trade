# Target Monitor Issues Analysis

## Date: March 6, 2026

## Issues Identified

### 1. Sell Orders Placed at 144.7 but TradingView Shows Different Prices

**Problem**: All sell signals were placed at 144.7 price, but the TradingView chart shows different prices at those timestamps.

**Root Cause**: 
- The webhook is using **saved order form preferences** for the price, not the current market price
- In `tradingview.py` line 95-97:
  ```python
  # Price and order type
  price = prefs.get('orderForm_price')
  order_type_pref = prefs.get('orderForm_orderType')
  order_type = order_type_pref or ("MARKET" if not price else "LIMIT")
  ```
- If the user has saved a price of 144.7 in their order form preferences, ALL webhook orders will use that price
- The webhook should be using MARKET orders to get the current LTP, not LIMIT orders with a fixed price

**Evidence**:
- All 8 sell orders executed at exactly 144.7
- This is not realistic for market conditions - prices fluctuate
- The timestamps span from 10:04 AM to 11:26 AM, but all have identical prices

### 2. Position Not Closed When AP=5, SL=3, TJ=3

**Problem**: Position should have closed when activation point was reached, but it didn't.

**Root Cause Analysis**:

The target monitor logic in `target_monitor.py` has the following flow:

1. **Check Activation Point** (line 138-145):
   - For LONG: AP price = avg_price + 5 points
   - If LTP >= AP price, activation is triggered
   
2. **When AP is reached with TJ=3** (line 218-232):
   - Sets `is_trailing_active = 1`
   - Sets `trailing_high = ltp`
   - Calculates new SL: `new_sl_price = ltp - trailing_jump` (ltp - 3)
   - Converts to points: `new_sl_points = avg_price - new_sl_price`

3. **The issue**: The target monitor is **event-driven** and depends on LTP updates from SmartStream

**Critical Finding**: The target monitor is triggered by LTP updates from `smart_stream.py` (line 247-251):
```python
# Trigger target monitoring
from services.target_monitor import check_target_on_ltp_update
asyncio.run_coroutine_threadsafe(
    check_target_on_ltp_update(tk, price), loop
)
```

### 3. Target Monitor Not Working When Frontend is Closed

**CRITICAL ISSUE CONFIRMED**: 

**Root Cause**: The target monitor depends on LTP updates from SmartStream, which are triggered by WebSocket subscriptions. These subscriptions are managed by **client connections**.

**Evidence from `smart_stream.py`**:

1. **Client Registration** (line 396-401):
   ```python
   async def register_client(self, websocket, user_id: Optional[int] = None) -> str:
   ```
   - Clients register when they connect via WebSocket

2. **Token Subscription** (line 415-477):
   ```python
   async def set_client_tokens(self, client_id: str, items: List[dict]):
   ```
   - Tokens are subscribed based on what clients are watching
   - If no clients are connected, no tokens are subscribed
   - If no tokens are subscribed, no LTP updates are received
   - If no LTP updates are received, target monitor is never triggered

3. **The Problem**:
   - When frontend is closed → WebSocket disconnects
   - When WebSocket disconnects → Client is unregistered
   - When client is unregistered → Token subscriptions are removed
   - When token subscriptions are removed → No LTP updates
   - When no LTP updates → Target monitor never runs
   - **Result**: Positions are not monitored and targets/stop-losses are not executed

## Solutions Required

### Solution 1: Fix Webhook Order Pricing

**Change**: Make webhook orders use MARKET orders by default, not LIMIT orders with saved prices.

**Implementation**:
```python
# In tradingview.py, around line 95-97
# Remove price from preferences for webhook orders
# Always use MARKET orders for webhooks unless explicitly specified
order_type = "MARKET"  # Force market orders for webhooks
price = None  # Will be set to LTP in order service
```

### Solution 2: Ensure Target Monitor Works Without Frontend

**Critical Change**: Implement persistent token subscriptions for positions with active trailing parameters.

**Implementation Strategy**:
1. On startup, query all positions with trailing parameters
2. Subscribe to their tokens regardless of client connections
3. Keep these subscriptions active as long as positions exist
4. Add a background task to periodically check for new positions with trailing params

**Code Changes Needed**:
- Add `subscribe_position_tokens()` function in `smart_stream.py`
- Call it on startup in `main.py`
- Add periodic check (every 30 seconds) to update subscriptions

### Solution 3: Add Logging for Target Monitor

**Change**: Add detailed logging to understand when and why target monitor is (or isn't) triggered.

**Implementation**:
- Log every LTP update that triggers target monitor
- Log when positions are checked
- Log when activation points are reached
- Log when stop losses are hit
- Log when positions are closed

## Verification Steps

1. Check if user has saved price in order form preferences
2. Verify webhook orders are using MARKET type
3. Test target monitor with frontend closed
4. Check SmartStream subscriptions when no clients connected
5. Verify LTP updates are being received for positions with trailing params

## Next Steps

1. Fix webhook to use MARKET orders
2. Implement persistent token subscriptions for positions
3. Add comprehensive logging
4. Test with frontend closed
5. Verify all trailing stop-loss scenarios work correctly
