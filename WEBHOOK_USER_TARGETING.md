# Webhook User Targeting Guide

## How Webhooks Target Specific Users

Each user has a **unique API key** that identifies them. The webhook uses this API key to determine which user's account to trade on.

## Step 1: Generate API Key for Each User

### Method 1: Using the Script
```bash
# Generate API key for a user
python backend/scripts/generate_api_key.py
```

**Output**:
```
Available users:
1. user1@example.com (ID: 1)
2. user2@example.com (ID: 2)
3. user3@example.com (ID: 3)

Enter user ID: 1

Generated API Key for user1@example.com:
abc123def456ghi789jkl012mno345pqr678stu901vwx234yz

Save this key securely - it cannot be retrieved again!
```

### Method 2: Via Database Query
```bash
# List all users
python backend/scripts/list_users.py
```

## Step 2: Configure Webhooks for Each User

### User 1 Webhook (TradingView/External System)
```json
{
  "api_key": "user1_api_key_abc123",
  "action": "BUY",
  "symbol": "RELIANCE-EQ",
  "quantity": 10
}
```

### User 2 Webhook (Different Strategy)
```json
{
  "api_key": "user2_api_key_def456",
  "action": "SELL",
  "symbol": "INFY-EQ",
  "quantity": 5
}
```

### User 3 Webhook (Another Strategy)
```json
{
  "api_key": "user3_api_key_ghi789",
  "action": "BUY",
  "symbol": "TCS-EQ",
  "quantity": 20
}
```

## How It Works

### 1. Webhook Receives Request
```
POST /tradingview
{
  "api_key": "user1_api_key_abc123",
  "action": "BUY",
  "symbol": "RELIANCE-EQ"
}
```

### 2. System Identifies User
```python
# Backend looks up user by API key
user = get_user_by_api_key(db, "user1_api_key_abc123")
# Returns: User(id=1, email="user1@example.com")
```

### 3. Order Placed for That User
```python
# Order created with user_id=1
order = Order(
    user_id=1,  # User 1's order
    symbol="RELIANCE-EQ",
    ...
)
```

### 4. Position/Holding Linked to User
```python
# Position created with user_id=1
position = Position(
    user_id=1,  # User 1's position
    symbol="RELIANCE-EQ",
    ...
)
```

## Multi-User Setup Examples

### Example 1: TradingView with Multiple Users

**User 1 Alert (Strategy A)**:
```
Webhook URL: https://your-domain.com/tradingview
Message:
{
  "api_key": "{{strategy.api_key_user1}}",
  "action": "{{strategy.order.action}}",
  "symbol": "{{ticker}}"
}
```

**User 2 Alert (Strategy B)**:
```
Webhook URL: https://your-domain.com/tradingview
Message:
{
  "api_key": "{{strategy.api_key_user2}}",
  "action": "{{strategy.order.action}}",
  "symbol": "{{ticker}}"
}
```

### Example 2: Different Strategies per User

**User 1: Scalping Strategy**
```bash
curl -X POST https://your-domain.com/tradingview \
  -H "Content-Type: application/json" \
  -d '{
    "api_key": "user1_scalping_key",
    "action": "BUY",
    "symbol": "NIFTY-FUT",
    "quantity": 50,
    "product_type": "INTRADAY"
  }'
```

**User 2: Swing Trading Strategy**
```bash
curl -X POST https://your-domain.com/tradingview \
  -H "Content-Type: application/json" \
  -d '{
    "api_key": "user2_swing_key",
    "action": "BUY",
    "symbol": "RELIANCE-EQ",
    "quantity": 100,
    "product_type": "DELIVERY"
  }'
```

**User 3: Options Strategy**
```bash
curl -X POST https://your-domain.com/tradingview \
  -H "Content-Type: application/json" \
  -d '{
    "api_key": "user3_options_key",
    "action": "BUY",
    "symbol": "NIFTY24MAR24700CE",
    "quantity": 1,
    "product_type": "INTRADAY"
  }'
```

## Security Best Practices

### 1. Keep API Keys Secret
```
❌ DON'T: Share API keys in public
❌ DON'T: Commit API keys to Git
❌ DON'T: Use same API key for multiple users
✅ DO: Store API keys securely
✅ DO: Use environment variables
✅ DO: Generate unique key per user
```

### 2. API Key Storage

**TradingView**:
- Store in strategy parameters (private)
- Use {{strategy.api_key}} variable

