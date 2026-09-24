# Target Monitor Restart Behavior

## Question
If I place an order and target monitor is started, then the server restarts - will target monitor continue the process?

## Answer: YES ✅

The target monitor WILL continue monitoring your positions after a server restart.

## How It Works

### 1. Positions Are Persisted in Database
When you place an order and it creates a position, all the data is stored in the database:
- Position details (symbol, quantity, avg_price, etc.)
- Trailing parameters (activation_point, stop_loss_points, break_even_points, trailing_jump)
- Trailing state (trailing_high, is_trailing_active)

**Database Table**: `positions`

### 2. Startup Subscription
When the server starts, it automatically:
1. Queries the database for all positions with trailing parameters
2. Subscribes to LTP updates for those tokens
3. Resumes monitoring

**Code**: `backend/main.py` - `@app.on_event("startup")`
```python
@app.on_event("startup")
async def _boot_stream():
    # ... other startup code ...
    
    # Subscribe to position tokens on startup (handles existing positions)
    from services.smart_stream import manager as smart_stream_manager
    await smart_stream_manager.subscribe_position_tokens()
```

### 3. Automatic Monitoring
Once subscribed, the target monitor:
- Receives LTP updates from Angel One via WebSocket
- Checks each position against its trailing parameters
- Executes stop-loss or target exits automatically
- Updates trailing_high and is_trailing_active as needed

**Code**: `backend/services/smart_stream.py`
```python
async def subscribe_position_tokens(self):
    """Subscribe to tokens for all positions with trailing parameters."""
    positions = db.query(Position).filter(
        Position.net_quantity != 0,
        ((Position.activation_point != None) | (Position.stop_loss_points != None))
    ).all()
    
    # Subscribe to these tokens
    # Target monitoring resumes automatically
```

## What Happens on Restart

### Before Restart
```
1. Order placed → Position created in DB
2. Trailing parameters saved (AP, SL, BE, TJ)
3. Smart stream subscribes to token
4. Target monitor active, receiving LTP updates
5. Trailing state tracked (trailing_high, is_trailing_active)
```

### During Restart
```
Server stops
WebSocket disconnects
Monitoring pauses
```

### After Restart
```
1. Server starts
2. Smart stream connects to Angel One
3. subscribe_position_tokens() called
4. Queries DB for positions with trailing params
5. Subscribes to all position tokens
6. Target monitor resumes automatically
7. Trailing state restored from DB
8. Monitoring continues from where it left off
```

## Example Scenario

### Initial State
```
Position: RELIANCE-EQ
Entry: ₹1000
AP: 20 points (₹1020)
SL: 10 points (₹990)
BE: 15 points (₹1015)
TJ: 5 points
Status: Monitoring, not trailing yet
```

### Price Moves to ₹1025
```
AP hit → Trailing activated
trailing_high: ₹1025
is_trailing_active: 1
Trailing SL: ₹1020 (1025 - 5)
Status: Saved to DB
```

### Server Restarts
```
Server stops
WebSocket disconnects
```

### Server Starts Again
```
1. subscribe_position_tokens() loads position from DB
2. Reads: trailing_high=₹1025, is_trailing_active=1
3. Subscribes to RELIANCE-EQ token
4. Receives current LTP: ₹1030
5. Updates trailing_high to ₹1030
6. New trailing SL: ₹1025 (1030 - 5)
7. Monitoring continues seamlessly
```

### If Price Drops to ₹1024
```
Hits trailing SL of ₹1025
Position closed automatically
Exit logged in trades table
```

## Key Points

✅ **Positions persist** - Stored in database
✅ **Trailing state persists** - trailing_high, is_trailing_active saved
✅ **Auto-resume on startup** - subscribe_position_tokens() called automatically
✅ **No manual intervention** - Everything happens automatically
✅ **State preserved** - Trailing continues from where it left off

## What Gets Preserved

| Field | Persisted | Description |
|-------|-----------|-------------|
| Position details | ✅ Yes | Symbol, quantity, avg_price, etc. |
| activation_point | ✅ Yes | AP in points |
| stop_loss_points | ✅ Yes | SL in points |
| break_even_points | ✅ Yes | BE in points |
| trailing_jump | ✅ Yes | TJ in points |
| trailing_high | ✅ Yes | Highest price reached |
| is_trailing_active | ✅ Yes | Whether trailing is active |

## What Doesn't Persist

❌ **In-memory cache** - Cleared on restart (but rebuilt from DB)
❌ **WebSocket connection** - Reconnects automatically
❌ **LTP cache** - Cleared (but fresh LTP fetched on reconnect)

## Edge Cases

### What if price moved significantly during restart?

**Scenario**: Position at ₹1025, server restarts, price drops to ₹1010 during downtime

**Result**: 
- Server starts, subscribes to token
- Receives current LTP: ₹1010
- Checks against trailing SL
- If SL hit, closes position immediately
- You might miss the exact SL price, but position will close

### What if position was closed manually during downtime?

**Result**:
- Position net_quantity = 0 in DB
- subscribe_position_tokens() filters out (net_quantity != 0)
- No subscription, no monitoring
- Works correctly

## Monitoring

Check logs to verify restart behavior:
```
[SmartStream] Subscribed to X position tokens on exchange Y
[TargetMonitor] Checking position {id} ({symbol}): Entry={price}, LTP={ltp}, ...
```

## Conclusion

**YES**, the target monitor will continue monitoring your positions after a server restart. All position data and trailing state is persisted in the database, and the system automatically resumes monitoring on startup.

The only potential issue is if the price moves significantly during the restart window (usually a few seconds), you might not get the exact SL price, but the position will still be closed when the system detects the SL was hit.
