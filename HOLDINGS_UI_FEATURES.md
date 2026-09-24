# Holdings Table UI Features - Complete

## Feature Comparison: Positions vs Holdings

| Feature | Positions Table | Holdings Table | Status |
|---------|----------------|----------------|--------|
| Display trailing columns | ✅ | ✅ | Complete |
| Inline order form | ✅ | ✅ | Complete |
| Click row to select | ✅ | ✅ | Complete |
| Quick BUY/SELL buttons | ✅ | ✅ | Complete |
| Market/Limit order toggle | ✅ | ✅ | Complete |
| Inline edit trailing params | ✅ | ✅ | Complete |
| Show calculated prices | ✅ | ✅ | Complete |
| Color-coded P&L | ✅ | ✅ | Complete |
| Color-coded trailing status | ✅ | ✅ | Complete |
| Real-time LTP updates | ✅ | ✅ | Complete |
| WebSocket integration | ✅ | ✅ | Complete |

## UI Layout

### Holdings Table Structure
```
┌─────────────────────────────────────────────────────────────────────────────┐
│ [Inline Order Form appears here when row selected]                          │
│ [Qty] [MKT▼] [Price if LMT] [BUY] [SELL] [✕]                               │
├─────────────────────────────────────────────────────────────────────────────┤
│ Symbol | Exch | Qty | Avg Price | LTP | P&L | AP | SL | BE | TJ | Trail    │
├─────────────────────────────────────────────────────────────────────────────┤
│ RELIANCE-EQ | NSE | 10 | 1000.00 | 1025.00 | +250.00 | 20 | 10 | 15 | 5 | ✓│
│                                                        (1020) (990) (1015)   │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Interactive Features

### 1. Row Selection (Inline Order Form)
**Action**: Click any row
**Result**: 
- Row highlights (dark background)
- Inline order form appears at top
- Quantity pre-filled
- LTP pre-filled as price

**Order Form Controls**:
- Quantity input (editable)
- Order type dropdown (MARKET/LIMIT)
- Price input (shows if LIMIT selected)
- BUY button (green)
- SELL button (red)
- Close button (✕)

### 2. Inline Editing (Trailing Parameters)
**Action**: Click on AP, SL, BE, or TJ column
**Result**:
- Cell becomes editable input field
- Current value pre-filled
- Focus on input

**Keyboard Controls**:
- Enter: Save changes
- Escape: Cancel editing
- Click outside: Save changes (onBlur)

**Visual Feedback**:
- Shows points value
- Shows calculated price in parentheses
- Example: `20 (1020)` means 20 points = ₹1020 price

### 3. Trailing Status Display
**Trail Column Shows**:
- Inactive: Gray dash (-)
- Active: Green checkmark with current SL
- Example: `✓ 10 (990)` means trailing active, SL at 10 points (₹990)

### 4. Color Coding
**P&L Column**:
- Green: Profit (≥ 0)
- Red: Loss (< 0)
- Bold font weight

**Trail Column**:
- Green: Trailing active
- Gray: Trailing inactive

## User Workflows

### Workflow 1: Place Order from Holdings
```
1. Click holding row → Row highlights, order form appears
2. Adjust quantity if needed
3. Select MARKET or LIMIT
4. If LIMIT, enter price
5. Click BUY or SELL
6. Order placed, form closes
```

### Workflow 2: Edit Trailing Parameters
```
1. Click AP column → Input field appears
2. Type new value (e.g., 25)
3. Press Enter → Saves to backend
4. Holdings table refreshes
5. Target monitor updates automatically
```

### Workflow 3: Monitor Trailing Status
```
1. View Trail column
2. If gray (-): Trailing not active
3. If green (✓ 10): Trailing active at 10 points
4. Calculated price shown: (990)
5. Updates in real-time via WebSocket
```

## Example Scenarios

### Scenario 1: Delivery Order Settled
```
Day 1:
- Place delivery order: RELIANCE @ ₹1000
- AP=20, SL=10, BE=15, TJ=5
- Shows in Positions table

Day 2 (3:30 PM):
- Position settles to holding
- Shows in Holdings table
- All trailing params visible
- Can edit any parameter
- Target monitor continues

Day 3+:
- Holdings table shows:
  Symbol: RELIANCE-EQ
  Qty: 10
  Avg: 1000.00
  LTP: 1025.00 (live)
  P&L: +250.00 (green)
  AP: 20 (1020) ← Click to edit
  SL: 10 (990) ← Click to edit
  BE: 15 (1015) ← Click to edit
  TJ: 5 ← Click to edit
  Trail: ✓ 10 (990) ← Active, green
```

### Scenario 2: Quick Sell from Holdings
```
1. Click RELIANCE row
2. Order form appears with:
   - Qty: 10 (pre-filled)
   - Type: MARKET
   - Price: 1025.00 (current LTP)
3. Click SELL
4. Order placed immediately
5. Holding sold, removed from table
```

### Scenario 3: Adjust Trailing After Settlement
```
1. Holding shows: AP=20, SL=10
2. Want to tighten stop-loss
3. Click SL column (shows 10)
4. Type: 8
5. Press Enter
6. SL updates to 8 (1008)
7. Target monitor now uses new SL
8. If price drops to 1008, auto-sells
```

## Technical Details

### State Management
```javascript
const [holdings, setHoldings] = useState([]);
const [selectedRow, setSelectedRow] = useState(null);
const [quantity, setQuantity] = useState('');
const [price, setPrice] = useState('');
const [orderType, setOrderType] = useState('MARKET');
const [editingField, setEditingField] = useState(null);
const [editValue, setEditValue] = useState('');
```

### Event Handlers
- `handleRowClick`: Select row, show order form
- `handlePlaceOrder`: Place BUY/SELL order
- `handleFieldEdit`: Start editing trailing param
- `handleFieldSave`: Save edited value to backend
- `handleFieldCancel`: Cancel editing

### WebSocket Integration
- Listens for `portfolio_update_received` event
- Auto-refreshes holdings on update
- Real-time LTP updates via `ltpMap`
- Trailing status updates automatically

### API Calls
- GET `/holdings`: Fetch holdings with trailing params
- PATCH `/holdings/{id}/trailing`: Update trailing params
- POST `/orders`: Place order from holding

## Keyboard Shortcuts

| Key | Action | Context |
|-----|--------|---------|
| Click row | Select/deselect | Any row |
| Click column | Edit field | AP, SL, BE, TJ columns |
| Enter | Save | Editing field |
| Escape | Cancel | Editing field |
| Tab | Next field | Order form |

## Visual Indicators

| Indicator | Meaning |
|-----------|---------|
| Dark row background | Selected row |
| Green text | Profit / Active trailing |
| Red text | Loss |
| Gray text | Inactive / No value |
| (Price) | Calculated price |
| ✓ | Trailing active |
| - | No value / Inactive |

## Responsive Behavior

- Table scrolls horizontally if needed
- Sticky header stays visible
- Order form floats at top
- Max height: 400px with scroll
- All columns visible on standard screens

## Summary

The Holdings table now has COMPLETE feature parity with the Positions table:
✅ Inline order form for quick trading
✅ Inline editing for trailing parameters
✅ Visual feedback and color coding
✅ Real-time updates via WebSocket
✅ Calculated prices for easy understanding
✅ Keyboard shortcuts for efficiency
✅ Professional UI matching Positions table
