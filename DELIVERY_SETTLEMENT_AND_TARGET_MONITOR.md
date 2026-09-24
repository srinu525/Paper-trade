# Delivery Settlement and Target Monitor Behavior

## The Problem

When you place a delivery/carryforward order:
1. Position is created with trailing parameters (AP, SL, BE, TJ)
2. Target monitor starts monitoring
3. Next day at 3:30 PM, position moves to holdings
4. **Holdings table does NOT have trailing parameters**
5. **Target monitor STOPS working** ❌

## Current Behavior

### Position Table (Has Trailing Parameters)
```sql
CREATE TABLE positions (
    id INTEGER PRIMARY KEY,
    user_id INTEGER,
    instrument_token VARCHAR(50),
    symbol VARCHAR(100),
    net_quantity INTEGER,
    avg_price FLOAT,
    activation_point FLOAT,      -- ✅ Has trailing params
    stop_loss_points FLOAT,       -- ✅
    break_even_points FLOAT,      -- ✅
    trailing_jump FLOAT,          -- ✅
    trailing_high FLOAT,          -- ✅
    is_trailing_active INTEGER,   -- ✅
    ...
)
```

### Holding Table (NO Trailing Parameters)
```sql
CREATE TABLE holdings (
    id INTEGER PRIMARY KEY,
    user_id INTEGER,
    instrument_token VARCHAR(50),
    symbol VARCHAR(100),
    quantity INTEGER,
    avg_price FLOAT,
    invested FLOAT,
    current_value FLOAT,
    realized_pnl FLOAT,
    -- ❌ NO activation_point
    -- ❌ NO stop_loss_points
    -- ❌ NO break_even_points
    -- ❌ NO trailing_jump
    -- ❌ NO trailing_high
    -- ❌ NO is_trailing_active
    ...
)
```

## Settlement Process

### Daily Schedule
```
3:15 PM - Square off intraday positions (INTRADAY product type)
3:30 PM - Settle delivery positions (DELIVERY/CARRYFORWARD/CNC)
```

### What Happens at Settlement
```python
def settle_delivery_positions():
    # 1. Find all delivery positions
    delivery_positions = [p for p in positions 
                         if is_delivery_product(p.product_type) 
                         and p.net_quantity != 0]
    
    # 2. For each position:
    for position in delivery_positions:
        # Create or update holding
        holding = Holding(
            user_id=position.user_id,
            instrument_token=position.instrument_token,
            symbol=position.symbol,
            quantity=abs(position.net_quantity),
            avg_price=position.avg_price,
            # ❌ Trailing parameters NOT copied
        )
        
        # 3. Delete the position
        db.delete(position)
```

## Target Monitor Query

```python
# Target monitor only checks POSITIONS table
positions = db.query(Position).filter(
    Position.net_quantity != 0,
    ((Position.activation_point != None) | 
     (Position.stop_loss_points != None))
).all()

# ❌ Does NOT check holdings table
# ❌ After settlement, position is deleted
# ❌ Target monitoring STOPS
```

## Timeline Example

### Day 1 (Order Placed)
```
10:00 AM - Place delivery BUY order for RELIANCE
           Entry: ₹1000, AP: 20, SL: 10, BE: 15, TJ: 5
           
10:01 AM - Position created in positions table
           Target monitor starts monitoring ✅
           
2:00 PM  - Price reaches ₹1025
           AP hit, trailing activated ✅
           trailing_high: ₹1025
           is_trailing_active: 1
           
3:30 PM  - Market closes
           Position still in positions table
           Target monitor still active ✅
```

### Day 2 (Settlement Day)
```
9:15 AM  - Market opens
           Position still in positions table
           Target monitor still active ✅
           
3:30 PM  - Settlement job runs
           Position moved to holdings table
           Trailing parameters LOST ❌
           Position deleted from positions table
           Target monitor STOPS ❌
```

### Day 3 and Beyond
```
9:15 AM  - Market opens
           Holding exists, but NO trailing parameters
           Target monitor NOT monitoring ❌
           
           If price drops to SL level:
           - Nothing happens ❌
           - Position NOT closed ❌
           - You must manually monitor and sell ❌
```


## The Solution

You have TWO options:

### Option 1: Add Trailing Parameters to Holdings (Recommended)

Modify the holdings table to include trailing parameters, then update target monitor to check both positions AND holdings.

**Pros**:
- Target monitoring continues after settlement
- Trailing state preserved
- Automatic stop-loss/target for holdings

**Cons**:
- Requires database migration
- More complex code

### Option 2: Keep Positions for Delivery Orders

Don't settle delivery positions to holdings. Keep them in positions table permanently.

**Pros**:
- No code changes needed
- Target monitoring continues automatically
- Simpler architecture

**Cons**:
- Holdings table becomes unused for delivery
- Positions table grows larger
- May confuse users (positions vs holdings)

## Recommended Solution: Option 1

### Step 1: Add Trailing Columns to Holdings

```sql
ALTER TABLE holdings ADD COLUMN activation_point FLOAT;
ALTER TABLE holdings ADD COLUMN stop_loss_points FLOAT;
ALTER TABLE holdings ADD COLUMN break_even_points FLOAT;
ALTER TABLE holdings ADD COLUMN trailing_jump FLOAT;
ALTER TABLE holdings ADD COLUMN trailing_high FLOAT;
ALTER TABLE holdings ADD COLUMN is_trailing_active INTEGER DEFAULT 0;
```

