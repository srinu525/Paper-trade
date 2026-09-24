# Deployment Guide - Holdings Target Monitor Update

## Overview

This update adds trailing stop-loss support for holdings (delivery positions after settlement). You need to apply database migrations and update code on all servers.

## Pre-Deployment Checklist

- [ ] Backup all databases
- [ ] Stop all running servers
- [ ] Pull latest code
- [ ] Run migration on each database
- [ ] Restart servers
- [ ] Verify functionality

## Step-by-Step Deployment

### Step 1: Backup Database (CRITICAL!)

**On each server**, backup the database:

```bash
# Find your database location
cd /path/to/your/project

# Backup the database
cp backend/data/app.db backend/data/app.db.backup.$(date +%Y%m%d_%H%M%S)

# Verify backup exists
ls -lh backend/data/app.db.backup.*
```

### Step 2: Stop Running Servers

**On each server**:

```bash
# If using PM2
pm2 stop trading-backend

# If using systemd
sudo systemctl stop trading-backend

# If running manually
# Press Ctrl+C in the terminal
```

### Step 3: Pull Latest Code

```bash
cd /path/to/your/project

# Pull latest changes
git pull origin main

# Or if you're copying files manually, ensure these files are updated:
# - backend/models.py
# - backend/routers/holdings.py
# - backend/services/target_monitor.py
# - backend/services/smart_stream.py
# - backend/scripts/settle_positions.py
# - backend/scripts/add_trailing_to_holdings.py (NEW)
# - frontend/src/components/HoldingsTable.jsx
```

### Step 4: Run Database Migration

**On each server**, run the migration script:

```bash
cd /path/to/your/project

# Run migration
python backend/scripts/add_trailing_to_holdings.py
```

**Expected Output**:
```
INFO:__main__:Adding trailing stop-loss columns to holdings table...
INFO:__main__:Adding column activation_point to holdings table...
INFO:__main__:✅ Added activation_point
INFO:__main__:Adding column stop_loss_points to holdings table...
INFO:__main__:✅ Added stop_loss_points
INFO:__main__:Adding column break_even_points to holdings table...
INFO:__main__:✅ Added break_even_points
INFO:__main__:Adding column trailing_jump to holdings table...
INFO:__main__:✅ Added trailing_jump
INFO:__main__:Adding column trailing_high to holdings table...
INFO:__main__:✅ Added trailing_high
INFO:__main__:Adding column is_trailing_active to holdings table...
INFO:__main__:✅ Added is_trailing_active
INFO:__main__:✅ All trailing columns added successfully!
INFO:__main__:Migration complete!
```

**If columns already exist**:
```
INFO:__main__:⏭️  Column activation_point already exists
INFO:__main__:⏭️  Column stop_loss_points already exists
...
```

### Step 5: Verify Migration

**Check database schema**:

```bash
sqlite3 backend/data/app.db "PRAGMA table_info(holdings);"
```

**Expected Output** (should include these columns):
```
...
14|activation_point|FLOAT|0||0
15|stop_loss_points|FLOAT|0||0
16|break_even_points|FLOAT|0||0
17|trailing_jump|FLOAT|0||0
18|trailing_high|FLOAT|0||0
19|is_trailing_active|INTEGER|1|0|0
...
```

### Step 6: Update Frontend (if needed)

If you have a separate frontend build:

```bash
cd frontend

# Install dependencies (if package.json changed)
npm install

# Build for production
npm run build

# Deploy build files to your web server
```

### Step 7: Restart Servers

**On each server**:

```bash
# If using PM2
pm2 restart trading-backend
pm2 logs trading-backend --lines 50

# If using systemd
sudo systemctl start trading-backend
sudo journalctl -u trading-backend -f

# If running manually
cd backend
python main.py
```

### Step 8: Verify Deployment

**Check logs for errors**:

```bash
# Should NOT see this error:
# "no such column: holdings.activation_point"

# Should see this on startup:
# "[SmartStream] Subscribed to X position tokens on exchange Y"
```

**Test in UI**:
1. Open Holdings table
2. Verify new columns appear: AP, SL, BE, TJ, Trail
3. Click a trailing column to edit
4. Verify changes save successfully

## Rollback Procedure (If Needed)

If something goes wrong:

### Option 1: Restore Database Backup

```bash
cd /path/to/your/project

# Stop server
pm2 stop trading-backend

# Restore backup
cp backend/data/app.db.backup.YYYYMMDD_HHMMSS backend/data/app.db

# Restart with old code
git checkout <previous-commit>
pm2 restart trading-backend
```

### Option 2: Remove Added Columns (Not Recommended)

```bash
# This is complex with SQLite, better to restore backup
# Only use if you understand SQLite ALTER TABLE limitations
```

## Troubleshooting

### Error: "no such column: holdings.activation_point"

**Cause**: Migration not run on this database

**Solution**:
```bash
python backend/scripts/add_trailing_to_holdings.py
```

### Error: "table holdings has no column named activation_point"

**Cause**: Code updated but migration not run

**Solution**: Run migration script

### Error: Migration script fails

**Cause**: Database locked or permissions issue

**Solution**:
```bash
# Stop all servers accessing the database
pm2 stop all

# Run migration
python backend/scripts/add_trailing_to_holdings.py

# Restart servers
pm2 restart all
```

### Frontend not showing new columns

**Cause**: Browser cache or build not updated

**Solution**:
```bash
# Clear browser cache (Ctrl+Shift+R)
# Or rebuild frontend
cd frontend
npm run build
```

## Multi-Server Deployment

If you have multiple servers (dev, staging, production):

### 1. Deploy to Dev First
```bash
# On dev server
1. Backup database
2. Pull code
3. Run migration
4. Test thoroughly
```

### 2. Deploy to Staging
```bash
# On staging server
1. Backup database
2. Pull code
3. Run migration
4. Test with production-like data
```

### 3. Deploy to Production
```bash
# On production server
1. Schedule maintenance window
2. Backup database
3. Stop server
4. Pull code
5. Run migration
6. Restart server
7. Monitor logs
8. Verify functionality
```

## Verification Checklist

After deployment, verify:

- [ ] Server starts without errors
- [ ] No "no such column" errors in logs
- [ ] Holdings table shows new columns (AP, SL, BE, TJ, Trail)
- [ ] Can edit trailing parameters
- [ ] Changes save successfully
- [ ] Target monitor works for holdings
- [ ] Settlement copies trailing parameters
- [ ] WebSocket updates work
- [ ] No performance degradation

## Files Changed

### Backend (6 files)
- `backend/models.py` - Added trailing columns to Holding
- `backend/routers/holdings.py` - Added trailing params to API
- `backend/services/target_monitor.py` - Monitor holdings
- `backend/services/smart_stream.py` - Subscribe to holdings
- `backend/scripts/settle_positions.py` - Copy trailing params
- `backend/scripts/add_trailing_to_holdings.py` - Migration script (NEW)

### Frontend (1 file)
- `frontend/src/components/HoldingsTable.jsx` - Display trailing columns

## Support

If you encounter issues:

1. Check logs: `pm2 logs trading-backend`
2. Verify migration: `sqlite3 backend/data/app.db "PRAGMA table_info(holdings);"`
3. Check database backup exists
4. Review error messages carefully
5. Rollback if necessary

## Summary

This update enables target monitoring for delivery holdings after settlement. The migration adds 6 columns to the holdings table and updates both backend and frontend code.

**Critical Steps**:
1. ✅ Backup database
2. ✅ Run migration script
3. ✅ Verify no errors in logs
4. ✅ Test in UI

**Estimated Downtime**: 2-5 minutes per server
