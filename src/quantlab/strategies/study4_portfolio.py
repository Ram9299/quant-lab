from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from scipy.cluster.hierarchy import leaves_list, linkage
from scipy.optimize import minimize
from scipy.spatial.distance import squareform
from sklearn.covariance import LedoitWolf

from quantlab.engine.events import MarketEvent, OrderEvent, SignalEvent
from quantlab.engine.strategy import BaseStrategy

AllocatorType = Literal["hrp", "mvo"]


@dataclass(frozen=True)
class AllocationResult:
    weights: dict[str, float]
    allocator_used: Literal["hrp", "mvo_ledoit_wolf", "equal_weight_fallback"]


def _cluster_variance(cov: np.ndarray, indices: list[int]) -> float:
    sub_cov = cov[np.ix_(indices, indices)]
    diag = np.diag(sub_cov)
    inv_diag = 1.0 / np.where(diag > 1e-12, diag, 1e-12)
    ivp = inv_diag / np.sum(inv_diag)
    return float(ivp @ sub_cov @ ivp)


def compute_hrp_weights(
    symbols: list[str],
    returns_matrix: np.ndarray,
    linkage_method: str = "single",
) -> AllocationResult:
    """Hierarchical Risk Parity (López de Prado 2016) with deterministic equal-weight fallback."""
    n_obs, n_assets = returns_matrix.shape
    equal_w = {s: round(1.0 / n_assets, 6) for s in symbols}
    if n_assets < 2 or n_obs < 30:
        return AllocationResult(weights=equal_w, allocator_used="equal_weight_fallback")

    try:
        cov = np.cov(returns_matrix, rowvar=False, ddof=1)
        corr = np.corrcoef(returns_matrix, rowvar=False)
        corr = np.nan_to_num(corr, nan=0.0)
        np.fill_diagonal(corr, 1.0)
        corr = np.clip(corr, -1.0, 1.0)

        # 1. Tree clustering on correlation distance
        dist = np.sqrt(np.maximum(0.5 * (1.0 - corr), 0.0))
        np.fill_diagonal(dist, 0.0)
        link = linkage(squareform(dist, checks=False), method=linkage_method)

        # 2. Quasi-diagonalization (leaf order)
        sort_ix = list(leaves_list(link))

        # 3. Recursive bisection
        weights = np.ones(n_assets, dtype=np.float64)
        clusters: list[list[int]] = [sort_ix]
        while clusters:
            next_clusters: list[list[int]] = []
            for cluster in clusters:
                if len(cluster) <= 1:
                    continue
                mid = len(cluster) // 2
                left = cluster[:mid]
                right = cluster[mid:]
                v_left = _cluster_variance(cov, left)
                v_right = _cluster_variance(cov, right)
                alpha = 1.0 - v_left / max(v_left + v_right, 1e-12)
                weights[left] *= alpha
                weights[right] *= 1.0 - alpha
                if len(left) > 1:
                    next_clusters.append(left)
                if len(right) > 1:
                    next_clusters.append(right)
            clusters = next_clusters

        weights = weights / np.sum(weights)
        return AllocationResult(
            weights={symbols[i]: round(float(weights[i]), 6) for i in range(n_assets)},
            allocator_used="hrp",
        )
    except Exception:
        return AllocationResult(weights=equal_w, allocator_used="equal_weight_fallback")


