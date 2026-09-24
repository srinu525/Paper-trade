# Webhook CSV Fallback Implementation

## Overview
Added fallback mechanism to search instruments in CSV file when token or symbol is not found in the database during webhook order placement.

## Changes Made

### 1. `backend/instruments.py`
- **Fixed**: Typo in `_load_df` function where `df["expiry_dt"] = pd.NaTf[...]` was corrected to `df["expiry_dt"] = pd.NaT`
- **Added**: New function `get_instrument_from_csv(token=None, symbol=None, csv_path="./instruments.csv")`
  - Searches for instruments by token or symbol in the CSV file
  - Returns instrument data as a dictionary if found
  - Returns None if not found or if CSV doesn't exist
  - Includes error handling and logging

### 2. `backend/routers/tradingview.py`
- **Added**: Import for `get_instrument_from_csv` function
- **Enhanced**: Instrument lookup logic with three-tier fallback:
  1. Search by token in database
  2. Search by symbol in database
  3. Search by token OR symbol in CSV file
- **Added**: Logging when falling back to CSV search
- **Added**: Creates temporary instrument object from CSV data when found
- **Improved**: Error message now indicates search was performed in both DB and CSV

## How It Works

When a webhook order is received:

1. **Primary**: Try to find instrument by token in database
2. **Secondary**: If not found, try to find by symbol in database  
3. **Fallback**: If still not found, search CSV file by token, then by symbol
4. **Success**: If found in CSV, create a temporary object with instrument data
5. **Failure**: If not found anywhere, return 404 with descriptive error

## Benefits

- **Resilience**: Orders won't fail if DB is out of sync with CSV
- **Flexibility**: Supports both token and symbol-based lookups
- **Minimal Impact**: Only adds overhead when instrument is not in DB
- **Logging**: Clear logs indicate when CSV fallback is used

## Usage

No changes required to webhook API. The fallback is automatic and transparent.

Example webhook payload remains the same:
```json
{
  "api_key": "your_api_key",
  "action": "BUY",
  "symbol": "RELIANCE-EQ"  // Can be token or symbol
}
```

## Testing

To test the fallback:
1. Ensure `instruments.csv` exists in backend directory
2. Send webhook with a symbol/token that's in CSV but not in DB
3. Check logs for "Instrument X not found in DB, searching CSV..."
4. Order should be placed successfully using CSV data
