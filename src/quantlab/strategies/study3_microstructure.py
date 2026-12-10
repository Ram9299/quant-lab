from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from quantlab.data.l2_connector import L2Snapshot
from quantlab.engine.events import MarketEvent, OrderEvent, SignalEvent
from quantlab.engine.strategy import BaseStrategy


@dataclass(frozen=True)
class L2FeatureVector:
    ts_utc: int
    midprice: float
    spread_bps: float
    book_imbalance_5: float
    ofi_l1: float
    microprice_skew_bps: float

    def to_array(self) -> np.ndarray:
        return np.array(
            [self.book_imbalance_5, self.ofi_l1, self.microprice_skew_bps, self.spread_bps],
            dtype=np.float64,
        )


def extract_l2_features(
    snap: L2Snapshot,
    prev_snap: L2Snapshot | None = None,
    top_k: int = 5,
) -> L2FeatureVector:
    """Compute strictly point-in-time L2 microstructure features from current (and previous) snapshot."""
    mid = 0.5 * (snap.best_bid + snap.best_ask)
    spread_bps = ((snap.best_ask - snap.best_bid) / mid) * 10_000.0 if mid > 0.0 else 0.0

    bid_vol_k = float(sum(snap.bid_sizes[:top_k]))
    ask_vol_k = float(sum(snap.ask_sizes[:top_k]))
    denom_k = bid_vol_k + ask_vol_k
    imbalance_k = (bid_vol_k - ask_vol_k) / denom_k if denom_k > 1e-12 else 0.0

    b1_sz = float(snap.bid_sizes[0])
    a1_sz = float(snap.ask_sizes[0])
    denom_l1 = b1_sz + a1_sz
    microprice = (snap.best_bid * a1_sz + snap.best_ask * b1_sz) / denom_l1 if denom_l1 > 1e-12 else mid
    microprice_skew_bps = ((microprice - mid) / mid) * 10_000.0 if mid > 0.0 else 0.0

    # Cont-Kukanov-Stoikov Level-1 Order Flow Imbalance (OFI)
    ofi_l1 = 0.0
    if prev_snap is not None:
        if snap.best_bid > prev_snap.best_bid:
            e_bid = b1_sz
        elif snap.best_bid == prev_snap.best_bid:
            e_bid = b1_sz - float(prev_snap.bid_sizes[0])
        else:
            e_bid = -float(prev_snap.bid_sizes[0])

        if snap.best_ask < prev_snap.best_ask:
            e_ask = a1_sz
        elif snap.best_ask == prev_snap.best_ask:
            e_ask = a1_sz - float(prev_snap.ask_sizes[0])
        else:
            e_ask = -float(prev_snap.ask_sizes[0])

        ofi_l1 = e_bid - e_ask

    return L2FeatureVector(
        ts_utc=snap.ts_utc,
        midprice=round(mid, 6),
        spread_bps=round(spread_bps, 4),
        book_imbalance_5=round(imbalance_k, 6),
        ofi_l1=round(ofi_l1, 6),
        microprice_skew_bps=round(microprice_skew_bps, 4),
    )


class L2DriftPredictor:
    """Ridge regression predicting short-horizon midprice drift (bps) with deterministic fallback."""

    def __init__(self, alpha: float = 1.0) -> None:
        self._scaler = StandardScaler()
        self._model = Ridge(alpha=alpha)
        self._fitted = False

    def fit(self, train_snapshots: list[L2Snapshot], horizon_steps: int = 5, top_k: int = 5) -> None:
        if len(train_snapshots) <= horizon_steps + 5:
            self._fitted = False
            return

        feats: list[L2FeatureVector] = []
        for idx, snap in enumerate(train_snapshots):
            prev = train_snapshots[idx - 1] if idx > 0 else None
            feats.append(extract_l2_features(snap, prev, top_k=top_k))

        X_rows: list[np.ndarray] = []
        y_vals: list[float] = []
        for i in range(1, len(feats) - horizon_steps):
            mid_now = feats[i].midprice
            mid_fut = feats[i + horizon_steps].midprice
            if mid_now > 0.0:
                drift_bps = ((mid_fut - mid_now) / mid_now) * 10_000.0
                X_rows.append(feats[i].to_array())
                y_vals.append(drift_bps)

        if len(X_rows) < 10:
            self._fitted = False
            return

        X = np.vstack(X_rows)
        y = np.asarray(y_vals, dtype=np.float64)
        X_scaled = self._scaler.fit_transform(X)
        self._model.fit(X_scaled, y)
        self._fitted = True

    def predict_drift_bps(self, feat: L2FeatureVector) -> tuple[float, Literal["ridge_l2", "imbalance_fallback"]]:
        if not self._fitted:
            # Deterministic linear fallback proportional to top-5 imbalance
            return round(feat.book_imbalance_5 * 5.0, 4), "imbalance_fallback"
        x_scaled = self._scaler.transform(feat.to_array().reshape(1, -1))
        pred = float(self._model.predict(x_scaled)[0])
        return round(pred, 4), "ridge_l2"


