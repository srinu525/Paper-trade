# Summary of Changes - Target-Based Auto Exit Feature

## Changes Made

### 1. Database Schema
- **File**: `backend/models.py`
- **Change**: Added `target` column to Position model with default value of 3.0
- **Migration**: Created `backend/scripts/add_target_column.py` to add column to existing database

### 2. Backend API
- **File**: `backend/routers/positions.py`
  - Modified GET /positions endpoint to return `target` instead of `status`
  - Added PUT /positions/target endpoint to update target value for a position
  - Added UpdateTargetRequest Pydantic model

### 3. Target Monitoring Service
- **File**: `backend/services/target_monitor.py` (NEW)
  - Monitors all open positions every second
  - Compares current LTP with target price
  - For long positions: Creates SELL order when LTP >= Entry + Target
  - For short positions: Creates BUY order when LTP <= Entry - Target
  - Creates MARKET orders for immediate execution

### 4. Application Startup
- **File**: `backend/main.py`
  - Added import and startup task for target_monitor service
  - Service runs continuously in background

### 5. Position Creation
- **File**: `backend/services/order_updater.py`
  - Updated all Position() instantiations to include `target=3.0`
  - Ensures all new positions have default target value

- **File**: `backend/scripts/normalize_product_types.py`
  - Updated Position creation to include `target=3.0`

### 6. Frontend UI
- **File**: `frontend/src/components/PositionsTable.jsx`
  - Changed "Status" column header to "Target"
  - Added state management for target editing (editingTarget, targetValue)
  - Added handleTargetClick() function to enable editing
  - Added handleTargetUpdate() function to save changes via API
  - Implemented inline editing: click target value to edit, press Enter or blur to save
  - Target values display with 2 decimal places

## How to Use

### For Users
1. Open the Positions table
2. Click on any target value to edit it
3. Enter new target (e.g., 5 for 5 points)
4. Press Enter or click outside to save
5. Position will auto-close when target is reached

### For Developers
1. Run migration: `python backend/scripts/add_target_column.py`
2. Restart backend server
3. Target monitor will start automatically
4. Check logs for "Target reached" messages when positions are auto-closed

## Default Behavior
- All new positions get target = 3.0 by default
- Target is in price points (not percentage)
- Auto-close uses MARKET orders for immediate execution
- Works for both long and short positions

## Testing
1. Create a position (BUY or SELL)
2. Set target to a small value (e.g., 0.5)
3. Wait for price to move
4. Position should auto-close when target is reached
5. Check Orders table for the auto-generated close order
