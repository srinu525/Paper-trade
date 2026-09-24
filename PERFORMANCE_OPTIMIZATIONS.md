# Performance Optimization Report

## Critical Issues Found

### 1. **N+1 Query Problem in get_lotsize()**
**Location**: `backend/routers/positions.py:40`, `backend/routers/orders.py:234`

**Problem**: `get_lotsize()` is called inside a loop for each position/order, causing multiple CSV lookups.

**Impact**: HIGH - For 100 positions, this means 100 CSV file reads or cache lookups.

**Solution**: Batch load lotsizes or cache them.

```python
# BEFORE (Slow)
for pos in positions_query:
    lotsize = get_lotsize(pos.instrument_token)  # Called N times
    
# AFTER (Fast)
# Pre-load all lotsizes in one go
tokens = [pos.instrument_token for pos in positions_query]
lotsizes = {token: get_lotsize(token) for token in set(tokens)}
for pos in positions_query:
    lotsize = lotsizes.get(pos.instrument_token, 1)
```

---

### 2. **Inefficient User Lookup in Webhook**
**Location**: `backend/routers/tradingview.py:37-41`

**Problem**: Loading ALL users with API keys and iterating to verify password hash.

```python
users = db.query(User).filter(User.api_key_hash != None).all()  # Loads ALL users!
for u in users:
    if u.api_key_hash and verify_password(payload.api_key, u.api_key_hash):
```

**Impact**: CRITICAL - O(N) complexity, gets worse as users grow.

**Solution**: Use indexed lookup or hash the API key before querying.

---

### 3. **Missing Database Indexes**
**Location**: `backend/models.py`

**Problem**: Missing composite indexes for common queries.

**Missing Indexes**:
- `Order.status` - frequently filtered
- `Position.net_quantity` - frequently filtered (net_quantity != 0)
- Composite: `(user_id, status)` on Orders
- Composite: `(user_id, net_quantity)` on Positions
- Composite: `(instrument_token, exch_seg)` on LTP/OHLC

**Impact**: MEDIUM-HIGH - Full table scans on filtered queries.

---

### 4. **Database Writes on Every LTP Update**
**Location**: `backend/services/smart_stream.py:268-295`

**Problem**: Writing to database on EVERY LTP tick (could be 100s per second).

```python
def on_data(wsapp, message):
    # ... 
    db = SessionLocal()
    # Update LTP in database on EVERY tick
    ltp_record = db.query(LTP).filter(...).first()
    if ltp_record:
        ltp_record.price = price
    db.commit()  # Commit on every tick!
```

**Impact**: CRITICAL - Causes database locks, slows down entire system.

**Solution**: Batch writes or reduce write frequency (e.g., write every 5 seconds).

---

### 5. **No Connection Pooling**
**Location**: `backend/db.py`

**Problem**: SQLite doesn't benefit from pooling, but the code creates new sessions frequently.

**Impact**: MEDIUM - Session creation overhead.

**Solution**: Use connection pooling or session reuse patterns.

---

### 6. **Synchronous Database Calls in Async Endpoints**
**Location**: Multiple routers

**Problem**: Using synchronous SQLAlchemy in async FastAPI endpoints blocks the event loop.

```python
@router.get("")
async def get_positions(...):  # async but...
    positions = db.query(Position).filter(...).all()  # synchronous DB call!
```

**Impact**: MEDIUM - Blocks event loop, reduces concurrency.

**Solution**: Use `asyncio.to_thread()` or switch to async SQLAlchemy.

---

### 7. **Excessive Logging**
**Location**: `backend/services/smart_stream.py`, `backend/services/target_monitor.py`

**Problem**: Logging on every LTP update and position check.

**Impact**: LOW-MEDIUM - I/O overhead, log file bloat.

**Solution**: Reduce log verbosity or use conditional logging.

---

### 8. **No Response Caching**
**Location**: `backend/routers/portfolio.py:20`

**Problem**: Portfolio cache timeout is only 10 seconds, but data doesn't change that frequently.

**Impact**: MEDIUM - Unnecessary recalculations.

**Solution**: Increase cache timeout to 30-60 seconds or invalidate on actual changes.

---

### 9. **Inefficient CSV Parsing**
**Location**: `backend/instruments.py`

**Problem**: If CSV is parsed on every lookup without proper caching.

**Impact**: MEDIUM - Depends on implementation.

**Solution**: Ensure CSV is loaded once and cached in memory.

---

### 10. **Multiple Database Sessions in Smart Stream**
**Location**: `backend/services/smart_stream.py:268`

