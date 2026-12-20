# backend/routers/ws.py
from __future__ import annotations

import asyncio
import json
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, Depends
from services.smart_stream import manager
from core.security import get_current_user_optional, get_current_user
from models import User

router = APIRouter()

@router.websocket("/ws/ltp")
async def ltp_socket(
    ws: WebSocket,
    token: str = Query(None)
):
    # If token provided, verify user
    user_id = None
    if token:
        # Verify token manually since WebSocket doesn't use standard auth
        from core.security import verify_token
        from db import get_db
        from models import User
        try:
            payload = verify_token(token)
            email = payload.get("sub")
            if email:
                # Get user from database
                db = next(get_db())
                try:
                    user = db.query(User).filter(User.email == email).first()
                finally:
                    db.close()
                if user:
                    user_id = user.id
                else:
                    print(f"WebSocket auth failed: User not found for email {email}")
                    await ws.close(code=403)
                    return
            else:
                print(f"WebSocket auth failed: No email in token")
                await ws.close(code=403)
                return
        except Exception as e:
            print(f"WebSocket auth failed: {e}")
            await ws.close(code=403)
            return

    await ws.accept()
    client_id = await manager.register_client(ws, user_id)
    
    # Auto-subscribe to user's positions, holdings, orders, and watchlist
    if user_id:
        try:
            from models import Position, Holding, Order, Watchlist, OrderStatus
            db = next(get_db())
            items = []
            try:
                # Get positions
                positions = db.query(Position).filter(Position.user_id == user_id, Position.net_quantity != 0).all()
                items.extend([{"token": str(p.instrument_token), "exch_seg": p.exch_seg} for p in positions])

                # Get holdings
                holdings = db.query(Holding).filter(Holding.user_id == user_id).all()
                items.extend([{"token": str(h.instrument_token), "exch_seg": h.exch_seg} for h in holdings])

                # Get pending orders
                orders = db.query(Order).filter(Order.user_id == user_id, Order.status == OrderStatus.pending).all()
                items.extend([{"token": str(o.instrument_token), "exch_seg": o.exch_seg} for o in orders])

                # Get watchlist (stored as JSON)
                watchlist = db.query(Watchlist).filter(Watchlist.user_id == user_id).first()
                if watchlist and watchlist.items:
                    try:
                        watchlist_items = json.loads(watchlist.items)
                        if isinstance(watchlist_items, list):
                            items.extend([
                                {"token": str(item.get("token")), "exch_seg": item.get("exch_seg", "NSE")}
                                for item in watchlist_items
                                if item.get("token")
                            ])
                    except (TypeError, ValueError, AttributeError):
                        pass
            finally:
                db.close()

            # Subscribe to all tokens after releasing the database session.
            if items:
                await manager.set_client_tokens(client_id, items)
        except Exception as e:
            print(f"Error auto-subscribing tokens: {e}")
    
    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except Exception:
                continue
            if isinstance(msg, dict) and msg.get("type") == "set":
                items = msg.get("items") or []
                await manager.set_client_tokens(client_id, items)
    except WebSocketDisconnect:
        pass
    finally:
        await manager.unregister_client(client_id)

@router.get("/symbols")
def search_symbol(
    q: str = Query(..., description="Search query"),
    kind: str | None = Query(None, description="e.g., equity"),
    exch: str | None = Query(None, description="e.g., NSE"),
    limit: int = Query(50, description="Limit results"),
    current_user: User = Depends(get_current_user)
):
    """
    Search for a symbol.
    """
    # TODO: Implement the symbol search logic using your desired data source.
    # For now, returning an empty list to match the expected API contract.
    print(f"Symbol search for '{q}' (kind: {kind}, exch: {exch}, limit: {limit})")
    
    # Placeholder response
    return []

@router.get("/ltp")
def get_ltp(
    exch_seg: str = Query(..., description="Exchange segment (NSE, NFO, BSE, BFO)"),
    token: str = Query(..., description="Instrument token")
):
    """
    Get current LTP for a token from the smart_stream cache.
    This is the same LTP data being sent to the frontend via WebSocket.
    """
    from services.smart_stream import TokenKey, EXCHANGE_TYPES
    
    # Map exch_seg to exchange type
    exch_type = EXCHANGE_TYPES.get(exch_seg.upper())
    if exch_type is None:
        return {"ok": False, "error": f"Invalid exchange segment: {exch_seg}"}
    
    # Look up LTP from cache
    token_key = TokenKey(exch_type, str(token))
    ltp_price = manager._last_ltp.get(token_key)
    
    if ltp_price is None:
        return {"ok": False, "error": f"LTP not available for {exch_seg}:{token}"}
    
    return {"ok": True, "ltp": ltp_price, "token": token, "exch_seg": exch_seg}

@router.post('/broadcast-order')
def broadcast_order_endpoint(body: dict):
    """Admin/test endpoint to broadcast an order event to connected clients.

    This is synchronous but schedules the broadcast on the manager loop if available.
    """
    try:
        loop = manager._loop
        if loop:
            asyncio.run_coroutine_threadsafe(manager.broadcast_order(body.get('order', body)), loop)
            return {"ok": True}
        else:
            return {"ok": False, "message": "Manager loop not attached"}
    except Exception as e:
        return {"ok": False, "message": str(e)}
