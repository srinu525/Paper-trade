import os
import json
import time
import threading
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

# Angel One historical API rate limits (official): 3/s, 150/min, 5000/hour.
# Sustained rate must stay under 5000/hour -> 1.39/s average, so a 2s gap
# (~1800/hour) keeps every window comfortably inside its limit with headroom.
# The chart is the only consumer (the scanner uses NSE bhavcopy), so this
# throttle just paces per-symbol chart loads globally.
_hist_lock = threading.Lock()
_hist_last_request = 0.0
HISTORICAL_MIN_GAP = float(os.getenv("HISTORICAL_MIN_GAP", "2.0"))  # seconds between requests

# Rolling counters of every historical API attempt this process has made, so a
# 403 log line can show the real effective request rate (retries included).
_hist_calls_lock = threading.Lock()
_hist_call_times: list = []


def _record_hist_attempt():
    with _hist_calls_lock:
        _hist_call_times.append(time.monotonic())


def _hist_attempts_since(seconds: float) -> int:
    cutoff = time.monotonic() - seconds
    with _hist_calls_lock:
        while _hist_call_times and _hist_call_times[0] < cutoff:
            _hist_call_times.pop(0)
        return len(_hist_call_times)


def _throttle_hist_request():
    global _hist_last_request
    with _hist_lock:
        now = time.monotonic()
        gap = now - _hist_last_request
        if gap < HISTORICAL_MIN_GAP:
            time.sleep(HISTORICAL_MIN_GAP - gap)
        _hist_last_request = time.monotonic()


def _stretch_throttle_after_cooldown():
    """Push the throttle window forward by one gap.

    Called right after a rate-limit hit so that the post-cooldown retry and any
    concurrent requests queued behind it are spaced further apart instead of
    bursting again the moment the cooldown expires.
    """
    global _hist_last_request
    with _hist_lock:
        _hist_last_request = max(_hist_last_request, time.monotonic() + HISTORICAL_MIN_GAP)


class CandleRateLimitedError(RuntimeError):
    """Angel One is rate-limiting the historical API (403/429). Abort and wait."""


_rate_lock = threading.Lock()
_rate_limited_until = 0.0  # monotonic timestamp
_rate_hits = 0
_last_rate_hit = 0.0  # monotonic timestamp of the last rate-limit hit (for decay)

# Angel One keeps flagging the account for minutes after the first hit — forum
# reports show 403s persisting 2.5+ min even at 1 call/hour — so the base
# cooldown must outlast that server-side block or every retry lands inside it.
RATE_HIT_DECAY_SECONDS = float(os.getenv("RATE_HIT_DECAY_SECONDS", "300"))    # quiet this long -> reset escalation
RATE_COOLDOWN_BASE_SECONDS = float(os.getenv("RATE_COOLDOWN_BASE_SECONDS", "60"))
MAX_RATE_COOLDOWN = 300.0                                                     # 5 min hard cap


def _rate_wait_remaining() -> float:
    with _rate_lock:
        return max(0.0, _rate_limited_until - time.monotonic())


def _note_rate_limit():
    """Escalate the cooldown window with every recent rate-limit hit.

    Escalation decays over time: if the previous hit was long ago the counter
    restarts, so a single burst of instrument switches doesn't permanently wedge
    the cooldown at the maximum.
    """
    global _rate_limited_until, _rate_hits, _last_rate_hit
    with _rate_lock:
        now = time.monotonic()
        if _rate_hits > 0 and (now - _last_rate_hit) > RATE_HIT_DECAY_SECONDS:
            _rate_hits = 0
        _rate_hits += 1
        _last_rate_hit = now
        wait = min(MAX_RATE_COOLDOWN, RATE_COOLDOWN_BASE_SECONDS * (2 ** (_rate_hits - 1)))
        _rate_limited_until = now + wait


def _clear_rate_limit():
    """Reset the cooldown on success, but never *during* an active cooldown.

    This was the bug behind the "~29s" loop in the logs: every request that
    succeeded zeroed the escalation counter, so concurrent requests re-tripping
    the limit kept restarting at the base cooldown instead of doubling. We now
    keep the counter intact until the current cooldown has fully lapsed.
    """
    global _rate_hits, _rate_limited_until
    with _rate_lock:
        if _rate_limited_until > time.monotonic():
            return  # still cooling down; keep the escalation intact
        _rate_limited_until = 0.0
        _rate_hits = 0


