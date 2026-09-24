# Event-Driven Target Monitoring

## Overview
The target monitoring system now checks positions **on every LTP change** instead of polling every second. This provides instant response when targets are reached.

## How It Works

### Event Flow
1. **LTP Update Received** → SmartWebSocketV2 receives price update from broker
2. **Broadcast to Clients** → Price sent to frontend via WebSocket
3. **Order Processing** → Pending orders checked if they can be executed
4. **Target Monitoring** → Positions checked if target is reached ✨ NEW
5. **Auto-Close** → Market order created if target reached

### Performance Benefits
- ⚡ **Instant Response**: Checks happen immediately on price change (not every 1 second)
- 🎯 **Precise Execution**: No delay between target reached and order creation
- 💪 **Efficient**: Only checks when prices actually change
- 🔄 **Real-time**: Same speed as order execution system

## Technical Implementation

### Files Modified

**1. services/smart_stream.py**
- Added target monitoring to LTP update callback
- Calls `check_target_on_ltp_update()` on every price update

**2. services/target_monitor.py**
- Changed from polling loop to event-driven function
- `check_target_on_ltp_update(token_key, ltp)` called on each LTP update
- Only checks positions for the specific token that updated

**3. main.py**
- Removed polling task (no longer needed)
- Target monitoring now automatic via smart_stream

## Example Timeline

```
Time    Event                           Action
------  ------------------------------  ----------------------------------
10:00   Position opened: Entry=100      Target=3 set automatically
10:01   LTP=101                         No action (target not reached)
10:02   LTP=102.5                       No action (target not reached)
10:03   LTP=103.1                       ✅ Target reached! Create SELL order
10:03   Order executed at 103.1         Position closed, P&L realized
```

## Advantages Over Polling

| Aspect | Polling (Old) | Event-Driven (New) |
|--------|---------------|-------------------|
| Check Frequency | Every 1 second | Every LTP change |
| Response Time | Up to 1 second delay | Instant |
| CPU Usage | Constant | Only when prices change |
| Accuracy | May miss fast moves | Catches every tick |
| Database Load | Queries all positions every second | Only queries on price change |

## Testing

To verify it's working:
1. Create a position (BUY or SELL)
2. Set a small target (e.g., 0.5 points)
3. Watch the backend console logs
4. When price reaches target, you'll see:
   ```
   Target reached for RELIANCE: Entry=2500.00, Target=0.50, LTP=2500.51, Created SELL order
   ```
5. Position will automatically close

## Notes
- Works for both long and short positions
- Uses MARKET orders for immediate execution
- Logs every target hit to console
- No configuration needed - works automatically
