from dataclasses import dataclass
from typing import Protocol

import numpy as np

from quantlab.engine.events import FillEvent, MarketEvent, OrderEvent


class ExecutionHandler(Protocol):
    """Swappable protocol for SimulatedExecutionHandler and AlpacaPaperExecutionHandler."""

    def execute_order(self, order: OrderEvent, market_bar: MarketEvent) -> FillEvent | None: ...


@dataclass(frozen=True)
class FrictionConfig:
    spread_bps: float = 2.0
    fixed_slip_bps: float = 1.0
    impact_coeff: float = 0.1
    maker_fee_bps: float = 0.0
    taker_fee_bps: float = 1.0
    latency_ms: int = 50


class SimulatedExecutionHandler:
    """Deterministic market friction model: half-spread + fixed/sqrt impact + fee tier + latency."""

    def __init__(self, config: FrictionConfig | None = None):
        self.config = config or FrictionConfig()

    def execute_order(self, order: OrderEvent, market_bar: MarketEvent) -> FillEvent:
        direction = 1.0 if order.side == "BUY" else -1.0
        signal_price = order.signal_price if order.signal_price > 0 else market_bar.close

        half_spread = signal_price * (self.config.spread_bps / 20_000.0)
        participation = order.qty / max(market_bar.volume, 1e-9)
        sqrt_impact_bps = self.config.impact_coeff * float(np.sqrt(participation)) * 10_000.0
        slip_per_share = signal_price * ((self.config.fixed_slip_bps + sqrt_impact_bps) / 10_000.0)

        fill_price = signal_price + direction * (half_spread + slip_per_share)
        spread_cost = half_spread * order.qty
        slippage_cost = slip_per_share * order.qty

        fee_bps = (
            self.config.maker_fee_bps
            if order.order_type == "LIMIT"
            else self.config.taker_fee_bps
        )
        commission_cost = abs(fill_price * order.qty) * (fee_bps / 10_000.0)
        fill_ts_utc = max(order.ts_utc, market_bar.ts_utc) + (self.config.latency_ms * 1_000_000)

        return FillEvent(
            strategy_id=order.strategy_id,
            symbol=order.symbol,
            side=order.side,
            qty=order.qty,
            signal_price=signal_price,
            fill_price=fill_price,
            spread_cost=spread_cost,
            slippage_cost=slippage_cost,
            commission_cost=commission_cost,
            ts_utc=fill_ts_utc,
        )