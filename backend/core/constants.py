"""
Core constants and enums for the trading application.
"""

class OrderStatus:
    PENDING = "pending"
    COMPLETED = "completed"
    CANCELED = "canceled"
    PARTIAL = "partial"

class ExchangeTypes:
    NSE = 1
    NFO = 2
    BSE = 3
    BFO = 4

EXCHANGE_MAP = {
    "NSE": ExchangeTypes.NSE,
    "NFO": ExchangeTypes.NFO,
    "BSE": ExchangeTypes.BSE,
    "BFO": ExchangeTypes.BFO,
    # Handle variations with suffixes
    "NSE_EQ": ExchangeTypes.NSE,
    "BSE_EQ": ExchangeTypes.BSE,
    "NSE_FNO": ExchangeTypes.NFO,
    "BSE_FNO": ExchangeTypes.BFO,
}

EXCHANGE_REVERSE_MAP = {
    ExchangeTypes.NSE: "NSE",
    ExchangeTypes.NFO: "NFO",
    ExchangeTypes.BSE: "BSE",
    ExchangeTypes.BFO: "BFO"
}

def normalize_exchange(exch_seg: str) -> str:
    """Normalize exchange segment to base format (NSE, NFO, BSE, BFO).
    
    Handles variations like:
    - NSE_EQ -> NSE
    - BSE_EQ -> BSE
    - NSE_FNO -> NFO
    - BSE_FNO -> BFO
    
    Returns the normalized exchange or the original if already normalized.
    """
    if not exch_seg:
        return exch_seg
    
    normalized = exch_seg.upper()
    
    # If it's already in the map, return the reverse mapped value
    if normalized in EXCHANGE_MAP:
        exch_type = EXCHANGE_MAP[normalized]
        return EXCHANGE_REVERSE_MAP.get(exch_type, normalized)
    
    return normalized

class ProductTypes:
    CNC = "CNC"
    MIS = "MIS"
    NRML = "NRML"

# Treat these product types as delivery/settlement-eligible
DELIVERY_PRODUCT_TYPES = {ProductTypes.CNC, 'CARRYFORWARD', 'DELIVERY', ProductTypes.NRML, 'MARGIN'}

def is_delivery_product(product_type: str) -> bool:
    """Return True if the given product_type should be treated as delivery (settled to holdings).

    This centralizes the mapping so we can treat legacy or alternate values like
    'CARRYFORWARD' as delivery without scattering checks across the codebase.
    """
    if not product_type:
        return False
    try:
        return product_type.upper() in {p.upper() for p in DELIVERY_PRODUCT_TYPES}
    except Exception:
        return False

def product_display(product_type: str) -> str:
    """Return a canonical display string for a product type.

    Delivery-like product types (CNC, CARRYFORWARD, NRML, MARGIN, DELIVERY) are
    presented as 'DELIVERY' to the frontend for consistency.
    """
    if not product_type:
        return ""
    try:
        if is_delivery_product(product_type):
            return "DELIVERY"
        return str(product_type).upper()
    except Exception:
        return str(product_type)

class OrderSides:
    BUY = "BUY"
    SELL = "SELL"

class OrderTypes:
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    SL = "SL"
    SLM = "SLM"

# WebSocket message types
class WSMessageTypes:
    LTP = "ltp"
    ORDER = "order"
    TRADE = "trade"
    PORTFOLIO_UPDATE = "portfolio_update"

# SmartAPI constants
MODE_LTP = 1