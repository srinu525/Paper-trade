# Target-Based Auto Exit Feature

## Overview
The positions table now includes a **Target** column that automatically closes positions when the target price is reached.

## How It Works

### Default Target
- Default target is **3 points** from entry price
- For long positions: Exit when LTP >= Entry Price + Target
- For short positions: Exit when LTP <= Entry Price - Target

### Example
- Entry Price: 100
- Target: 3
- Exit Price: 103 (for long) or 97 (for short)

### Editing Target
1. Click on the target value in the Positions table
2. Enter new target value
3. Press Enter or click outside to save

### Auto-Close Mechanism
- The target monitor service runs continuously in the background
- Checks positions every second against current LTP
- When target is reached, automatically creates a MARKET order to close the position
- Order is processed immediately by the order execution system

## Technical Details

### Backend Changes
1. **models.py**: Added `target` column to Position model (default: 3.0)
2. **routers/positions.py**: 
   - Returns target instead of status
   - Added PUT /positions/target endpoint to update target
3. **services/target_monitor.py**: New service that monitors positions and auto-closes when target reached
4. **main.py**: Starts target monitor on application startup

### Frontend Changes
1. **PositionsTable.jsx**: 
   - Replaced Status column with Target column
   - Added inline editing for target values
   - Displays current target with click-to-edit functionality

### Database Migration
Run the migration script to add the target column to existing positions:
```bash
cd backend
python scripts/add_target_column.py
```

## Configuration
To change the default target value, modify the default in:
- `backend/models.py`: Position model target column default
- `backend/services/order_updater.py`: Position creation target value