**Problem**: Creating new DB session on every LTP update.

```python
def on_data(wsapp, message):
    db = SessionLocal()  # New session every tick!
    # ... do work ...
    db.close()
```

**Impact**: HIGH - Session creation overhead + connection overhead.

---

## Quick Wins (Implement First)

### 1. Add Missing Indexes
```python
# In models.py, add these indexes:

class Order(Base):
    # Add composite index
    __table_args__ = (
        Index('ix_order_user_status', 'user_id', 'status'),
    )

class Position(Base):
    __table_args__ = (
        Index('ix_position_user_qty', 'user_id', 'net_quantity'),
        UniqueConstraint("user_id", "instrument_token", "product_type", name="uniq_user_instrument_product_position"),
    )

class LTP(Base):
    __table_args__ = (
        Index('ix_ltp_token_exch', 'instrument_token', 'exch_seg'),
        UniqueConstraint("instrument_token", "exch_seg", name="uniq_instrument_exch_ltp"),
    )
```

### 2. Batch LTP Database Writes
```python
# In smart_stream.py, batch writes every 5 seconds
_ltp_write_queue = {}
_last_write_time = time.time()

def on_data(wsapp, message):
    # ... parse data ...
    
    # Add to queue instead of immediate write
    _ltp_write_queue[tk] = price
    
    # Write batch every 5 seconds
    if time.time() - _last_write_time > 5:
        _flush_ltp_queue()
        _last_write_time = time.time()
```

### 3. Fix Webhook User Lookup
```python
# In tradingview.py
# Option 1: Hash the API key and use indexed lookup
api_key_hash = hash_password(payload.api_key)  # Use same hash function
user = db.query(User).filter(User.api_key_hash == api_key_hash).first()

# Option 2: Add API key index and use LIKE (if partial matching needed)
# But Option 1 is better for security
```

### 4. Optimize get_lotsize Calls
```python
# In positions.py
@router.get("")
async def get_positions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    positions_query = db.query(Position).filter(
        Position.user_id == current_user.id,
        Position.net_quantity != 0
    ).all()

    # Batch load lotsizes
    tokens = {pos.instrument_token for pos in positions_query}
    lotsizes = {token: get_lotsize(token) for token in tokens}

    positions = []
    for pos in positions_query:
        lotsize = lotsizes.get(pos.instrument_token, 1) if pos.exch_seg == 'NFO' else 1
        # ... rest of code
```

### 5. Increase Portfolio Cache Timeout
```python
# In portfolio.py
_cache_timeout = 30  # Increase from 10 to 30 seconds
```

### 6. Reduce Database Writes in on_data
```python
# Only write LTP to DB every N seconds, not on every tick
# Keep in-memory cache for real-time data
# Write to DB periodically for persistence
```

---

## Medium Priority Optimizations

### 7. Use Async Database Calls
```python
# Install: pip install sqlalchemy[asyncio] aiosqlite
# Convert to async SQLAlchemy for true async I/O
```

### 8. Add Database Connection Pooling
```python
# In db.py
from sqlalchemy.pool import QueuePool

engine = create_engine(
    DATABASE_URL,
    poolclass=QueuePool,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True
)
```

### 9. Optimize Target Monitor
```python
# Use caching to avoid repeated DB queries
# Only check positions that have trailing parameters set
```

---

## Long-term Optimizations

### 10. Consider Redis for Caching
- Cache LTP data in Redis instead of SQLite
- Cache portfolio summaries
- Cache user sessions

### 11. Database Migration to PostgreSQL
- SQLite has limitations with concurrent writes
- PostgreSQL handles concurrent connections better
- Better for production workloads

### 12. Add Query Result Caching
- Use `@lru_cache` for frequently called functions
- Cache instrument lookups
- Cache user preferences

---

## Monitoring Recommendations

1. Add query timing middleware
2. Log slow queries (>100ms)
3. Monitor database lock wait times
4. Track WebSocket message queue sizes
5. Monitor memory usage for caches

---

## Expected Performance Improvements

| Optimization | Expected Speedup | Difficulty |
|--------------|------------------|------------|
| Add indexes | 2-5x | Easy |
| Batch LTP writes | 10-50x | Easy |
| Fix webhook lookup | 10-100x | Easy |
| Batch lotsize calls | 2-3x | Easy |
| Increase cache timeout | 1.5-2x | Easy |
| Async DB calls | 2-3x | Medium |
| Redis caching | 3-5x | Medium |
| PostgreSQL migration | 2-4x | Hard |

**Total Expected Improvement: 5-20x faster** (with quick wins implemented)
