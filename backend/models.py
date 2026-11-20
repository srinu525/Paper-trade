from __future__ import annotations

from datetime import datetime
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, Enum as SQLAlchemyEnum, Index
from sqlalchemy import Float
from sqlalchemy.orm import relationship

from db import Base

class User(Base):
    __tablename__ = "users"
    __table_args__ = {'extend_existing': True}

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    api_key_hash = Column(String(255), unique=True, index=True, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_activity = Column(DateTime, default=datetime.utcnow, nullable=False)
    session_token = Column(String(500), nullable=True)

    orders = relationship("Order", back_populates="user")
    trades = relationship("Trade", back_populates="user")
    watchlist = relationship("Watchlist", back_populates="user", uselist=False)
    preferences = relationship("UserPreferences", back_populates="user")
    positions = relationship("Position", back_populates="user")
    holdings = relationship("Holding", back_populates="user")
    trading_mode = relationship("TradingMode", back_populates="user", uselist=False)

class TradingMode(Base):
    __tablename__ = "trading_modes"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True, unique=True)
    trading_mode = Column(String(10), nullable=False, default="manual")  # 'manual' or 'algo'
    user = relationship("User", back_populates="trading_mode")

class Watchlist(Base):
    __tablename__ = "watchlists"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    items = Column(Text, default="[]", nullable=False)  # JSON list of symbols
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="watchlist")

    __table_args__ = (
        UniqueConstraint("user_id", name="uniq_user_watchlist"),
    )

# DEPRECATED: Instrument model kept for backward compatibility only.
# All instrument lookups now use CSV via instruments.get_instrument() and instruments.get_lotsize()
class Instrument(Base):
    __tablename__ = "instruments"
    id = Column(Integer, primary_key=True)
    token = Column(String(50), unique=True, index=True, nullable=False)
    symbol = Column(String(100), index=True, nullable=False)
    name = Column(String(200), index=True, nullable=False)
    exch_seg = Column(String(10), index=True, nullable=False)
    instrumenttype = Column(String(20), index=True, nullable=False)
    expiry = Column(String(20), nullable=True)
    strike = Column(String(20), nullable=True)
    lotsize = Column(String(20), nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)

class UserPreferences(Base):
    __tablename__ = "user_preferences"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    key = Column(String(255), nullable=False)
    value = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="preferences")

import enum
class OrderStatus(enum.Enum):
    completed = "completed"
    partially_filled = "partially filled"
    canceled = "canceled"
    rejected = "rejected"
    pending = "pending"


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index('ix_order_user_status', 'user_id', 'status'),
    )
    
    oid = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    instrument_token = Column(String(50), nullable=False, index=True)
    symbol = Column(String(100), nullable=False)
    exch_seg = Column(String(10), nullable=False)
    instrumenttype = Column(String(20), nullable=False)
    product_type = Column(String(20), nullable=False)
    quantity = Column(Integer, nullable=False)
    # Persist order type (MARKET or LIMIT)
    order_type = Column(String(10), nullable=False)
    side = Column(String(10), nullable=False)  # BUY or SELL
    price = Column(Float, nullable=False)
    status = Column(SQLAlchemyEnum(OrderStatus, values_callable=lambda obj: [e.value for e in obj]), nullable=False, index=True)
    average_price = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="orders")
    trades = relationship("Trade", back_populates="order")

class Trade(Base):
    __tablename__ = "trades"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("orders.oid"), nullable=False, index=True)
    instrument_token = Column(String(50), nullable=False, index=True)
    symbol = Column(String(100), nullable=False)
    exch_seg = Column(String(10), nullable=False)
    instrumenttype = Column(String(20), nullable=False)
    product_type = Column(String(20), nullable=False)
    quantity = Column(Integer, nullable=False)
    order_type = Column(String(10), nullable=False)
    side = Column(String(10), nullable=False)  # BUY or SELL
    price = Column(Float, nullable=False)
    invested = Column(Float, nullable=False)  # quantity * price
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="trades")
    order = relationship("Order", back_populates="trades")

class Position(Base):
    __tablename__ = "positions"
    __table_args__ = (
        Index('ix_position_user_qty', 'user_id', 'net_quantity'),
        UniqueConstraint("user_id", "instrument_token", "product_type", name="uniq_user_instrument_product_position"),
    )
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    instrument_token = Column(String(50), nullable=False, index=True)
    symbol = Column(String(100), nullable=False)
    exch_seg = Column(String(10), nullable=False)
    instrumenttype = Column(String(20), nullable=False)
    product_type = Column(String(20), nullable=False)
    net_quantity = Column(Integer, nullable=False)  # Net quantity (positive for long, negative for short)
    avg_price = Column(Float, nullable=False)
    invested = Column(Float, nullable=False)  # net_quantity * avg_price
    unrealized_pnl = Column(Float, default=0.0, nullable=False)
    target = Column(Float, default=3.0, nullable=False)  # DEPRECATED: Old target field
    stop_loss = Column(Float, default=2.0, nullable=False)  # DEPRECATED: Old stop loss field
    activation_point = Column(Float, nullable=True)  # AP: Price points from entry to activate trailing
    stop_loss_points = Column(Float, nullable=True)  # SL: Stop loss in POINTS from entry (entry-SL for long, entry+SL for short)
    break_even_points = Column(Float, nullable=True)  # BE: Break even in POINTS from entry (entry+BE for long, entry-BE for short)
    trailing_jump = Column(Float, nullable=True)  # TJ: Points to trail by (null/0 = close at AP)
    trailing_high = Column(Float, nullable=True)  # Track highest price for trailing (internal)
    is_trailing_active = Column(Integer, default=0, nullable=False)  # 0 or 1, whether trailing is active
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="positions")

