# Capacity Quick Reference

## Multi-User Support

| Feature | Supported | Notes |
|---------|-----------|-------|
| Multiple users | ✅ YES | Fully isolated data per user |
| Concurrent positions | ✅ YES | All users monitored simultaneously |
| Shared token subscriptions | ✅ YES | Efficient resource usage |
| Per-user API keys | ✅ YES | Unique webhook access |
| Per-user watchlists | ✅ YES | Independent watchlists |
| Per-user preferences | ✅ YES | Separate order form settings |

## Token Capacity

| Metric | Value | Status |
|--------|-------|--------|
| Angel One limit | ~1000 tokens | Hard limit |
| Recommended max | 500-800 tokens | Safe zone |
| Current implementation | Single WebSocket | Shared across users |
| Token overlap benefit | 30-50% typical | Reduces total subscriptions |

## User Capacity Estimates

### Conservative (Recommended)
- **Users**: 50-100
- **Positions per user**: 10-50
- **Total unique tokens**: 500-800
- **Status**: ✅ Excellent performance

### Moderate
- **Users**: 100-200
- **Positions per user**: 5-20
- **Total unique tokens**: 800-1000
- **Status**: ⚠️ Monitor closely, may need optimization

### Aggressive (Not Recommended)
- **Users**: 200+
- **Total unique tokens**: 1000+
- **Status**: 🔴 Requires architecture changes

## Performance Metrics

| Metric | Current | Good | Warning | Critical |
|--------|---------|------|---------|----------|
| Unique tokens | - | <500 | 500-800 | >800 |
| Total positions | - | <1000 | 1000-5000 | >5000 |
| LTP updates/sec | - | <100 | 100-500 | >500 |
| Cache hit rate | - | >90% | 80-90% | <80% |
| Query time (ms) | - | <10 | 10-50 | >50 |
| Memory (MB) | - | <50 | 50-200 | >200 |

## When to Scale

### Migrate to PostgreSQL
- ✅ 50+ users
- ✅ 1000+ positions
- ✅ Frequent concurrent writes
- ✅ Need better performance

### Add Redis Caching
- ✅ 100+ users
- ✅ High LTP update rate
- ✅ Multiple backend instances
- ✅ Need faster response times

### Multiple Angel One Accounts
- ✅ 800+ unique tokens
- ✅ Hitting subscription limits
- ✅ Need more capacity
- ✅ Enterprise deployment

### Horizontal Scaling
- ✅ 200+ users
- ✅ High availability required
- ✅ Load balancing needed
- ✅ Zero-downtime deployments

## Quick Health Check

```bash
# Check current token count
sqlite3 backend/data/app.db "SELECT COUNT(DISTINCT instrument_token) FROM positions WHERE net_quantity != 0;"

# Check position count
sqlite3 backend/data/app.db "SELECT COUNT(*) FROM positions WHERE net_quantity != 0;"

# Check user count
sqlite3 backend/data/app.db "SELECT COUNT(*) FROM users;"

# Check positions per user
sqlite3 backend/data/app.db "SELECT user_id, COUNT(*) FROM positions WHERE net_quantity != 0 GROUP BY user_id;"
```

## Bottlenecks by Scale

### 1-50 Users
- **Bottleneck**: None
- **Action**: None needed

### 50-100 Users
- **Bottleneck**: SQLite concurrent writes
- **Action**: Consider PostgreSQL

### 100-200 Users
- **Bottleneck**: Token subscription limit
- **Action**: Token prioritization or multiple accounts

### 200+ Users
- **Bottleneck**: Single backend instance
- **Action**: Horizontal scaling + PostgreSQL + Redis
