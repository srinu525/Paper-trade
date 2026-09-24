# Trailing Stop-Loss Feature

## Overview
Advanced trailing stop-loss system with 4 configurable parameters (all in POINTS) for automated position management.

## Fields (All in Points from Entry)

### 1. AP (Activation Point)
- **Type**: Price points from entry
- **Purpose**: Triggers trailing logic when LTP reaches this level
- **Example**: If entry = 100 and AP = 5, activation happens at 105 (long) or 95 (short)

### 2. SL (Stop Loss)
- **Type**: Points from entry
- **Purpose**: Hard stop loss - closes position immediately when hit
- **Calculation**:
  - **Long**: SL price = entry - SL points (e.g., entry=100, SL=5 → closes at 95)
  - **Short**: SL price = entry + SL points (e.g., entry=100, SL=5 → closes at 105)

### 3. BE (Break Even)
- **Type**: Points from entry
- **Purpose**: Price level to move SL to when AP is reached (if TJ is null)
- **Calculation**:
  - **Long**: BE price = entry + BE points (e.g., entry=100, BE=5 → SL moves to 105)
  - **Short**: BE price = entry - BE points (e.g., entry=100, BE=5 → SL moves to 95)
- **Note**: When SL is moved to BE, the system internally converts it to the correct SL points value

### 4. TJ (Trailing Jump)
- **Type**: Price points
- **Purpose**: Distance to trail stop loss by
- **Values**:
  - `null` or empty: Move SL to BE when AP is hit (one-time)
  - `0`: Close position immediately when AP is hit
  - `> 0`: Trail SL by this many points from highest/lowest price

## Logic Flow

### 1. Stop Loss Hit
```
IF LTP hits SL → Close position immediately
```

### 2. Activation Point with TJ = null
```
IF LTP hits AP AND TJ is null/empty
  → Move SL to BE (one-time action)
  → Mark trailing as active
```

### 3. Activation Point with TJ > 0
```
IF LTP hits AP AND TJ > 0
  → Activate trailing
  → Track highest price (long) or lowest price (short)
  → Update SL = High/Low - TJ points
  → Continue trailing as price moves favorably
```

### 4. Activation Point with TJ = 0
```
IF LTP hits AP AND TJ = 0
  → Close position immediately at AP
```

## Examples

### Example 1: Simple Break-Even
```
Entry: 100
AP: 5
SL: 5
BE: 0
TJ: null

Flow:
- Position opens at 100
- If LTP drops to 95 (100-5) → Close (SL hit)
- If LTP rises to 105 (100+5) → Move SL to 100 (BE=0 means entry price)
- Now risk-free, SL at entry
```

### Example 2: Trailing Stop
```
Entry: 100
AP: 5
SL: 5
BE: 0
TJ: 2

Flow:
- Position opens at 100
- If LTP drops to 95 (100-5) → Close (SL hit)
- If LTP rises to 105 (100+5) → Activate trailing
- LTP goes to 110 → SL moves to 108 (110 - 2)
- LTP goes to 115 → SL moves to 113 (115 - 2)
- If LTP drops to 113 → Close (trailing SL hit)
```

### Example 3: Close at Target
```
Entry: 100
AP: 10
SL: 5
BE: null
TJ: 0

Flow:
- Position opens at 100
- If LTP drops to 95 (100-5) → Close (SL hit)
- If LTP rises to 110 (100+10) → Close immediately (AP hit with TJ=0)
```

### Example 4: Short Position with Trailing
```
Entry: 100 (short)
AP: 5
SL: 5
BE: 0
TJ: 2

Flow:
- Short position opens at 100
- If LTP rises to 105 (100+5) → Close (SL hit for short)
- If LTP drops to 95 (100-5) → Activate trailing
- LTP goes to 90 → SL moves to 92 (90 + 2)
- LTP goes to 85 → SL moves to 87 (85 + 2)
- If LTP rises to 87 → Close (trailing SL hit)
```

## Frontend Usage

### Order Form
1. Place order as usual
2. Scroll down to "Trailing Stop-Loss (Optional)" section
3. Fill in desired fields:
   - **AP**: Points from entry to activate
   - **SL**: Absolute stop loss price
   - **BE**: Break even price
   - **TJ**: Trailing points (or 0, or leave empty)
4. Values are saved to preferences and automatically applied when:
   - Creating a new position
   - Placing a BUY order that increases an existing long position
   - Placing a SELL order that increases an existing short position
5. Values are NOT updated when closing or reducing positions

### Positions Table
- New columns: AP, SL, BE, TJ, Trail
- Click any field to edit inline
- Changes persist immediately
- "Trail" column shows ✓ when trailing is active
- Values are loaded automatically from order form when position is opened/increased

## Backend Implementation

### Database
- New columns in `positions` table:
  - `activation_point` (FLOAT)
  - `stop_loss_price` (FLOAT)
  - `break_even_price` (FLOAT)
  - `trailing_jump` (FLOAT)
  - `trailing_high` (FLOAT) - internal tracking
  - `is_trailing_active` (INTEGER) - 0 or 1

### Monitoring
- `target_monitor.py` checks every LTP update
- Evaluates all 4 logic conditions
- Creates market orders to close positions
- Updates trailing SL automatically
- Broadcasts portfolio updates via WebSocket

### API Endpoints
- `PUT /positions/trailing` - Update trailing parameters
- Accepts: `position_id`, `activation_point`, `stop_loss_price`, `break_even_price`, `trailing_jump`

## Migration
Run the migration script to add new columns:
```bash
python backend/scripts/add_trailing_columns.py
```

## Notes
- Works for all product types (INTRADAY, DELIVERY, CARRYFORWARD)
- All fields are optional
- Can be set/modified at any time
- Trailing logic runs in real-time on LTP updates
- Old `target` and `stop_loss` fields kept for backward compatibility