class OrderBookImbalanceStrategy(BaseStrategy):
    """Study 3: Crypto L2 order-book imbalance drift strategy with spread-gate guardrail."""

    def __init__(
        self,
        symbol: str = "BTCUSDT",
        predictor: L2DriftPredictor | None = None,
        strategy_id: str = "l2-ofi-v1",
        drift_entry_bps: float = 1.5,
        max_spread_bps: float = 10.0,
        position_fraction: float = 0.25,
        expected_slip_bps: float = 3.0,
    ) -> None:
        try:
            super().__init__(strategy_id)  # type: ignore[call-arg]
        except TypeError:
            super().__init__()
        self.strategy_id = strategy_id
        self.symbol = symbol
        self.predictor = predictor or L2DriftPredictor()
        self.drift_entry_bps = drift_entry_bps
        self.max_spread_bps = max_spread_bps
        self.position_fraction = position_fraction
        self.expected_slip_bps = expected_slip_bps

        self._prev_snap: L2Snapshot | None = None
        self._latest_feat: L2FeatureVector | None = None
        self._latest_price: float = 0.0
        self.current_qty: float = 0.0

    def on_l2_snapshot(self, snap: L2Snapshot) -> None:
        if snap.symbol != self.symbol:
            return
        self._latest_feat = extract_l2_features(snap, self._prev_snap)
        self._prev_snap = snap
        self._latest_price = self._latest_feat.midprice

    def on_market_event(self, event: MarketEvent) -> None:
        if event.symbol == self.symbol and event.close > 0.0:
            self._latest_price = float(event.close)

    def generate_signals(self, event: MarketEvent) -> list[SignalEvent]:
        if event.symbol != self.symbol or self._latest_feat is None:
            return []

        # Cost guardrail: skip trading when live spread exceeds max threshold
        if self._latest_feat.spread_bps > self.max_spread_bps:
            return []

        pred_bps, _ = self.predictor.predict_drift_bps(self._latest_feat)
        if pred_bps >= self.drift_entry_bps and self.current_qty <= 0.0:
            return [SignalEvent(self.strategy_id, self.symbol, event.ts_utc, "LONG", abs(pred_bps))]
        if pred_bps <= -self.drift_entry_bps and self.current_qty >= 0.0:
            return [SignalEvent(self.strategy_id, self.symbol, event.ts_utc, "SHORT", abs(pred_bps))]
        if abs(pred_bps) < 0.25 * self.drift_entry_bps and abs(self.current_qty) > 1e-9:
            return [SignalEvent(self.strategy_id, self.symbol, event.ts_utc, "EXIT", 1.0)]
        return []

    def size_positions(self, signals: list[SignalEvent], equity_usd: float) -> list[OrderEvent]:
        if not signals or equity_usd <= 0.0 or self._latest_price <= 0.0:
            return []

        sig = signals[-1]
        if sig.direction == "EXIT":
            target_qty = 0.0
        else:
            notional = equity_usd * self.position_fraction
            target_qty = (notional / self._latest_price) * (1.0 if sig.direction == "LONG" else -1.0)

        delta = target_qty - self.current_qty
        if abs(delta) <= 1e-9:
            return []

        side = "BUY" if delta > 0.0 else "SELL"
        self.current_qty = target_qty
        return [
            OrderEvent(
                strategy_id=self.strategy_id,
                symbol=self.symbol,
                ts_utc=sig.ts_utc,
                side=side,
                qty=round(abs(delta), 6),
                order_type="MARKET",
                signal_price=self._latest_price,
                expected_slip_bps=self.expected_slip_bps,
            )
        ]