**External Systems**:
- Environment variables
- Secure configuration files
- Secret management systems

### 3. Regenerate if Compromised
```bash
# If API key is compromised, regenerate
python backend/scripts/generate_api_key.py
# Select user
# New key generated, old key invalidated
```

## Testing Multi-User Webhooks

### Test User 1
```bash
curl -X POST http://localhost:5000/tradingview \
  -H "Content-Type: application/json" \
  -d '{
    "api_key": "user1_test_key",
    "action": "BUY",
    "symbol": "RELIANCE-EQ",
    "quantity": 1
  }'
```

**Check**:
- Order appears in User 1's orders
- Position created for User 1
- User 2 and User 3 NOT affected

### Test User 2
```bash
curl -X POST http://localhost:5000/tradingview \
  -H "Content-Type: application/json" \
  -d '{
    "api_key": "user2_test_key",
    "action": "BUY",
    "symbol": "INFY-EQ",
    "quantity": 1
  }'
```

**Check**:
- Order appears in User 2's orders
- Position created for User 2
- User 1 and User 3 NOT affected

## User Isolation

### Data Isolation
Each user has separate:
- Orders
- Trades
- Positions
- Holdings
- Watchlist
- Preferences
- P&L

### Example Database State
```
Orders Table:
| id | user_id | symbol      | quantity |
|----|---------|-------------|----------|
| 1  | 1       | RELIANCE-EQ | 10       |
| 2  | 2       | INFY-EQ     | 5        |
| 3  | 1       | TCS-EQ      | 15       |
| 4  | 3       | HDFC-EQ     | 20       |

Positions Table:
| id | user_id | symbol      | quantity |
|----|---------|-------------|----------|
| 1  | 1       | RELIANCE-EQ | 10       |
| 2  | 2       | INFY-EQ     | 5        |
| 3  | 3       | HDFC-EQ     | 20       |
```

## Common Scenarios

### Scenario 1: Family Account
```
Father: user1_api_key → Conservative strategy
Mother: user2_api_key → Moderate strategy
Son:    user3_api_key → Aggressive strategy
```

### Scenario 2: Multiple Strategies
```
User 1:
- Strategy A: user1_strategy_a_key
- Strategy B: user1_strategy_b_key
(Same user, different strategies)
```

### Scenario 3: Team Trading
```
Trader 1: user1_api_key → Equity trading
Trader 2: user2_api_key → F&O trading
Trader 3: user3_api_key → Options trading
```

## Troubleshooting

### Issue: Wrong User Receiving Orders
**Cause**: Using wrong API key
**Solution**: Verify API key matches intended user

### Issue: API Key Not Working
**Cause**: Key not generated or expired
**Solution**: Regenerate API key

### Issue: Orders Going to Wrong Account
**Cause**: Copy-paste error in API key
**Solution**: Double-check API key in webhook

## API Key Management Script

Create a helper script to manage API keys:

```python
# backend/scripts/manage_api_keys.py
import sys
sys.path.insert(0, '..')

from db import SessionLocal
from models import User
from core.security import get_password_hash
import secrets

def list_users_with_keys():
    db = SessionLocal()
    users = db.query(User).all()
    
    print("\nUsers and API Keys:")
    print("-" * 60)
    for user in users:
        has_key = "✓" if user.api_key_hash else "✗"
        print(f"{user.id}. {user.email} - API Key: {has_key}")
    
    db.close()

def generate_key_for_user(user_id):
    db = SessionLocal()
    user = db.query(User).filter(User.id == user_id).first()
    
    if not user:
        print(f"User {user_id} not found")
        return
    
    # Generate new API key
    api_key = secrets.token_urlsafe(32)
    user.api_key_hash = get_password_hash(api_key)
    db.commit()
    
    print(f"\nAPI Key for {user.email}:")
    print(api_key)
    print("\nSave this key - it cannot be retrieved!")
    
    db.close()

if __name__ == "__main__":
    list_users_with_keys()
```

## Summary

**To target a specific user with a webhook**:
1. Generate unique API key for that user
2. Use that API key in the webhook payload
3. System automatically routes order to that user
4. Each user's data is completely isolated

**Key Points**:
- ✅ One API key per user
- ✅ API key identifies the user
- ✅ Complete data isolation
- ✅ Multiple users can use same webhook endpoint
- ✅ Different strategies per user supported
