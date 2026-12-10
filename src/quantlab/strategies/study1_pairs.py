from __future__ import annotations

from quantlab.engine.events import MarketEvent, OrderEvent, SignalEvent
from quantlab.engine.strategy import BaseStrategy
from quantlab.strategies.study1_pairs_math import (
    PairCalibration,
    PositionState,
    compute_spread_zscore,
    next_pairs_state,
)


class PairsTradingStrategy(BaseStrategy):
    """Study 1: Engle-Granger cointegration pairs strategy with frozen training calibration."""

    def __init__(
        self,
        calibration: PairCalibration,
        strategy_id: str = "pairs-coint-v1",
        entry_z: float = 2.0,
        exit_z: float = 0.5,
        stop_z: float = 4.0,
        gross_leverage: float = 1.0,
        expected_slip_bps: float = 2.5,
    ) -> None:
        try:
            super().__init__(strategy_id)  # type: ignore[call-arg]
        except TypeError:
            super().__init__()
        self.strategy_id = strategy_id
        self.calibration = calibration
        self.entry_z = entry_z
        self.exit_z = exit_z
        self.stop_z = stop_z
        self.gross_leverage = gross_leverage
        self.expected_slip_bps = expected_slip_bps

        self.latest_prices: dict[str, float] = {}
        self.latest_ts: dict[str, int] = {}
        self.state: PositionState = "FLAT"
        self.open_qty: dict[str, float] = {
            calibration.symbol_y: 0.0,
            calibration.symbol_x: 0.0,
        }

    def on_market_event(self, event: MarketEvent) -> None:
        if event.symbol in (self.calibration.symbol_y, self.calibration.symbol_x):
            self.latest_prices[event.symbol] = float(event.close)
            self.latest_ts[event.symbol] = int(event.ts_utc)

    def generate_signals(self, event: MarketEvent) -> list[SignalEvent]:
        if not self.calibration.is_tradeable:
            return []

        sym_y = self.calibration.symbol_y
        sym_x = self.calibration.symbol_x
        if sym_y not in self.latest_prices or sym_x not in self.latest_prices:
            return []

        # Evaluate only once per synchronized timestamp when symbol_y updates
        if event.symbol != sym_y:
            return []

        zscore = compute_spread_zscore(
            self.latest_prices[sym_y],
            self.latest_prices[sym_x],
            self.calibration,
        )
        new_state = next_pairs_state(
            current_state=self.state,
            zscore=zscore,
            entry_z=self.entry_z,
            exit_z=self.exit_z,
            stop_z=self.stop_z,
        )
        if new_state == self.state:
            return []

        self.state = new_state
        strength = round(min(abs(zscore) / max(self.entry_z, 1e-6), 3.0), 4)

        if new_state == "LONG_SPREAD":
            return [
                SignalEvent(self.strategy_id, sym_y, event.ts_utc, "LONG", strength),
                SignalEvent(self.strategy_id, sym_x, event.ts_utc, "SHORT", strength),
            ]
        if new_state == "SHORT_SPREAD":
            return [
                SignalEvent(self.strategy_id, sym_y, event.ts_utc, "SHORT", strength),
                SignalEvent(self.strategy_id, sym_x, event.ts_utc, "LONG", strength),
            ]
        return [
            SignalEvent(self.strategy_id, sym_y, event.ts_utc, "EXIT", 1.0),
            SignalEvent(self.strategy_id, sym_x, event.ts_utc, "EXIT", 1.0),
        ]

    def size_positions(self, signals: list[SignalEvent], equity_usd: float) -> list[OrderEvent]:
        if not signals or equity_usd <= 0.0:
            return []

        orders: list[OrderEvent] = []
        beta = abs(self.calibration.hedge_ratio)
        gross_budget = equity_usd * self.gross_leverage
        y_budget = gross_budget / (1.0 + beta)
        x_budget = gross_budget * beta / (1.0 + beta)

        for sig in signals:
            price = self.latest_prices.get(sig.symbol, 0.0)
            if price <= 0.0:
                continue

            current = self.open_qty.get(sig.symbol, 0.0)
            if sig.direction == "EXIT":
                if abs(current) <= 1e-9:
                    continue
                side = "SELL" if current > 0.0 else "BUY"
                qty = abs(current)
                self.open_qty[sig.symbol] = 0.0
            else:
                leg_budget = y_budget if sig.symbol == self.calibration.symbol_y else x_budget
                target = (leg_budget / price) * (1.0 if sig.direction == "LONG" else -1.0)
                delta = target - current
                if abs(delta) <= 1e-9:
                    continue
                side = "BUY" if delta > 0.0 else "SELL"
                qty = abs(delta)
                self.open_qty[sig.symbol] = target

            orders.append(
                OrderEvent(
                    strategy_id=self.strategy_id,
                    symbol=sig.symbol,
                    ts_utc=sig.ts_utc,
                    side=side,
                    qty=round(qty, 4),
                    order_type="MARKET",
                    signal_price=price,
                    expected_slip_bps=self.expected_slip_bps,
                )
            )

        return orders