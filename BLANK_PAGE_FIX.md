# Fix for Blank Positions Page

## Problem
The Positions table was showing a blank page because the code was trying to call `.toFixed(2)` on `position.target` which could be undefined for positions created before the target column was added.

## Solution
Added null coalescing operator (`??`) to provide a default value of 3 when target is undefined:

```javascript
// Before (causes crash if target is undefined)
position.target.toFixed(2)

// After (safe, uses default value of 3)
(position.target ?? 3).toFixed(2)
```

## Files Changed
- `frontend/src/components/PositionsTable.jsx`
  - Line with `position.target.toFixed(2)` → `(position.target ?? 3).toFixed(2)`
  - Line with `position.target.toString()` → `(position.target ?? 3).toString()`

## Testing
1. Refresh the frontend page (Ctrl+Shift+R to clear cache)
2. Navigate to Positions table
3. Should now display correctly with target values showing as 3.00

## Note
All positions in the database already have the target field set to 3.0 after running the migration script, so this is just a safety measure for edge cases.