def _wait_for_cooldown():
    """Block until any active rate-limit cooldown expires (no-op if none).

    We wake in small increments so the cooldown is re-checked; this keeps long
    waits responsive and lets queued chart requests proceed as soon as the
    broker allows the next call, instead of failing fast.
    """
    while True:
        remaining = _rate_wait_remaining()
        if remaining <= 0:
            return
        time.sleep(min(remaining, 0.5))


def _response_error(response) -> str:
    """Human-readable message for a non-200 response (body is often empty)."""
    body = response.text or ""
    if body.strip():
        try:
            payload = response.json()
            if isinstance(payload, dict):
                return (payload.get("message") or payload.get("error") or payload.get("description") or body[:300])
        except Exception:
            pass
        return body[:300]
    return f"HTTP {response.status_code} (empty body)"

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
        # If the broker is cooling us down, wait it out instead of failing the
        # request. Retries / instrument switches then resolve instead of
        # bouncing on "rate limited, try later" errors.
        _wait_for_cooldown()
        try:
            api = get_smart_api()
            headers = _api_headers(api)
            _throttle_hist_request()
            _record_hist_attempt()
            response = requests.post(
                HISTORICAL_CANDLE_URL,
                data=json.dumps(payload),
                headers=headers,
                timeout=timeout,
            )
        except requests.exceptions.RequestException as e:
            last_error = RuntimeError(f"network error: {e}")
            logger.warning(f"Candle fetch attempt {attempt + 1}/{retries} failed (network): {e}")
            time.sleep(0.5 * (attempt + 1))
            continue

        if response.status_code != 200:
            msg = _response_error(response)
            low = msg.lower()
            # 403 "exceeding access rate" / 429: note the cooldown, wait it out,
            # then retry rather than failing the request and forcing a manual Retry.
            if response.status_code == 429 or (
                response.status_code == 403 and ("exceeding access rate" in low or "rate" in low)
            ):
                _note_rate_limit()
                _stretch_throttle_after_cooldown()
                remaining = int(_rate_wait_remaining())
                logger.warning(
                    "Angel One rate limit hit (HTTP %s): %s; cooling down ~%ss. "
                    "This app's historical calls: %d in last 60s, %d in last 5min, %d in last hour "
                    "(docs allow 3/s, 150/min, 5000/hour per API key INCLUDING other apps on this key "
                    "e.g. other deployments, scripts, or the Angel mobile session).",
                    response.status_code, msg, remaining,
                    _hist_attempts_since(60), _hist_attempts_since(300), _hist_attempts_since(3600),
                )
                # A stale/invalidated token can surface as repeated 403s (e.g. after
                # another login with the same account). Force a fresh session once
                # we've been throttled a few times in a row.
                if _rate_hits >= 3:
                    logger.warning("Repeated rate-limit hits; refreshing Angel One session token")
                    try:
                        refresh_session()
                    except Exception:
                        pass
                last_error = CandleRateLimitedError(
                    f"Angel One historical API rate-limited: {msg}. "
                    f"Cooldown ~{remaining}s."
                )
                _wait_for_cooldown()
                continue
            last_error = RuntimeError(f"HTTP {response.status_code}: {msg}")
            logger.warning(f"Candle fetch attempt {attempt + 1}/{retries} failed (HTTP {response.status_code}): {msg}")
            if response.status_code == 401 and attempt == 0:
                logger.warning("Candle fetch unauthorized; refreshing session and retrying.")
                try:
                    refresh_session()
                except Exception:
                    pass
                time.sleep(1)
            else:
                time.sleep(0.5 * (attempt + 1))
            continue

        try:
            data = response.json()
        except ValueError:
            last_error = RuntimeError("empty/non-JSON response body")
            logger.warning(f"Candle fetch attempt {attempt + 1}/{retries} failed (bad JSON body)")
            time.sleep(0.5 * (attempt + 1))
            continue

        _clear_rate_limit()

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