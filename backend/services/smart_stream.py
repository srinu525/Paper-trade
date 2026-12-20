# backend/services/smart_stream.py
from __future__ import annotations

import asyncio
import os
import threading
import time
import uuid
import socket
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, Set, Optional, List, Any
from datetime import datetime

from logzero import logger
from SmartApi.smartConnect import SmartConnect
from SmartApi.smartWebSocketV2 import SmartWebSocketV2
from starlette.websockets import WebSocketState
import pyotp

from db import SessionLocal
from models import LTP

# Map exch_seg -> exchangeType for SmartAPI
EXCHANGE_TYPES = {"NSE": 1, "NFO": 2, "BSE": 3, "BFO": 4}
MODE_LTP = 2  # SmartAPI quote mode includes LTP and previous close

# Heuristics that often indicate auth/session issues
_AUTH_HINTS = ("unauth", "forbidden", "jwt", "expired", "401", "session")


class _CompatSmartWebSocketV2(SmartWebSocketV2):
    """Adapt SmartAPI 1.5.x to websocket-client >=1.7 close callback signature.

    websocket-client calls ``on_close(ws, close_status_code, close_msg)`` while
    SmartAPI declares ``_on_close(self, wsapp)``, raising a TypeError that aborts
    the callback. Accept and forward the extra args here.
    """

    def _on_close(self, wsapp, close_status_code=None, close_msg=None):
        try:
            self.on_close(wsapp, close_status_code, close_msg)
        except TypeError:
            self.on_close(wsapp)


@dataclass(frozen=True)
class TokenKey:
    exch_type: int  # 1,2,3,4
    token: str      # SmartAPI symbol token as string


@dataclass
class ClientConn:
    websocket: Any  # starlette.websockets.WebSocket
    user_id: Optional[int] = None


