from __future__ import annotations

from enum import Enum
from pydantic import BaseModel, EmailStr

# ---- Auth ----
class RegisterBody(BaseModel):
    email: EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

# ---- Instruments ----
class Kind(str, Enum):
    equity = "equity"
    futures = "futures"
    options = "options"

class HealthResponse(BaseModel):
    ok: bool
    time: str
    csv: str
    exists: bool
    updated_at: str

# ---- Watchlist ----
class WatchlistBody(BaseModel):
    items: list[dict]

# ---- Orders ----
class OrderType(str, Enum):
    LIMIT = "LIMIT"
    MARKET = "MARKET"

class TransactionType(str, Enum):
    BUY = "BUY"
    SELL = "SELL"

class ProductType(str, Enum):
    CNC = "CNC"
    INTRADAY = "INTRADAY"
    MARGIN = "MARGIN"

class ExchangeSegment(str, Enum):
    NSE_EQ = "NSE_EQ"
    BSE_EQ = "BSE_EQ"
    NSE_FNO = "NSE_FNO"
    BSE_FNO = "BSE_FNO"

class Validity(str, Enum):
    DAY = "DAY"
    IOC = "IOC"

class PlaceOrderBody(BaseModel):
    security_id: str
    exchange_segment: ExchangeSegment
    transaction_type: TransactionType
    quantity: int
    order_type: OrderType
    product_type: ProductType
    price: float = 0
    trigger_price: float = 0
    disclosed_quantity: int = 0
    validity: Validity = Validity.DAY
    tag: str | None = None
class OrderResponse(BaseModel):
    order_id: str
    status: str
    message: str

class FormDataBody(BaseModel):
    order_form_type: str = "normal"
    order_type: str
    quantity: str
    price: str
    target_price: str = ""
    stop_loss_price: str = ""
    trailing_jump: str = "0"
    product_type: str
    validity: str

class FormDataResponse(BaseModel):
    order_form_type: str = "normal"
    order_type: str
    quantity: str
    price: str
    target_price: str = ""
    stop_loss_price: str = ""
    trailing_jump: str = "0"
    product_type: str
    validity: str

# ---- TradingView Webhook ----
class TradingViewWebhook(BaseModel):
    api_key: str
    action: str  # "BUY" or "SELL"
    symbol: str | None = None # Optional: symbol to trade, overrides saved preference
    quantity: int | None = None # Optional: quantity to trade
    exchange: str | None = None # Optional: exchange to trade on
    product_type: str | None = None # Optional: product type to trade on
    # All other data (quantity, price, etc.) comes from order form preferences of the user matching the API key

# ---- Algo Trading Config ----
class AlgoConfigBody(BaseModel):
    symbol: str
    exchange_segment: str
    order_type: str
    quantity: str
    price: str
    product_type: str
    validity: str

# ---- Super Orders ----
class PlaceSuperOrderBody(BaseModel):
    security_id: str
    exchange_segment: ExchangeSegment
    transaction_type: TransactionType
    quantity: int
    order_type: OrderType
    product_type: ProductType
    price: float
    target_price: float
    stop_loss_price: float
    trailing_jump: float = 0
    tag: str | None = None

# ---- Dhan Settings ----
class DhanSettingsBody(BaseModel):
    client_id: str
    access_token: str

class DhanSettingsResponse(BaseModel):
    client_id: str
    access_token: str
