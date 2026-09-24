# Target Feature - INTRADAY Only

## Overview
The target-based auto-exit feature is now **restricted to INTRADAY positions only**. Delivery and carryforward positions will not have target monitoring.

## Changes Made

### Backend (target_monitor.py)
- Added filter: `Position.product_type == 'INTRADAY'`
- Only INTRADAY positions are checked for target hits
- Delivery/Carryforward positions are ignored

### Frontend (PositionsTable.jsx)
- Target column shows value only for INTRADAY positions
- Shows "-" for Delivery/Carryforward positions
- Target editing disabled for non-INTRADAY positions

## Behavior by Product Type

| Product Type | Target Column | Auto-Close | Notes |
|--------------|---------------|------------|-------|
| **INTRADAY** | ✅ Editable | ✅ Yes | Auto-closes at target OR 3:15 PM |
| **DELIVERY** | ❌ Shows "-" | ❌ No | Manual exit only |
| **CARRYFORWARD** | ❌ Shows "-" | ❌ No | Manual exit only |

## Why INTRADAY Only?

1. **Intraday Trading**: Targets are essential for quick profit booking
2. **Day Trading**: Positions must close by EOD anyway
3. **Risk Management**: Automatic exit prevents holding overnight
4. **Delivery Trading**: Users typically want to hold for longer periods
5. **Investment Positions**: Targets may be too restrictive for long-term holds

## Example

### INTRADAY Position
```
Symbol: RELIANCE
Product: INTRADAY
Entry: 2500
Target: 3
Status: ✅ Auto-closes at 2503
```

### DELIVERY Position
```
Symbol: RELIANCE
Product: DELIVERY
Entry: 2500
Target: - (not applicable)
Status: ❌ Manual exit only
```

## Testing

1. **Create INTRADAY position**
   - Target column shows editable value (default 3.00)
   - Click to edit, set target
   - Auto-closes when target reached

2. **Create DELIVERY position**
   - Target column shows "-"
   - Cannot edit target
   - No auto-close, manual exit required

## Restart Required

After updating:
1. Restart backend server
2. Refresh frontend (Ctrl+Shift+R)
3. Test with INTRADAY positions