### Step 2: Update Settlement to Copy Trailing Parameters

```python
def settle_delivery_positions():
    for position in delivery_positions:
        holding = Holding(
            # ... existing fields ...
            # NEW: Copy trailing parameters
            activation_point=position.activation_point,
            stop_loss_points=position.stop_loss_points,
            break_even_points=position.break_even_points,
            trailing_jump=position.trailing_jump,
            trailing_high=position.trailing_high,
            is_trailing_active=position.is_trailing_active,
        )
```

### Step 3: Update Target Monitor to Check Holdings

```python
async def check_target_on_ltp_update(token_key: TokenKey, ltp: float):
    # Check POSITIONS
    positions = db.query(Position).filter(
        Position.instrument_token == token_key.token,
        Position.net_quantity != 0,
        ((Position.activation_point != None) | 
         (Position.stop_loss_points != None))
    ).all()
    
    # NEW: Also check HOLDINGS
    holdings = db.query(Holding).filter(
        Holding.instrument_token == token_key.token,
        Holding.quantity > 0,
        ((Holding.activation_point != None) | 
         (Holding.stop_loss_points != None))
    ).all()
    
    # Process both positions and holdings
    for pos in positions:
        await _process_position_update(db, pos, ltp, token_key)
    
    for holding in holdings:
        await _process_holding_update(db, holding, ltp, token_key)
```

### Step 4: Update Subscribe Position Tokens

```python
async def subscribe_position_tokens(self):
    # Get positions with trailing params
    positions = db.query(Position).filter(
        Position.net_quantity != 0,
        ((Position.activation_point != None) | 
         (Position.stop_loss_points != None))
    ).all()
    
    # NEW: Also get holdings with trailing params
    holdings = db.query(Holding).filter(
        Holding.quantity > 0,
        ((Holding.activation_point != None) | 
         (Holding.stop_loss_points != None))
    ).all()
    
    # Subscribe to tokens from both
    for pos in positions:
        tokens_to_subscribe[exch_type].add(pos.instrument_token)
    
    for holding in holdings:
        tokens_to_subscribe[exch_type].add(holding.instrument_token)
```

## Implementation Steps

1. **Backup database** (CRITICAL!)
2. **Add columns to holdings table**
3. **Update Holding model** in `backend/models.py`
4. **Update settlement script** in `backend/scripts/settle_positions.py`
5. **Update target monitor** in `backend/services/target_monitor.py`
6. **Update subscribe_position_tokens** in `backend/services/smart_stream.py`
7. **Test thoroughly** with delivery orders
8. **Monitor logs** for any issues


## Current Workaround (Until Fixed)

### For Delivery Orders with Trailing
If you want target monitoring for delivery orders:

1. **Use INTRADAY product type** instead of DELIVERY
   - Intraday positions are NOT settled to holdings
   - They stay in positions table
   - Target monitor continues working
   - BUT: Positions are squared off at 3:15 PM daily

2. **Manually monitor delivery holdings**
   - After settlement, check holdings manually
   - Place manual sell orders when targets hit
   - No automatic monitoring

3. **Don't use trailing for delivery orders**
   - Only use trailing for intraday orders
   - Delivery orders without trailing parameters

## Summary

### Current Behavior
- ✅ Target monitor works for POSITIONS
- ❌ Target monitor does NOT work for HOLDINGS
- ❌ Delivery positions lose trailing parameters after settlement
- ❌ No automatic monitoring after Day 2

### After Fix (Option 1)
- ✅ Target monitor works for POSITIONS
- ✅ Target monitor works for HOLDINGS
- ✅ Delivery positions keep trailing parameters after settlement
- ✅ Automatic monitoring continues indefinitely

### Product Type Behavior

| Product Type | Settlement | Target Monitor | Duration |
|--------------|------------|----------------|----------|
| INTRADAY | Squared off at 3:15 PM | ✅ Works | Until 3:15 PM same day |
| DELIVERY | Moved to holdings at 3:30 PM | ❌ Stops after settlement | Only Day 1 |
| CARRYFORWARD | Moved to holdings at 3:30 PM | ❌ Stops after settlement | Only Day 1 |
| CNC | Moved to holdings at 3:30 PM | ❌ Stops after settlement | Only Day 1 |

### After Fix

| Product Type | Settlement | Target Monitor | Duration |
|--------------|------------|----------------|----------|
| INTRADAY | Squared off at 3:15 PM | ✅ Works | Until 3:15 PM same day |
| DELIVERY | Moved to holdings at 3:30 PM | ✅ Works | Indefinitely |
| CARRYFORWARD | Moved to holdings at 3:30 PM | ✅ Works | Indefinitely |
| CNC | Moved to holdings at 3:30 PM | ✅ Works | Indefinitely |

## Recommendation

**Implement Option 1** to enable target monitoring for delivery holdings. This is the most user-friendly solution and provides consistent behavior across all product types.

Until then, use INTRADAY product type if you need target monitoring, or manually monitor delivery holdings.
