# Target Monitor Flow - Complete Picture

## Normal Operation Flow

```
┌─────────────────────────────────────────────────────────────┐
│ 1. ORDER PLACED (Webhook or UI)                            │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ 2. ORDER COMPLETED → TRADE CREATED                          │
│    - Trade record saved to DB                               │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ 3. POSITION CREATED/UPDATED                                 │
│    Database saves:                                          │
│    - Position details (symbol, qty, avg_price)              │
│    - Trailing params (AP, SL, BE, TJ)                       │
│    - Trailing state (trailing_high, is_trailing_active)    │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ 4. AUTO-SUBSCRIBE TO TOKEN                                  │
│    - order_updater.py calls subscribe_position_tokens()     │
│    - Smart stream subscribes to token                       │
│    - WebSocket connection to Angel One                      │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ 5. TARGET MONITOR ACTIVE                                    │
│    - Receives LTP updates via WebSocket                     │
│    - Checks position against trailing params                │
│    - Updates trailing_high if price moves up                │
│    - Activates trailing when AP hit                         │
│    - Closes position when SL/Target hit                     │
└─────────────────────────────────────────────────────────────┘
```

## Server Restart Flow

```
┌─────────────────────────────────────────────────────────────┐
│ BEFORE RESTART                                              │
│ - Position in DB with trailing params                       │
│ - trailing_high: ₹1025                                      │
│ - is_trailing_active: 1                                     │
│ - Smart stream subscribed to token                          │
│ - Target monitor active                                     │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ SERVER RESTART                                              │
│ - Server stops                                              │
│ - WebSocket disconnects                                     │
│ - In-memory cache cleared                                   │
│ - Monitoring pauses                                         │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ STARTUP EVENT (@app.on_event("startup"))                    │
│ 1. Smart stream manager initialized                         │
│ 2. WebSocket connects to Angel One                          │
│ 3. subscribe_position_tokens() called                       │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ LOAD POSITIONS FROM DATABASE                                │
│ Query: SELECT * FROM positions WHERE                        │
│   net_quantity != 0 AND                                     │
│   (activation_point IS NOT NULL OR                          │
│    stop_loss_points IS NOT NULL)                            │
│                                                             │
│ Result: Position found with:                                │
│ - trailing_high: ₹1025                                      │
│ - is_trailing_active: 1                                     │
│ - All other params preserved                                │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ SUBSCRIBE TO TOKENS                                         │
│ - Extract tokens from positions                             │
│ - Subscribe via WebSocket                                   │
│ - Create system client "_system_positions_"                 │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ TARGET MONITOR RESUMED                                      │
│ - Receives LTP updates                                      │
│ - Continues from saved state                                │
│ - trailing_high preserved                                   │
│ - is_trailing_active preserved                              │
│ - Monitoring continues seamlessly                           │
└─────────────────────────────────────────────────────────────┘
```

## Code Flow

### 1. Order Placement
```python
# backend/services/order_service.py
async def place_order(order_create, is_webhook=False):
    # Create order
    order = self._create_order_record(...)
    
    if order.status == OrderStatus.completed:
        # Create trade and update positions
        self._create_trade_and_update_positions(order)
```

### 2. Position Update
```python
# backend/services/order_updater.py
def update_positions_on_trade(db, trade):
    # Update or create position
    position.activation_point = trade.activation_point
    position.stop_loss_points = trade.stop_loss_points
    position.break_even_points = trade.break_even_points
    position.trailing_jump = trade.trailing_jump
    
    db.commit()
    
    # Auto-subscribe to token
    asyncio.run_coroutine_threadsafe(
        smart_stream_manager.subscribe_position_tokens(),
        loop
    )
```

### 3. Startup Subscription
```python
# backend/main.py
@app.on_event("startup")
async def _boot_stream():
    # ... startup code ...
    
    # Subscribe to position tokens on startup
    await smart_stream_manager.subscribe_position_tokens()
```

### 4. Load Positions
```python
# backend/services/smart_stream.py
async def subscribe_position_tokens(self):
    # Query positions with trailing params
    positions = db.query(Position).filter(
        Position.net_quantity != 0,
        ((Position.activation_point != None) | 
         (Position.stop_loss_points != None))
    ).all()
    
    # Subscribe to tokens
    for pos in positions:
        # Subscribe to pos.instrument_token
```

### 5. Monitor LTP Updates
```python
# backend/services/smart_stream.py
def _on_data(self, ws, message):
    # Parse LTP update
    price = data.get('ltp')
    
    # Trigger target monitoring
    asyncio.run_coroutine_threadsafe(
        check_target_on_ltp_update(token_key, price),
        loop
    )
```

### 6. Check Targets
```python
# backend/services/target_monitor.py
async def check_target_on_ltp_update(token_key, ltp):
    # Get positions for this token
    positions = _get_active_positions_for_token(db, token_key)
    
    for pos in positions:
        # Check stop loss
        # Check activation point
        # Update trailing
        # Close position if needed
```

## Key Takeaways

✅ **Positions persist in database** - All data saved
✅ **Trailing state persists** - trailing_high, is_trailing_active
✅ **Auto-resume on startup** - subscribe_position_tokens() called
✅ **No data loss** - Everything restored from DB
✅ **Seamless continuation** - Monitoring resumes automatically

⚠️ **Only risk**: Price movement during restart window (usually <10 seconds)
