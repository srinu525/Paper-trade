# Webhook Quick Reference - Multi-User

## Generate API Key

```bash
python backend/scripts/generate_api_key.py
```

## Webhook Format

```json
{
  "api_key": "USER_SPECIFIC_API_KEY",
  "action": "BUY" or "SELL",
  "symbol": "RELIANCE-EQ",
  "quantity": 10,
  "product_type": "DELIVERY" or "INTRADAY",
  "exchange": "NSE" (optional)
}
```

## User Targeting

| User | API Key | Webhook |
|------|---------|---------|
| User 1 | `abc123...` | `{"api_key": "abc123...", "action": "BUY"}` |
| User 2 | `def456...` | `{"api_key": "def456...", "action": "BUY"}` |
| User 3 | `ghi789...` | `{"api_key": "ghi789...", "action": "BUY"}` |

## Test Commands

### User 1
```bash
curl -X POST http://localhost:5000/tradingview \
  -H "Content-Type: application/json" \
  -d '{"api_key": "user1_key", "action": "BUY", "symbol": "RELIANCE-EQ", "quantity": 1}'
```

### User 2
```bash
curl -X POST http://localhost:5000/tradingview \
  -H "Content-Type: application/json" \
  -d '{"api_key": "user2_key", "action": "BUY", "symbol": "INFY-EQ", "quantity": 1}'
```

## TradingView Setup

### Alert Message (User 1)
```json
{
  "api_key": "user1_api_key_here",
  "action": "{{strategy.order.action}}",
  "symbol": "{{ticker}}",
  "quantity": 10
}
```

### Alert Message (User 2)
```json
{
  "api_key": "user2_api_key_here",
  "action": "{{strategy.order.action}}",
  "symbol": "{{ticker}}",
  "quantity": 5
}
```

## Key Points

✅ Each user needs unique API key
✅ API key identifies which user's account to trade
✅ Same webhook endpoint for all users
✅ Complete data isolation per user
✅ Different strategies per user supported

## Security

❌ Never share API keys
❌ Never commit to Git
❌ Never reuse across users
✅ Store securely
✅ Regenerate if compromised
✅ One key per user
