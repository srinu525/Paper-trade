# Trailing Stop-Loss Display Fix

## Issue
When trailing stop-loss was activated, the frontend didn't update automatically. The Trail column only showed a tick mark (✓) instead of the actual trailing SL value.

## Changes Made

### 1. Frontend - PositionsTable.jsx

**Before**: Trail column showed only a tick mark
```jsx
<td style={{ color: position.is_trailing_active ? '#28a745' : '#6c757d' }}>
  {position.is_trailing_active ? '✓' : '-'}
</td>
```

**After**: Trail column shows the trailing SL value with calculated price
```jsx
<td style={{ color: position.is_trailing_active ? '#28a745' : '#6c757d' }}>
  {position.is_trailing_active && position.stop_loss_points !== null ? (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
      <span>{parseFloat(position.stop_loss_points).toFixed(2)}</span>
      <span style={{ fontSize: '10px', color: '#95a5a6', marginTop: '2px' }}>
        ({(position.quantity > 0 
          ? position.avgPrice - position.stop_loss_points 
          : position.avgPrice + position.stop_loss_points
        ).toFixed(2)})
      </span>
    </div>
  ) : '-'}
</td>
```

**Display Format**:
- Top line: SL in points (e.g., "5.00")
- Bottom line: Calculated absolute price in gray (e.g., "(245.00)")
- Green color when trailing is active
- Gray dash when not active

### 2. Backend - target_monitor.py

**Added WebSocket broadcasts** when trailing is activated or updated:

#### In `_check_activation_point()`:
```python
# After committing BE move
loop = smart_stream_manager._loop
if loop and loop.is_running():
    asyncio.run_coroutine_threadsafe(
        smart_stream_manager.broadcast_portfolio_update(pos.user_id), 
        loop
    )
```

#### In `_handle_trailing_activation()`:
```python
# After committing trailing activation
loop = smart_stream_manager._loop
if loop and loop.is_running():
    asyncio.run_coroutine_threadsafe(
        smart_stream_manager.broadcast_portfolio_update(pos.user_id), 
        loop
    )

# After committing trailing update
if needs_update:
    db.commit()
    logger.info(log_msg)
    
    # Broadcast update
    loop = smart_stream_manager._loop
    if loop and loop.is_running():
        asyncio.run_coroutine_threadsafe(
            smart_stream_manager.broadcast_portfolio_update(pos.user_id), 
            loop
        )
```

## How It Works

### Scenario 1: Trailing Activation (TJ > 0)
1. LTP hits activation point
2. Backend sets `is_trailing_active = 1` and initial `stop_loss_points`
3. Backend commits to database
4. Backend broadcasts portfolio update via WebSocket
5. Frontend receives update and re-renders
6. Trail column shows new SL value automatically

### Scenario 2: Trailing Update
1. LTP moves favorably (up for long, down for short)
2. Backend updates `stop_loss_points` to trail
3. Backend commits to database
4. Backend broadcasts portfolio update via WebSocket
5. Frontend receives update and re-renders
6. Trail column shows updated SL value automatically

### Scenario 3: Move to Break Even (TJ = null)
1. LTP hits activation point
2. Backend moves SL to BE: `stop_loss_points = -break_even_points`
3. Backend sets `is_trailing_active = 1`
4. Backend commits to database
5. Backend broadcasts portfolio update via WebSocket
6. Frontend receives update and re-renders
7. Trail column shows BE value automatically

## Benefits

1. **Real-time updates**: No manual refresh needed
2. **Clear visibility**: See exact trailing SL value, not just a tick mark
3. **Dual display**: Shows both points and calculated price
4. **Color coding**: Green when active, gray when inactive
5. **Consistent format**: Matches other columns (AP, SL, BE, TJ)

## Testing

### Test 1: Trailing Activation
1. Create position with AP=5, SL=6, BE=4, TJ=2
2. Wait for LTP to hit activation point
3. Verify Trail column updates automatically
4. Verify it shows the new SL value (not just ✓)

### Test 2: Trailing Update
1. After activation, watch as price moves favorably
2. Verify Trail column updates as SL trails
3. Verify no page refresh needed

### Test 3: Move to Break Even
1. Create position with AP=5, SL=6, BE=4, TJ=null
2. Wait for LTP to hit activation point
3. Verify Trail column shows BE value
4. Verify it updates automatically

## Display Examples

### Long Position (Entry = 250)
- AP = 5, SL = 6, BE = 4, TJ = 2
- After activation at 255:
  ```
  Trail Column:
  4.00
  (254.00)
  ```
  (SL moved to BE: 250 + 4 = 254)

### Short Position (Entry = 250)
- AP = 5, SL = 6, BE = 4, TJ = 2
- After activation at 245:
  ```
  Trail Column:
  4.00
  (246.00)
  ```
  (SL moved to BE: 250 - 4 = 246)

## Files Modified

1. `frontend/src/components/PositionsTable.jsx`
   - Changed Trail column to show SL value instead of tick mark
   - Added calculated price display

2. `backend/services/target_monitor.py`
   - Added WebSocket broadcasts in `_check_activation_point()`
   - Added WebSocket broadcasts in `_handle_trailing_activation()`

## No Breaking Changes

- Existing functionality unchanged
- All trailing logic works as before
- Only display and real-time updates improved