class SmartStreamManager:
    """
    Maintains a single SmartWebSocketV2 to the broker and a fan-out WS to browsers.

    Browser contract:
      - Client connects to /ws/ltp (your FastAPI route) and sends:
            {"type":"set", "items":[{"exch_seg":"NSE","token":"3045"}, ...]}
      - We SUBSCRIBE new tokens on "set" adds.
      - We UNSUBSCRIBE tokens ONLY when explicitly removed in "set"
        AND when no other client still wants them.
      - We DO NOT unsubscribe on browser disconnect.
      - On broker WS reconnect, we subscribe everything that clients currently want.
    """

    def __init__(self):
        # Broker creds
        self.api_key: Optional[str] = None
        self.client_code: Optional[str] = None
        self.pwd: Optional[str] = None
        self.totp_secret: Optional[str] = None

        # Broker WS/session
        self._sws: Optional[SmartWebSocketV2] = None
        self._auth_token: Optional[str] = None
        self._feed_token: Optional[str] = None
        self._connected: bool = False

        # App event loop (to schedule coroutines from broker thread)
        self._loop: Optional[asyncio.AbstractEventLoop] = None

        # Connection thread lifecycle
        self._conn_thread: Optional[threading.Thread] = None
        self._stop_flag = threading.Event()

        # Browser clients & their token sets
        self._clients: Dict[str, ClientConn] = {}
        self._client_tokens: Dict[str, Set[TokenKey]] = defaultdict(set)

        # Desired (refcounted) & actually-subscribed sets
        self._wanted_counts: Dict[TokenKey, int] = defaultdict(int)
        self._subscribed: Set[TokenKey] = set()

        # Last known LTP cache for quick warm-up on new client tokens
        self._last_ltp: Dict[TokenKey, float] = {}
        self._last_close: Dict[TokenKey, float] = {}

        # LTP write batching to reduce database load
        self._ltp_write_queue: Dict[TokenKey, float] = {}
        self._last_db_write_time: float = time.time()
        self._db_write_interval: float = 5.0  # Write to DB every 5 seconds

        # Thread safety
        self._lock = threading.RLock()

    # ---------- Configuration ----------
    def configure(self, *, api_key: str, client_code: str, pwd: str, totp_secret: str):
        self.api_key = api_key
        self.client_code = client_code
        self.pwd = pwd
        self.totp_secret = totp_secret

    def attach_loop(self, loop: asyncio.AbstractEventLoop):
        self._loop = loop

    # ---------- Lifecycle ----------
    def start(self):
        """Start/ensure broker WS connection in background."""
        if self._conn_thread and self._conn_thread.is_alive():
            return
        self._stop_flag.clear()
        self._conn_thread = threading.Thread(
            target=self._run_conn_loop, name="SmartWSV2", daemon=True
        )
        self._conn_thread.start()

    def stop(self):
        self._stop_flag.set()
        try:
            if self._sws:
                self._sws.close_connection()
        except Exception:
            pass

    def _run_conn_loop(self):
        backoff = 2
        while not self._stop_flag.is_set():
            # If network appears down, wait with backoff before attempting login.
            if not self._network_available():
                logger.info("[SmartStream] network unavailable, waiting to retry...")
                time.sleep(backoff)
                backoff = min(backoff * 2, 60)
                continue

            try:
                self._login_and_connect()
                # Reset backoff after a successful login/connect attempt
                backoff = 2

                # Give the SDK a short window to call on_open. If it doesn't
                # we'll proactively close and retry with backoff to avoid a
                # tight reconnect loop that spins without waiting.
                wait_start = time.time()
                waited = False
                while time.time() - wait_start < 10 and not self._stop_flag.is_set():
                    if self._connected:
                        break
                    time.sleep(0.5)
                    waited = True

                if not self._connected:
                    logger.info("[SmartStream] initial connect timeout; forcing reconnect")
                    try:
                        if self._sws:
                            self._sws.close_connection()
                    except Exception:
                        pass
                    with self._lock:
                        self._connected = False

                # Keep thread alive; SDK manages its own loop & reconnects
                while not self._stop_flag.is_set():
                    # Check if connection is still alive
                    if not self._connected:
                        logger.info("[SmartStream] connection lost, reconnecting...")
                        break
                    time.sleep(0.5)
                if self._stop_flag.is_set():
                    break
            except Exception as e:
                logger.exception(f"[SmartStream] connect error: {e}")
                time.sleep(backoff)
                backoff = min(backoff * 2, 60)

    def _login_and_connect(self):
        if not all([self.api_key, self.client_code, self.pwd, self.totp_secret]):
            raise RuntimeError("SmartStreamManager not configured with credentials")

        logger.info("[SmartStream] logging in…")
        smart_api = SmartConnect(self.api_key)
        totp = pyotp.TOTP(self.totp_secret).now()
        session_data = smart_api.generateSession(self.client_code, self.pwd, totp)
        if not session_data or not session_data.get("status"):
            raise RuntimeError(f"Login failed: {session_data!r}")

        self._auth_token = session_data["data"]["jwtToken"]
        self._feed_token = smart_api.getfeedToken()
        logger.info("[SmartStream] login ok. connecting websocket…")

        sws = _CompatSmartWebSocketV2(self._auth_token, self.api_key, self.client_code, self._feed_token)
        self._sws = sws

        # ----- Callbacks -----
        def on_open(wsapp):
            logger.info("[SmartStream] ws opened")
            with self._lock:
                self._connected = True
                # Re-subscribe everything clients currently want (counts > 0)
                groups: Dict[int, List[str]] = defaultdict(list)
                for tk, cnt in self._wanted_counts.items():
                    if cnt > 0:
                        groups[tk.exch_type].append(tk.token)
                        logger.info(f"[SmartStream] Will re-subscribe to {tk.exch_type}:{tk.token}")

            for exch_type, tokens in groups.items():
                logger.info(f"[SmartStream] Re-subscribing to {len(tokens)} tokens on exchange {exch_type}")
                self._safe_subscribe(sws, exch_type, tokens)

        def on_data(wsapp, message):
            try:
                data = message  # SDK v2 yields a dict
                exch_type = data.get("exchange_type")
                token = str(data.get("token", "") or "")
                raw = data.get("last_traded_price", data.get("ltp"))

                if exch_type is None or not token or raw is None:
                    return

                # Many feeds are in paise; attempt scale if numeric
                try:
                    price = float(raw) / 100.0
                except Exception:
                    price = float(raw)

                close_price = None
                raw_close = data.get("closed_price")
                if raw_close is not None:
                    try:
                        close_value = float(raw_close) / 100.0
                        if close_value > 0:
                            close_price = close_value
                    except (TypeError, ValueError):
                        pass

                tk = TokenKey(int(exch_type), token)
                with self._lock:
                    self._last_ltp[tk] = price
                    if close_price is not None:
                        self._last_close[tk] = close_price
                    # Queue for batch write instead of immediate write
                    self._ltp_write_queue[tk] = price
                    loop = self._loop

                # Batch write to database every N seconds
                current_time = time.time()
                if current_time - self._last_db_write_time >= self._db_write_interval:
                    self._flush_ltp_to_db()
                    self._last_db_write_time = current_time

                if loop and not loop.is_closed():
                    try:
                        asyncio.run_coroutine_threadsafe(self._broadcast_tick(tk, price, close_price), loop)
                        # Trigger event-driven order processing
                        from services.order_updater import order_processor
                        asyncio.run_coroutine_threadsafe(
                            order_processor.process_order_on_ltp_update(tk, price), loop
                        )
                        # Trigger target monitoring
                        from services.target_monitor import check_target_on_ltp_update
                        asyncio.run_coroutine_threadsafe(
                            check_target_on_ltp_update(tk, price), loop
                        )
                    except RuntimeError as e:
                        if "Event loop is closed" in str(e):
                            logger.warning("[SmartStream] Event loop closed, skipping broadcast")
                        else:
                            raise
            except Exception as e:
                logger.error(f"[SmartStream] on_data error: {e}")

        def on_error(wsapp, error):
            msg = str(error).lower()
            logger.error(f"[SmartStream] ws error: {error}")
            # Nudge a reconnect on likely auth failures
            if any(h in msg for h in _AUTH_HINTS):
                try:
                    sws.close_connection()
                except Exception:
                    pass

        def on_close(wsapp, close_status_code=None, close_msg=None):
            logger.info(f"[SmartStream] ws closed: {close_status_code} {close_msg}")
            with self._lock:
                self._connected = False
                # Clear subscribed tokens so the next on_open will re-subscribe
                self._subscribed.clear()

        sws.on_open = on_open
        sws.on_data = on_data
        sws.on_error = on_error
        sws.on_close = on_close

        # Connect (non-blocking thread inside SDK)
        sws.connect()

    def _network_available(self, host: str = "8.8.8.8", port: int = 53, timeout: float = 2.0) -> bool:
        """Quick check for general network availability (does not guarantee broker reachability).

        Tries to open a short-lived socket to a well-known public DNS server.
        """
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except Exception:
            return False

    def _flush_ltp_to_db(self):
        """Batch write queued LTP updates to database"""
        if not self._ltp_write_queue:
            return
        
        db = None
        try:
            db = SessionLocal()
            exch_map = {1: "NSE", 2: "NFO", 3: "BSE", 4: "BFO"}
            
            with self._lock:
                queue_copy = self._ltp_write_queue.copy()
                self._ltp_write_queue.clear()
            
            # Batch update all LTP records
            updates_count = 0
            for tk, price in queue_copy.items():
                exch_seg = exch_map.get(tk.exch_type)
                if not exch_seg:
                    continue
                
                try:
                    ltp_record = db.query(LTP).filter(
                        LTP.instrument_token == tk.token,
                        LTP.exch_seg == exch_seg
                    ).first()
                    
                    if ltp_record:
                        ltp_record.price = price
                        ltp_record.updated_at = datetime.utcnow()
                    else:
                        ltp_record = LTP(
                            instrument_token=tk.token,
                            exch_seg=exch_seg,
                            price=price,
                            updated_at=datetime.utcnow()
                        )
                        db.add(ltp_record)
                    updates_count += 1
                except Exception as e:
                    if "UNIQUE constraint failed" not in str(e):
                        logger.error(f"[SmartStream] Error updating LTP for {tk}: {e}")
            
            if updates_count > 0:
                db.commit()
                logger.debug(f"[SmartStream] Flushed {updates_count} LTP updates to database")
        except Exception as e:
            if "database is locked" not in str(e):
                logger.error(f"[SmartStream] Error flushing LTP to database: {e}")
            if db:
                try:
                    db.rollback()
                except:
                    pass
        finally:
            if db:
                try:
                    db.close()
                except Exception as e:
                    logger.error(f"[SmartStream] Error closing DB session: {e}")

    # ---------- Subscribe helpers ----------
    def _safe_subscribe(self, sws: SmartWebSocketV2, exch_type: int, tokens: List[str]):
        if not tokens:
            return
        token_list = [{"exchangeType": exch_type, "tokens": tokens}]
        try:
            sws.subscribe("watchlist", MODE_LTP, token_list)
            with self._lock:
                for t in tokens:
                    self._subscribed.add(TokenKey(exch_type, t))
            logger.info(f"[SmartStream] subscribe exch={exch_type} tokens={tokens}")
        except Exception as e:
            msg = str(e).lower()
            logger.error(f"[SmartStream] subscribe error: {e}")
            # If the underlying connection is already closed, force-close the
            # SDK and mark disconnected so the outer loop will attempt reconnect.
            if "closed" in msg or "connection is already closed" in msg:
                try:
                    sws.close_connection()
                except Exception:
                    pass
                with self._lock:
                    self._connected = False
                logger.info("[SmartStream] detected closed connection during subscribe; forcing reconnect")

    def _safe_unsubscribe(self, sws: SmartWebSocketV2, exch_type: int, tokens: List[str]):
        if not tokens:
            return
        token_list = [{"exchangeType": exch_type, "tokens": tokens}]
        try:
            # SDK v2 has unsubscribe; if missing in your build, swap to subscribe(action=0)
            sws.unsubscribe("watchlist", MODE_LTP, token_list)
            with self._lock:
                for t in tokens:
                    self._subscribed.discard(TokenKey(exch_type, t))
            logger.info(f"[SmartStream] unsubscribe exch={exch_type} tokens={tokens}")
        except Exception as e:
            logger.error(f"[SmartStream] unsubscribe error: {e}")

    # ---------- Browser client management ----------
    async def register_client(self, websocket, user_id: Optional[int] = None) -> str:
        client_id = uuid.uuid4().hex
        with self._lock:
            self._clients[client_id] = ClientConn(websocket, user_id)
        return client_id

    async def unregister_client(self, client_id: str):
        # IMPORTANT: Do NOT unsubscribe on disconnect.
        with self._lock:
            # Drop this client's tokens from the per-client map
            prev = self._client_tokens.pop(client_id, set())
            conn = self._clients.pop(client_id, None)

            # Decrement desired counts, but do not call broker here
            for tk in prev:
                self._wanted_counts[tk] = max(0, self._wanted_counts.get(tk, 0) - 1)
                if self._wanted_counts[tk] == 0:
                    del self._wanted_counts[tk]

    async def subscribe_position_tokens(self):
        """
        Subscribe to tokens for all positions AND holdings with trailing parameters.
        This ensures target monitoring works even when frontend is closed.
        Called on startup and periodically.
        """
        from models import Position, Holding
        from core.constants import EXCHANGE_MAP
        
        db = None
        try:
            db = SessionLocal()
            # Get all positions with trailing parameters
            positions = db.query(Position).filter(
                Position.net_quantity != 0,
                ((Position.activation_point != None) | (Position.stop_loss_points != None))
            ).all()
            
            # Get all holdings with trailing parameters
            holdings = db.query(Holding).filter(
                Holding.quantity > 0,
                ((Holding.activation_point != None) | (Holding.stop_loss_points != None))
            ).all()
            
            if not positions and not holdings:
                logger.debug("[SmartStream] No positions or holdings with trailing parameters found")
                return
            
            # Build set of tokens to subscribe
            tokens_to_subscribe: Dict[int, Set[str]] = defaultdict(set)
            
            for pos in positions:
                exch_seg_upper = pos.exch_seg.upper()
                exch_type = EXCHANGE_MAP.get(exch_seg_upper)
                if exch_type:
                    tokens_to_subscribe[exch_type].add(pos.instrument_token)
            
            for holding in holdings:
                exch_seg_upper = holding.exch_seg.upper()
                exch_type = EXCHANGE_MAP.get(exch_seg_upper)
                if exch_type:
                    tokens_to_subscribe[exch_type].add(holding.instrument_token)
            
            # Subscribe to these tokens with a special "system" client
            system_client_id = "_system_positions_"
            want: Set[TokenKey] = set()
            for exch_type, tokens in tokens_to_subscribe.items():
                for token in tokens:
                    want.add(TokenKey(exch_type, token))
            
            with self._lock:
                old = self._client_tokens.get(system_client_id, set())
                add = [tk for tk in want if tk not in old]
                rmv = [tk for tk in old if tk not in want]
                
                # Save system client tokens
                self._client_tokens[system_client_id] = want
                
                # Update desired refcounts
                for tk in add:
                    self._wanted_counts[tk] = self._wanted_counts.get(tk, 0) + 1
                for tk in rmv:
                    cnt = self._wanted_counts.get(tk, 0)
                    if cnt > 1:
                        self._wanted_counts[tk] = cnt - 1
                    elif cnt == 1:
                        del self._wanted_counts[tk]
                
                # Compute broker actions
                to_sub_map: Dict[int, List[str]] = defaultdict(list)
                to_unsub_map: Dict[int, List[str]] = defaultdict(list)
                
                for tk in add:
                    if tk not in self._subscribed:
                        to_sub_map[tk.exch_type].append(tk.token)
                
                for tk in rmv:
                    if self._wanted_counts.get(tk, 0) == 0 and tk in self._subscribed:
                        to_unsub_map[tk.exch_type].append(tk.token)
                
                sws = self._sws
            
            # Execute subscriptions outside lock
            if sws:
                for exch_type, tokens in to_sub_map.items():
                    if tokens:
                        self._safe_subscribe(sws, exch_type, tokens)
                        logger.info(f"[SmartStream] Subscribed to {len(tokens)} position tokens on exchange {exch_type}")
                
                for exch_type, tokens in to_unsub_map.items():
                    if tokens:
                        self._safe_unsubscribe(sws, exch_type, tokens)
            
            # Push cached LTP to system client
            await self._push_cached(system_client_id, want)
            
        except Exception as e:
            logger.error(f"[SmartStream] Error subscribing position tokens: {e}")
        finally:
            if db:
                try:
                    db.close()
                except Exception as e:
                    logger.error(f"[SmartStream] Error closing DB session: {e}")

    async def set_client_tokens(self, client_id: str, items: List[dict]):
        """
        items: [{exch_seg: "NSE"|..., token: "3045"}]
        - Subscribe NEW tokens; unsubscribe only when global refcount hits zero.
        """
        want: Set[TokenKey] = set()
        for it in items or []:
            exch_seg = str(it.get("exch_seg", "")).upper()
            token = str(it.get("token", "")).strip()
            if not exch_seg or not token:
                continue
            exch_type = EXCHANGE_TYPES.get(exch_seg)
            if not exch_type:
                continue
            want.add(TokenKey(exch_type, token))

        with self._lock:
            old = self._client_tokens.get(client_id, set())

            add = [tk for tk in want if tk not in old]
            rmv = [tk for tk in old if tk not in want]

            # Save per-client set
            self._client_tokens[client_id] = want

            # Update desired refcounts
            for tk in add:
                self._wanted_counts[tk] = self._wanted_counts.get(tk, 0) + 1
            for tk in rmv:
                cnt = self._wanted_counts.get(tk, 0)
                if cnt > 1:
                    self._wanted_counts[tk] = cnt - 1
                elif cnt == 1:
                    del self._wanted_counts[tk]

            # Compute broker actions relative to what we believe is subscribed
            to_sub: Dict[int, List[str]] = defaultdict(list)
            to_unsub: Dict[int, List[str]] = defaultdict(list)

            for tk in add:
                # Subscribe only if newly desired (count>0) and not already subscribed
                if self._wanted_counts.get(tk, 0) > 0 and tk not in self._subscribed:
                    to_sub[tk.exch_type].append(tk.token)

            for tk in rmv:
                # Unsubscribe only when refcount hit zero AND we believe it's subscribed
                if self._wanted_counts.get(tk, 0) == 0 and tk in self._subscribed:
                    to_unsub[tk.exch_type].append(tk.token)

            sws = self._sws
            connected = self._connected

        # Perform broker calls only if connected
        if sws and connected:
            for exch_type, tokens in to_sub.items():
                self._safe_subscribe(sws, exch_type, tokens)
            for exch_type, tokens in to_unsub.items():
                self._safe_unsubscribe(sws, exch_type, tokens)

        # Send cached LTPs for requested tokens to this client
        await self._push_cached(client_id, want)

    # ---------- Fan-out ----------
    def _socket_alive(self, conn: ClientConn) -> bool:
        """True when the Starlette WebSocket is still in a connected state."""
        try:
            return conn.websocket.client_state == WebSocketState.CONNECTED
        except Exception:
            return False

    async def _push_cached(self, client_id: str, keys: Set[TokenKey]):
        conn = self._clients.get(client_id)
        if not conn:
            return
        if not self._socket_alive(conn):
            await self.unregister_client(client_id)
            return
        out = []
        with self._lock:
            for tk in keys:
                if tk in self._last_ltp:
                    out.append({
                        "type": "ltp",
                        "token": tk.token,
                        "exchange_type": tk.exch_type,
                        "ltp": self._last_ltp[tk],
                        "previous_close": self._last_close.get(tk),
                    })
        if not out:
            return
        for msg in out:
            try:
                await conn.websocket.send_json(msg)
            except Exception:
                await self.unregister_client(client_id)
                return

    async def _broadcast_tick(self, tk: TokenKey, price: float, close_price: Optional[float] = None):
        msg = {
            "type": "ltp",
            "token": tk.token,
            "exchange_type": tk.exch_type,
            "ltp": price,
            "previous_close": close_price if close_price is not None else self._last_close.get(tk),
        }
        dead: List[str] = []
        for cid, conn in list(self._clients.items()):
            subs = self._client_tokens.get(cid, set())
            if tk in subs:
                if not self._socket_alive(conn):
                    dead.append(cid)
                    continue
                try:
                    await conn.websocket.send_json(msg)
                except Exception:
                    dead.append(cid)
        # cleanup any dead sockets (no broker unsubs here)
        for cid in dead:
            await self.unregister_client(cid)

    async def broadcast_order(self, order: dict):
        """Broadcast an order event to connected clients belonging to the order's user.

        Message format: { type: 'order', order: {...} }
        If order does not contain user_id, broadcast to all clients.
        """
        msg = {"type": "order", "order": order}
        dead: List[str] = []
        for cid, conn in list(self._clients.items()):
            if not self._socket_alive(conn):
                dead.append(cid)
                continue
            try:
                # Send only to clients for the same user, or to all if no user_id provided
                if order.get("user_id") is None or conn.user_id is None or conn.user_id == order.get("user_id"):
                    await conn.websocket.send_json(msg)
            except Exception:
                dead.append(cid)
        for cid in dead:
            await self.unregister_client(cid)

    async def broadcast_portfolio_update(self, user_id: int):
        """Broadcast portfolio update to specific user"""
        logger.info(f"[SmartStream] Broadcasting portfolio update to user {user_id}")
        msg = {"type": "portfolio_update", "user_id": user_id}
        dead: List[str] = []
        sent_count = 0
        for cid, conn in list(self._clients.items()):
            if not self._socket_alive(conn):
                dead.append(cid)
                continue
            try:
                if conn.user_id == user_id:
                    await conn.websocket.send_json(msg)
                    sent_count += 1
                    logger.info(f"[SmartStream] Sent portfolio update to client {cid}")
            except Exception as e:
                logger.error(f"[SmartStream] Failed to send to client {cid}: {e}")
                dead.append(cid)
        logger.info(f"[SmartStream] Portfolio update sent to {sent_count} clients for user {user_id}")
        for cid in dead:
            await self.unregister_client(cid)

    async def broadcast_trade(self, trade: dict):
        """Broadcast a trade event to connected clients belonging to the trade's user.

        Message format: { type: 'trade', trade: {...} }
        If trade does not contain user_id, broadcast to all clients.
        """
        logger.info(f"[SmartStream] Broadcasting trade: {trade}")
        msg = {"type": "trade", "trade": trade}
        dead: List[str] = []
        for cid, conn in list(self._clients.items()):
            if not self._socket_alive(conn):
                dead.append(cid)
                continue
            try:
                # Send only to clients for the same user, or to all if no user_id provided
                if trade.get("user_id") is None or conn.user_id is None or conn.user_id == trade.get("user_id"):
                    logger.info(f"[SmartStream] Sending trade to client {cid} (user {conn.user_id})")
                    await conn.websocket.send_json(msg)
            except Exception:
                dead.append(cid)
        for cid in dead:
            await self.unregister_client(cid)
    
    async def broadcast_progress(self, progress_data: dict):
        """Broadcast progress updates to all connected clients."""
        dead: List[str] = []
        for cid, conn in list(self._clients.items()):
            if not self._socket_alive(conn):
                dead.append(cid)
                continue
            try:
                await conn.websocket.send_json(progress_data)
            except Exception:
                dead.append(cid)
        for cid in dead:
            await self.unregister_client(cid)

    def force_reconnect(self):
        """Force reconnection by closing current connection"""
        logger.info("[SmartStream] forcing reconnection...")
        try:
            if self._sws:
                self._sws.close_connection()
        except Exception as e:
            logger.error(f"[SmartStream] error closing connection: {e}")
        with self._lock:
            self._connected = False
            # Don't clear subscribed tokens - let on_open handle re-subscription
            logger.info(f"[SmartStream] Current wanted tokens: {len(self._wanted_counts)}")
            for tk, cnt in self._wanted_counts.items():
                logger.info(f"[SmartStream] Token {tk.exch_type}:{tk.token} wanted by {cnt} clients")

    # -------------- Diagnostics --------------
    def snapshot(self) -> dict:
        with self._lock:
            return {
                "connected": self._connected,
                "clients": len(self._clients),
                "wanted": {f"{tk.exch_type}:{tk.token}": cnt for tk, cnt in self._wanted_counts.items()},
                "subscribed": [f"{tk.exch_type}:{tk.token}" for tk in sorted(self._subscribed, key=lambda x: (x.exch_type, x.token))],
                "cache_size": len(self._last_ltp),
            }


# -------------- Singleton + bootstrap --------------
manager = SmartStreamManager()

def configure_and_start(loop: asyncio.AbstractEventLoop):
    """
    Call from FastAPI startup event:
        loop = asyncio.get_running_loop()
        configure_and_start(loop)

    Credentials are read from environment variables (adjust to your env):
        API_KEY, CLIENT_CODE, ANGEL_ONE_PIN (or PWD), TOTP_SECRET

    Note: PWD is a system variable, so we prioritize ANGEL_ONE_PIN
    """
    # Read from .env - prioritize ANGEL_ONE_PIN to avoid PWD system variable conflict
    from dotenv import load_dotenv
    load_dotenv()
    
    manager.configure(
        api_key=os.getenv("API_KEY", os.getenv("ANGEL_ONE_API_KEY", "")),
        client_code=os.getenv("CLIENT_CODE", os.getenv("ANGEL_ONE_CLIENT_CODE", "")),
        pwd=os.getenv("ANGEL_ONE_PIN", os.getenv("ANGEL_ONE_PASSWORD", "")),
        totp_secret=os.getenv("TOTP_SECRET", os.getenv("ANGEL_ONE_TOTP_TOKEN", "")),
    )
    manager.attach_loop(loop)
    manager.start()
