import os
import json
import time
import pyotp
import requests
from fastapi import HTTPException
from SmartApi import SmartConnect
import logging

logger = logging.getLogger(__name__)

# Global SmartConnect instance
_smart_api = None
_session_refresh_count = 0
_max_refresh_attempts = 3

# Historical API endpoints (same ones SmartConnect uses)
HISTORICAL_CANDLE_URL = "https://apiconnect.angelone.in/rest/secure/angelbroking/historical/v1/getCandleData"
HISTORICAL_OI_URL = "https://apiconnect.angelone.in/rest/secure/angelbroking/historical/v1/getOIData"

def get_smart_api():
    """Get or create SmartConnect instance"""
    global _smart_api, _session_refresh_count
    if _smart_api is None:
        api_key = os.getenv("API_KEY")
        client_code = os.getenv("CLIENT_CODE")
        pwd = os.getenv("ANGEL_ONE_PIN") or os.getenv("PWD")
        totp_secret = os.getenv("TOTP_SECRET")
        
        if not all([api_key, client_code, pwd, totp_secret]):
            raise HTTPException(status_code=500, detail="Angel One API credentials not properly configured")
        
        try:
            _smart_api = SmartConnect(api_key=api_key)
            totp = pyotp.TOTP(totp_secret).now()
            data = _smart_api.generateSession(client_code, pwd, totp)
            
            if not data.get('status'):
                _smart_api = None # Reset on failure
                raise HTTPException(status_code=500, detail=f"Angel One login failed: {data.get('message')}")
            
            _session_refresh_count = 0  # Reset counter on successful login
            logger.info("Angel One session created successfully")
                
        except Exception as e:
            _smart_api = None # Reset on failure
            raise HTTPException(status_code=500, detail=f"Failed to initialize Angel One API: {str(e)}")
    
    return _smart_api

def refresh_session():
    """Refresh Angel One API session"""
    global _smart_api, _session_refresh_count
    
    if _session_refresh_count >= _max_refresh_attempts:
        logger.warning(f"Max refresh attempts ({_max_refresh_attempts}) reached. Resetting counter.")
        _session_refresh_count = 0
    
    _smart_api = None  # Force re-authentication
    _session_refresh_count += 1
    
    try:
        api = get_smart_api()
        logger.info(f"Angel One session refreshed successfully (attempt {_session_refresh_count})")
        return api
    except Exception as e:
        logger.error(f"Failed to refresh Angel One session: {e}")
        raise

def _api_headers(smart_api):
    """Build the standard Angel One request headers from the active session."""
    headers = smart_api.requestHeaders()
    if smart_api.access_token:
        headers["Authorization"] = f"Bearer {smart_api.access_token}"
    return headers

def fetch_candles(exchange, symboltoken, interval, fromdate, todate, retries=3, timeout=30):
    """Fetch historical candles directly from the Angel One Historical API.

    Uses a longer timeout than SmartConnect's 7s default and retries transient
    failures, which makes intermittent chart loads much rarer.
    """
    payload = {
        "exchange": exchange,
        "symboltoken": str(symboltoken),
        "interval": interval,
        "fromdate": fromdate,
        "todate": todate,
    }
    last_error = None
    for attempt in range(retries):
        try:
            api = get_smart_api()
            headers = _api_headers(api)
            response = requests.post(
                HISTORICAL_CANDLE_URL,
                data=json.dumps(payload),
                headers=headers,
                timeout=timeout,
            )
            data = response.json()
        except requests.exceptions.RequestException as e:
            last_error = e
            logger.warning(f"Candle fetch attempt {attempt + 1}/{retries} failed (network): {e}")
            time.sleep(1 * (attempt + 1))
            continue
        except ValueError:
            last_error = RuntimeError(f"Invalid JSON from Angel One (HTTP {response.status_code})")
            time.sleep(1 * (attempt + 1))
            continue

        if data.get("status") is False:
            msg = data.get("message") or "unknown error"
            # Expired/invalid session: force re-login and retry once
            if attempt == 0 and ("token" in msg.lower() or "unauthorized" in msg.lower()):
                logger.warning(f"Candle fetch session error: {msg}. Refreshing session and retrying.")
                try:
                    refresh_session()
                except Exception:
                    pass
                last_error = RuntimeError(f"Angel One error: {msg}")
                time.sleep(1)
                continue
            raise HTTPException(status_code=502, detail=f"Angel One API error: {msg}")

        return data

    raise HTTPException(status_code=502, detail=f"Failed to fetch candle data: {last_error}")