"""
Utility functions for formatting data payloads.
"""
from datetime import datetime
from typing import Dict, Any, Optional
from models import Order, Trade
from core.constants import product_display
from instruments import get_lotsize

def format_order_payload(order: Order) -> Dict[str, Any]:
    """Format order object for WebSocket broadcast."""
    lotsize = get_lotsize(order.instrument_token)

    return {
        "oid": order.oid,
        "user_id": order.user_id,
        "instrument_token": order.instrument_token,
        "symbol": order.symbol,
        "exch_seg": order.exch_seg,
        "instrumenttype": order.instrumenttype,
        "product_type": product_display(order.product_type),
        "order_type": order.order_type,
        "side": order.side,
        "quantity": order.quantity * lotsize if lotsize > 1 else order.quantity,
        "price": order.price,
        "status": order.status.value,
        "average_price": order.average_price,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "updated_at": order.updated_at.isoformat() if order.updated_at else None,
    }

def format_trade_payload(trade: Trade) -> Dict[str, Any]:
    """Format trade object for WebSocket broadcast."""
    lotsize = get_lotsize(trade.instrument_token)

    return {
        "id": trade.id,
        "user_id": trade.user_id,
        "order_id": trade.order_id,
        "instrument_token": trade.instrument_token,
        "symbol": trade.symbol,
        "exch_seg": trade.exch_seg,
        "instrumenttype": trade.instrumenttype,
        "product_type": product_display(trade.product_type),
        "quantity": trade.quantity * lotsize if lotsize > 1 else trade.quantity,
        "order_type": trade.order_type,
        "side": trade.side,
        "price": trade.price,
        "invested": trade.invested,
        "created_at": trade.created_at.isoformat() if trade.created_at else None,
    }

def format_ltp_key(exch_seg: str, token: str) -> str:
    """Format LTP key for consistent mapping."""
    return f"{exch_seg}:{token}"

def parse_ltp_key(ltp_key: str) -> tuple[str, str]:
    """Parse LTP key into exchange segment and token."""
    parts = ltp_key.split(":", 1)
    return parts[0], parts[1] if len(parts) > 1 else ""