def compute_mvo_weights(
    symbols: list[str],
    returns_matrix: np.ndarray,
    risk_aversion: float = 2.0,
) -> AllocationResult:
    """Long-only Markowitz Mean-Variance with Ledoit-Wolf shrinkage & equal-weight fallback."""
    n_obs, n_assets = returns_matrix.shape
    equal_w = {s: round(1.0 / n_assets, 6) for s in symbols}
    if n_assets < 2 or n_obs < 30:
        return AllocationResult(weights=equal_w, allocator_used="equal_weight_fallback")

    try:
        mu = np.mean(returns_matrix, axis=0) * 252.0
        cov = LedoitWolf().fit(returns_matrix).covariance_ * 252.0

        def objective(w: np.ndarray) -> float:
            return float(0.5 * risk_aversion * (w @ cov @ w) - (mu @ w))

        x0 = np.full(n_assets, 1.0 / n_assets, dtype=np.float64)
        bounds = [(0.0, 1.0) for _ in range(n_assets)]
        constraints = [{"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0)}]
        res = minimize(objective, x0, method="SLSQP", bounds=bounds, constraints=constraints)
        if not res.success or not np.all(np.isfinite(res.x)):
            return AllocationResult(weights=equal_w, allocator_used="equal_weight_fallback")

        w = np.clip(res.x, 0.0, 1.0)
        w = w / np.sum(w)
        return AllocationResult(
            weights={symbols[i]: round(float(w[i]), 6) for i in range(n_assets)},
            allocator_used="mvo_ledoit_wolf",
        )
    except Exception:
        return AllocationResult(weights=equal_w, allocator_used="equal_weight_fallback")


class PortfolioAllocationStrategy(BaseStrategy):
    """Study 4: Multi-asset periodic rebalancer comparing HRP vs. Markowitz OOS."""

    def __init__(
        self,
        symbols: list[str],
        allocator: AllocatorType = "hrp",
        strategy_id: str = "hrp-alloc-v1",
        lookback_bars: int = 252,
        rebalance_every_bars: int = 21,
        expected_slip_bps: float = 2.0,
    ) -> None:
        try:
            super().__init__(strategy_id)  # type: ignore[call-arg]
        except TypeError:
            super().__init__()
        self.strategy_id = strategy_id
        self.symbols = list(symbols)
        self.allocator = allocator
        self.lookback_bars = lookback_bars
        self.rebalance_every_bars = rebalance_every_bars
        self.expected_slip_bps = expected_slip_bps

        self.price_history: dict[str, list[float]] = {s: [] for s in self.symbols}
        self.current_qty: dict[str, float] = {s: 0.0 for s in self.symbols}
        self._bar_count: int = 0
        self.last_allocation: AllocationResult | None = None

    def on_market_event(self, event: MarketEvent) -> None:
        if event.symbol in self.price_history and event.close > 0.0:
            self.price_history[event.symbol].append(float(event.close))
            if event.symbol == self.symbols[-1]:
                self._bar_count += 1

    def generate_signals(self, event: MarketEvent) -> list[SignalEvent]:
        if event.symbol != self.symbols[-1]:
            return []
        if self._bar_count == 0 or self._bar_count % self.rebalance_every_bars != 0:
            return []

        min_len = min(len(self.price_history[s]) for s in self.symbols)
        if min_len < 35:
            return []

        win = min(min_len, self.lookback_bars + 1)
        prices_mat = np.column_stack([self.price_history[s][-win:] for s in self.symbols])
        returns_mat = np.diff(prices_mat, axis=0) / prices_mat[:-1, :]

        if self.allocator == "hrp":
            alloc = compute_hrp_weights(self.symbols, returns_mat)
        else:
            alloc = compute_mvo_weights(self.symbols, returns_mat)
        self.last_allocation = alloc

        return [
            SignalEvent(
                strategy_id=self.strategy_id,
                symbol=sym,
                ts_utc=event.ts_utc,
                direction="LONG",
                strength=alloc.weights[sym],
            )
            for sym in self.symbols
        ]

    def size_positions(self, signals: list[SignalEvent], equity_usd: float) -> list[OrderEvent]:
        if not signals or equity_usd <= 0.0:
            return []

        orders: list[OrderEvent] = []
        for sig in signals:
            hist = self.price_history.get(sig.symbol)
            if not hist or hist[-1] <= 0.0:
                continue
            price = hist[-1]
            target_qty = (equity_usd * float(sig.strength)) / price
            delta = target_qty - self.current_qty[sig.symbol]
            if abs(delta) <= 1e-6:
                continue
            side = "BUY" if delta > 0.0 else "SELL"
            self.current_qty[sig.symbol] = target_qty
            orders.append(
                OrderEvent(
                    strategy_id=self.strategy_id,
                    symbol=sig.symbol,
                    ts_utc=sig.ts_utc,
                    side=side,
                    qty=round(abs(delta), 4),
                    order_type="MARKET",
                    signal_price=price,
                    expected_slip_bps=self.expected_slip_bps,
                )
            )
        return orders