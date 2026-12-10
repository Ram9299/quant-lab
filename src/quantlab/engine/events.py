from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class MarketEvent:
    symbol: str
    ts_utc: int
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True)
class SignalEvent:
    strategy_id: str
    symbol: str
    ts_utc: int
    direction: Literal["LONG", "SHORT", "FLAT"]
    strength: float = 1.0


@dataclass(frozen=True)
class OrderEvent:
    strategy_id: str
    symbol: str
    ts_utc: int
    side: Literal["BUY", "SELL"]
    qty: float
    order_type: Literal["MARKET", "LIMIT"] = "MARKET"
    signal_price: float = 0.0
    expected_slip_bps: float = 0.0


@dataclass(frozen=True)
class FillEvent:
    strategy_id: str
    symbol: str
    side: Literal["BUY", "SELL"]
    qty: float
    signal_price: float
    fill_price: float
    spread_cost: float
    slippage_cost: float
    commission_cost: float
    ts_utc: int