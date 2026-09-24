# Session Management Implementation

## Overview
Added 6-hour session timeout with automatic logout and manual logout functionality that resets all user settings to defaults.

## Backend Changes

### 1. Configuration (`backend/core/config.py`)
- Changed `ACCESS_TOKEN_EXPIRE_MINUTES` from 30 days (43200) to 6 hours (360)

### 2. User Model (`backend/models.py`)
- Added `last_activity` column to track user activity
- Added `session_token` column to store current session token

### 3. Security (`backend/core/security.py`)
- Enhanced `get_current_user()` to check session expiration (6 hours)
- Updates `last_activity` on each authenticated request
- Clears session data when expired
- Returns proper error message for expired sessions

### 4. Authentication (`backend/routers/auth.py`)
- Updated login/register to store session tokens and activity timestamps
- Added `/auth/logout` endpoint that:
  - Clears session data
  - Resets all user settings to defaults:
    - Deletes OrderFormData
    - Deletes AlgoConfig  
    - Resets TradingMode to manual
    - Clears Watchlist

### 5. Database Migration (`backend/migrate_session.py`)
- Adds new columns to existing users table
- Updates existing users with current timestamp

## Frontend Changes

### 1. App Component (`frontend/src/App.jsx`)
- Added session expiration checking every minute
- Stores login timestamp in localStorage
- Auto-logout after 6 hours
- Manual logout calls backend endpoint
- Shows session expired banner
- Handles 401 responses for auto-logout

### 2. Auth Client (`frontend/src/lib/AuthClient.js`)
- Added global logout handler
- Enhanced fetch with automatic 401 handling
- Centralized session management

## Features

### ✅ 6-Hour Session Timeout
- Tokens expire after 6 hours
- Backend validates session on each request
- Frontend checks session every minute
- Auto-logout when expired

### ✅ Manual Logout
- `/auth/logout` endpoint
- Resets all user data to defaults:
  - Form settings
  - Algo configuration
  - Trading mode (back to manual)
  - Watchlist (cleared)

### ✅ Session Validation
- Real-time activity tracking
- Automatic session cleanup
- Proper error messages
- 401 handling throughout app

### ✅ User Experience
- Session expired notifications
- Seamless auto-logout
- Settings reset on logout
- No data persistence between sessions

## Usage

### Manual Logout
```javascript
// Frontend
await fetch('/auth/logout', {
  method: 'POST',
  headers: { 'Authorization': `Bearer ${token}` }
});
```

### Session Check
- Automatic every minute on frontend
- Automatic on every backend request
- 6-hour timeout from last activity

## Testing

Run the test script:
```bash
python test_session.py
```

## Migration

Run the database migration:
```bash
cd backend
python migrate_session.py
```

## Security Benefits

1. **Limited Session Duration**: 6-hour maximum session life
2. **Activity Tracking**: Sessions expire based on inactivity
3. **Clean Logout**: All user data reset on logout
4. **Token Validation**: Real-time session validation
5. **Automatic Cleanup**: Expired sessions automatically cleared