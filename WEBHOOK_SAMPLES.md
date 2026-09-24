# TradingView Webhook Samples

## Overview
The webhook endpoint allows TradingView (or any external system) to place orders automatically using your saved order form preferences.

## Endpoint
```
POST http://your-domain:5000/tradingview
Content-Type: application/json
```

## Authentication
Use your API key generated from the backend. The API key identifies which user's preferences to use.

## How It Works
1. Webhook sends `api_key` and `action` (BUY/SELL)
2. System loads your saved order form preferences
3. Optional fields in webhook can override preferences
4. Order is placed automatically

### Symbol Fallback Behavior
If `symbol` is not provided in the webhook payload, the system will:
1. Look for the last order placed by the user
2. Use the instrument token from that order

This allows you to omit the symbol in webhook calls after placing at least one manual order through the UI.

### Trailing Stop-Loss Parameters
The webhook automatically applies trailing stop-loss parameters from your saved order form preferences:
- `AP` (Activation Point): Points from entry to activate trailing
- `SL` (Stop Loss): Points from entry for stop loss
- `BE` (Break Even): Points from entry for break even
- `TJ` (Trailing Jump): Points to trail by

These values are loaded from your order form settings and applied to positions created via webhook orders.

To set these parameters:
1. Open the order form in the UI
2. Fill in the trailing stop-loss fields at the bottom
3. The values are automatically saved and will be used for all webhook orders

---

## Sample 1: Basic Buy Signal (Uses All Preferences)

```json
{
  "api_key": "your_api_key_here",
  "action": "BUY"
}
```

**What happens:**
- Uses symbol from your saved preferences
- Uses quantity from your saved preferences
- Uses price/order type from your saved preferences
- Uses exchange from your saved preferences
- Uses product type from your saved preferences

---

## Sample 2: Buy with Custom Symbol

```json
{
  "api_key": "your_api_key_here",
  "action": "BUY",
  "symbol": "3045"
}
```

**What happens:**
- Uses symbol token `3045` (overrides preference)
- Uses quantity, price, exchange, product type from preferences

---

## Sample 3: Sell with Custom Quantity

```json
{
  "api_key": "your_api_key_here",
  "action": "SELL",
  "quantity": 50
}
```

**What happens:**
- Sells 50 units (overrides preference)
- Uses symbol, price, exchange, product type from preferences

---

## Sample 4: Buy with Multiple Overrides

```json
{
  "api_key": "your_api_key_here",
  "action": "BUY",
  "symbol": "64854",
  "quantity": 2,
  "exchange": "NFO",
  "product_type": "INTRADAY"
}
```

**What happens:**
- Buys symbol token `64854` on NFO exchange
- Quantity: 2 lots
- Product: INTRADAY
- Uses price/order type from preferences

---

## Sample 5: TradingView Alert Message Format

In TradingView, create an alert with this message:

```json
{
  "api_key": "{{strategy.api_key}}",
  "action": "{{strategy.order.action}}",
  "symbol": "{{ticker}}",
  "quantity": {{strategy.order.contracts}}
}
```

Or simpler version:

```json
{
  "api_key": "your_api_key_here",
  "action": "BUY"
}
```

---

## Field Reference

| Field | Type | Required | Description | Example |
|-------|------|----------|-------------|---------|
| `api_key` | string | ✅ Yes | Your API key | `"abc123..."` |
| `action` | string | ✅ Yes | BUY or SELL | `"BUY"` |
| `symbol` | string | ❌ No | Symbol token or name | `"3045"` or `"SBIN-EQ"` |
| `quantity` | integer | ❌ No | Quantity to trade | `50` or `2` (lots for NFO) |
| `exchange` | string | ❌ No | Exchange segment | `"NSE"`, `"NFO"`, `"BSE"` |
| `product_type` | string | ❌ No | Product type | `"INTRADAY"`, `"DELIVERY"`, `"CARRYFORWARD"` |

---

## Response Format

### Success Response (200 OK)
```json
{
  "message": "Webhook order accepted",
  "order": {
    "oid": 123,
    "status": "completed",
    "price": 215.50,
    "quantity": 1
  }
}
```

### Error Responses

**Invalid API Key (401)**
```json
{
  "detail": "Invalid API key"
}
```

**Missing API Key (401)**
```json
{
  "detail": "API key is missing"
}
```

**Invalid Action (400)**
```json
{
  "detail": "Invalid action, must be BUY or SELL"
}
```

**Missing Preferences (400)**
```json
{
  "detail": "Webhook requires that your user's order form preferences include symbol, quantity and exchange. Please set them in the UI."
}
```

**Instrument Not Found (404)**
```json
{
  "detail": "Instrument with token/symbol INVALID not found in CSV."
}
```

**Algo Mode Not Enabled (403)**
```json
{
  "detail": "Algo trading is not enabled for this user."
}
```

---

## Setup Steps

### 1. Generate API Key
Run this script to generate your API key:
```bash
python backend/scripts/generate_api_key.py
```

Save the generated API key securely.

### 2. Enable Algo Mode
In the frontend:
1. Go to Order Form
2. Check the "Algo" checkbox
3. This enables webhook trading

### 3. Set Order Form Preferences
Configure your default order settings:
- Symbol (or leave empty to use last order's symbol in webhook)
- Quantity (or leave empty to specify in webhook)
- Order Type (MARKET or LIMIT)
- Price (if LIMIT order)
- Product Type (INTRADAY, DELIVERY, CARRYFORWARD)
- Exchange (NSE, NFO, BSE)
- Trailing Stop-Loss Parameters (optional):
  - AP (Activation Point in points)
  - SL (Stop Loss in points)
  - BE (Break Even in points)
  - TJ (Trailing Jump in points)

### 4. Configure TradingView Alert
1. Create your strategy/indicator
2. Set up alert
3. Webhook URL: `http://your-domain:5000/tradingview`
4. Message: Use one of the JSON samples above

---

## Testing with cURL

### Test Buy Order
```bash
curl -X POST http://localhost:5000/tradingview \
  -H "Content-Type: application/json" \
  -d '{
    "api_key": "your_api_key_here",
    "action": "BUY"
  }'
```

### Test Sell Order with Symbol
```bash
curl -X POST http://localhost:5000/tradingview \
  -H "Content-Type: application/json" \
  -d '{
    "api_key": "your_api_key_here",
    "action": "SELL",
    "symbol": "3045",
    "quantity": 10
  }'
```

---

## Best Practices

1. **Keep API Key Secret**: Never share or commit your API key
2. **Test First**: Use cURL to test before connecting TradingView
3. **Set Defaults**: Configure order form preferences for common settings
4. **Monitor Logs**: Check backend logs for webhook activity
5. **Use Algo Mode**: Enable algo mode to allow webhook orders
6. **Validate Symbols**: Ensure symbol tokens are correct in your CSV

---

## Troubleshooting

### Webhook Not Working
1. Check if algo mode is enabled
2. Verify API key is correct
3. Check backend logs for errors
4. Ensure order form preferences are set

### Orders Not Placing
1. Check if you have sufficient funds
2. Verify symbol exists in instruments.csv
3. Check if exchange is correct
4. Ensure quantity is valid (lots for NFO)

### Authentication Errors
1. Regenerate API key if needed
2. Check if API key is properly formatted
3. Ensure no extra spaces in JSON

---

## Security Notes

- API keys are hashed in the database
- Each user has a unique API key
- Webhooks require valid API key for authentication
- Algo mode must be explicitly enabled
- All orders are logged and auditable
