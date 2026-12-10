from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from arch import arch_model
from statsmodels.tsa.regime_switching.markov_regression import MarkovRegression

from quantlab.engine.events import MarketEvent, OrderEvent, SignalEvent
from quantlab.engine.strategy import BaseStrategy

VolModelType = Literal["garch", "hmm"]
TRADING_DAYS = 252


@dataclass(frozen=True)
class VolRegimeEstimate:
    annualized_vol: float
    high_vol_prob: float
    target_leverage: float
    model_used: Literal["garch_11", "markov_2state", "ewma_fallback"]


def compute_ewma_vol(returns: np.ndarray, span: int = 20, floor: float = 0.05) -> float:
    """Deterministic EWMA annualized volatility fallback."""
    r = np.asarray(returns, dtype=np.float64)
    if r.size < 2:
        return max(0.15, floor)
    alpha = 2.0 / (span + 1.0)
    var = float(np.var(r[: min(span, r.size)], ddof=1)) if r.size > 2 else float(r[0] ** 2)
    for val in r:
        var = alpha * float(val * val) + (1.0 - alpha) * var
    return max(float(np.sqrt(max(var, 0.0) * TRADING_DAYS)), floor)


def estimate_garch_vol(
    returns: np.ndarray,
    target_annual_vol: float = 0.12,
    max_leverage: float = 1.5,
    ewma_span: int = 20,
) -> VolRegimeEstimate:
    """Fit GARCH(1,1) on past returns with deterministic EWMA fallback."""
    r = np.asarray(returns, dtype=np.float64)
    ewma_vol = compute_ewma_vol(r, span=ewma_span)
    if r.size < 100 or float(np.std(r)) < 1e-8:
        lev = float(np.clip(target_annual_vol / ewma_vol, 0.1, max_leverage))
        return VolRegimeEstimate(ewma_vol, 0.5, lev, "ewma_fallback")

    try:
        scaled = r * 100.0
        am = arch_model(scaled, mean="Zero", vol="Garch", p=1, q=1, dist="normal")
        res = am.fit(disp="off", show_warning=False)
        next_var_pct = float(res.forecast(horizon=1).variance.iloc[-1, 0])
        ann_vol = max(float(np.sqrt(max(next_var_pct, 1e-8)) / 100.0 * np.sqrt(TRADING_DAYS)), 0.05)
        high_vol_prob = 1.0 if ann_vol > target_annual_vol * 1.5 else 0.0
        lev = float(np.clip(target_annual_vol / ann_vol, 0.1, max_leverage))
        return VolRegimeEstimate(round(ann_vol, 6), high_vol_prob, round(lev, 4), "garch_11")
    except Exception:
        lev = float(np.clip(target_annual_vol / ewma_vol, 0.1, max_leverage))
        return VolRegimeEstimate(round(ewma_vol, 6), 0.5, round(lev, 4), "ewma_fallback")


def estimate_markov_vol_regime(
    returns: np.ndarray,
    target_annual_vol: float = 0.12,
    max_leverage: float = 1.5,
    ewma_span: int = 20,
) -> VolRegimeEstimate:
    """Fit 2-state switching-variance Markov model on past returns with EWMA fallback."""
    r = np.asarray(returns, dtype=np.float64)
    ewma_vol = compute_ewma_vol(r, span=ewma_span)
    if r.size < 120 or float(np.std(r)) < 1e-8:
        lev = float(np.clip(target_annual_vol / ewma_vol, 0.1, max_leverage))
        return VolRegimeEstimate(ewma_vol, 0.5, lev, "ewma_fallback")

    try:
        scaled = r * 100.0
        mod = MarkovRegression(scaled, k_regimes=2, trend="c", switching_variance=True)
        res = mod.fit(disp=False, maxiter=100, em_iter=15)
        param_map = dict(zip(mod.param_names, res.params))
        sigma2_0 = float(param_map["sigma2[0]"])
        sigma2_1 = float(param_map["sigma2[1]"])
        high_state = 1 if sigma2_1 >= sigma2_0 else 0

        # Strictly filtered (point-in-time) marginal probability — NEVER smoothed!
        filtered = np.asarray(res.filtered_marginal_probabilities)
        high_vol_prob = float(np.clip(filtered[-1, high_state], 0.0, 1.0))

        # Dampen vol-targeted leverage smoothly as high-volatility probability rises
        base_lev = target_annual_vol / ewma_vol
        dampener = 1.0 - 0.5 * high_vol_prob
        lev = float(np.clip(base_lev * dampener, 0.1, max_leverage))
        return VolRegimeEstimate(round(ewma_vol, 6), round(high_vol_prob, 4), round(lev, 4), "markov_2state")
    except Exception:
        lev = float(np.clip(target_annual_vol / ewma_vol, 0.1, max_leverage))
        return VolRegimeEstimate(round(ewma_vol, 6), 0.5, round(lev, 4), "ewma_fallback")