class Holding(Base):
    __tablename__ = "holdings"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    instrument_token = Column(String(50), nullable=False, index=True)
    symbol = Column(String(100), nullable=False)
    exch_seg = Column(String(10), nullable=False)
    instrumenttype = Column(String(20), nullable=False)
    product_type = Column(String(20), nullable=False)
    quantity = Column(Integer, nullable=False)
    avg_price = Column(Float, nullable=False)
    invested = Column(Float, nullable=False)  # quantity * avg_price
    current_value = Column(Float, nullable=False)
    realized_pnl = Column(Float, default=0.0, nullable=False)
    # Trailing stop-loss parameters (same as Position)
    activation_point = Column(Float, nullable=True)  # AP: Price points from entry to activate trailing
    stop_loss_points = Column(Float, nullable=True)  # SL: Stop loss in POINTS from entry
    break_even_points = Column(Float, nullable=True)  # BE: Break even in POINTS from entry
    trailing_jump = Column(Float, nullable=True)  # TJ: Points to trail by (null/0 = close at AP)
    trailing_high = Column(Float, nullable=True)  # Track highest price for trailing (internal)
    is_trailing_active = Column(Integer, default=0, nullable=False)  # 0 or 1, whether trailing is active
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="holdings")

    __table_args__ = (
        UniqueConstraint("user_id", "instrument_token", "product_type", name="uniq_user_instrument_product_holding"),
    )

class LTP(Base):
    __tablename__ = "ltp"
    __table_args__ = (
        Index('ix_ltp_token_exch', 'instrument_token', 'exch_seg'),
        UniqueConstraint("instrument_token", "exch_seg", name="uniq_instrument_exch_ltp"),
    )
    
    id = Column(Integer, primary_key=True, index=True)
    instrument_token = Column(String(50), nullable=False, index=True)
    exch_seg = Column(String(10), nullable=False)
    price = Column(Float, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

class OHLC(Base):
    __tablename__ = "ohlc"
    id = Column(Integer, primary_key=True, index=True)
    instrument_token = Column(String(50), nullable=False, index=True)
    exch_seg = Column(String(10), nullable=False)
    open_price = Column(Float, nullable=False)
    high_price = Column(Float, nullable=False)
    low_price = Column(Float, nullable=False)
    close_price = Column(Float, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("instrument_token", "exch_seg", name="uniq_instrument_exch_ohlc"),
    )

class DailyCandle(Base):
    __tablename__ = "daily_candles"
    __table_args__ = (
        UniqueConstraint("instrument_token", "trade_date", name="uniq_token_date_candle"),
        Index('ix_candle_token_date', 'instrument_token', 'trade_date'),
    )

    id = Column(Integer, primary_key=True, index=True)
    instrument_token = Column(String(50), nullable=False, index=True)
    exch_seg = Column(String(10), nullable=False)
    symbol = Column(String(100), nullable=False)
    name = Column(String(200), nullable=False, default="")
    trade_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD (IST)
    open_price = Column(Float, nullable=False)
    high_price = Column(Float, nullable=False)
    low_price = Column(Float, nullable=False)
    close_price = Column(Float, nullable=False)
    volume = Column(Float, nullable=False, default=0.0)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

class ScannerResult(Base):
    __tablename__ = "scanner_results"
    __table_args__ = (
        UniqueConstraint("trade_date", name="uniq_scanner_trade_date"),
    )

    id = Column(Integer, primary_key=True, index=True)
    trade_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD (IST)
    data = Column(Text, nullable=False)  # JSON list of scan rows
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

class BhavcopyLog(Base):
    __tablename__ = "bhavcopy_log"
    __table_args__ = (
        UniqueConstraint("trade_date", name="uniq_bhavcopy_trade_date"),
    )

    id = Column(Integer, primary_key=True, index=True)
    trade_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD
    row_count = Column(Integer, nullable=False, default=0)  # -1 = 0 rows confirmed / holiday
    ingested_at = Column(DateTime, default=datetime.utcnow, nullable=False)

class NseMarketSnapshot(Base):
    __tablename__ = "nse_market_snapshots"
    __table_args__ = (
        UniqueConstraint("data_type", "trade_date", name="uniq_nse_snapshot_type_date"),
    )

    id = Column(Integer, primary_key=True, index=True)
    data_type = Column(String(50), nullable=False, index=True)  # e.g. 52week_high
    trade_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD
    data = Column(Text, nullable=False)  # JSON list of rows
    fetched_at = Column(DateTime, default=datetime.utcnow, nullable=False)

class FundTransaction(Base):
    __tablename__ = "fund_transactions"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    transaction_type = Column(String(20), nullable=False)  # 'settlement', 'deposit', 'withdrawal'
    amount = Column(Float, nullable=False)  # Positive for credit, negative for debit
    description = Column(String(255), nullable=False)
    reference_id = Column(String(100), nullable=True)  # Position/Holding ID for settlements
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User")

class RealizedPnL(Base):
    __tablename__ = "realized_pnl"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    symbol = Column(String(100), nullable=False)
    exchange = Column(String(10), nullable=False)
    product = Column(String(20), nullable=False)
    quantity = Column(Integer, nullable=False)
    buy_avg = Column(Float, nullable=False)
    sell_avg = Column(Float, nullable=False)
    realized_pnl = Column(Float, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User")