class VolatilityRegimeStrategy(BaseStrategy):
    """Study 2: Dynamic volatility-targeted equity exposure using GARCH(1,1) or 2-state Markov HMM."""

    def __init__(
        self,
        symbol: str = "SPY",
        model_type: VolModelType = "hmm",
        strategy_id: str = "vol-hmm-v1",
        target_annual_vol: float = 0.12,
        max_leverage: float = 1.5,
        lookback_bars: int = 252,
        rebalance_deadband: float = 0.05,
        expected_slip_bps: float = 1.5,
    ) -> None:
        try:
            super().__init__(strategy_id)  # type: ignore[call-arg]
        except TypeError:
            super().__init__()
        self.strategy_id = strategy_id
        self.symbol = symbol
        self.model_type = model_type
        self.target_annual_vol = target_annual_vol
        self.max_leverage = max_leverage
        self.lookback_bars = lookback_bars
        self.rebalance_deadband = rebalance_deadband
        self.expected_slip_bps = expected_slip_bps

        self.prices: list[float] = []
        self.current_qty: float = 0.0
        self.current_target_lev: float = 0.0
        self.last_estimate: VolRegimeEstimate | None = None

    def on_market_event(self, event: MarketEvent) -> None:
        if event.symbol == self.symbol and event.close > 0.0:
            self.prices.append(float(event.close))

    def generate_signals(self, event: MarketEvent) -> list[SignalEvent]:
        if event.symbol != self.symbol or len(self.prices) < 25:
            return []

        window = np.asarray(self.prices[-self.lookback_bars - 1 :], dtype=np.float64)
        returns = np.diff(window) / window[:-1]

        if self.model_type == "garch":
            est = estimate_garch_vol(returns, self.target_annual_vol, self.max_leverage)
        else:
            est = estimate_markov_vol_regime(returns, self.target_annual_vol, self.max_leverage)

        self.last_estimate = est
        if abs(est.target_leverage - self.current_target_lev) < self.rebalance_deadband:
            return []

        return [
            SignalEvent(
                strategy_id=self.strategy_id,
                symbol=self.symbol,
                ts_utc=event.ts_utc,
                direction="LONG",
                strength=est.target_leverage,
            )
        ]

    def size_positions(self, signals: list[SignalEvent], equity_usd: float) -> list[OrderEvent]:
        if not signals or equity_usd <= 0.0 or not self.prices:
            return []

        sig = signals[-1]
        price = self.prices[-1]
        target_notional = equity_usd * float(sig.strength)
        target_qty = target_notional / price
        delta = target_qty - self.current_qty
        if abs(delta) <= 1e-6:
            return []

        side = "BUY" if delta > 0.0 else "SELL"
        self.current_qty = target_qty
        self.current_target_lev = float(sig.strength)
        return [
            OrderEvent(
                strategy_id=self.strategy_id,
                symbol=self.symbol,
                ts_utc=sig.ts_utc,
                side=side,
                qty=round(abs(delta), 4),
                order_type="MARKET",
                signal_price=price,
                expected_slip_bps=self.expected_slip_bps,
            )
        ]