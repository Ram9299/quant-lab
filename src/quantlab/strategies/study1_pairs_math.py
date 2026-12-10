from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
import statsmodels.api as sm
from statsmodels.tsa.stattools import coint

PositionState = Literal["FLAT", "LONG_SPREAD", "SHORT_SPREAD"]


@dataclass(frozen=True)
class PairCalibration:
    symbol_y: str
    symbol_x: str
    hedge_ratio: float
    intercept: float
    coint_pvalue: float
    half_life_days: float
    spread_mean: float
    spread_std: float
    is_tradeable: bool


def estimate_half_life(spread: np.ndarray) -> float:
    """Estimate Ornstein-Uhlenbeck mean-reversion half-life (in bars/days) via AR(1)."""
    s = np.asarray(spread, dtype=np.float64)
    if s.size < 10:
        return float("inf")
    s_lag = s[:-1]
    ds = np.diff(s)
    X = sm.add_constant(s_lag)
    model = sm.OLS(ds, X).fit()
    theta = float(model.params[1])
    if theta >= 0.0 or not np.isfinite(theta):
        return float("inf")
    return float(-np.log(2.0) / theta)


def fit_pair_calibration(
    symbol_y: str,
    symbol_x: str,
    train_y: np.ndarray,
    train_x: np.ndarray,
    pvalue_max: float = 0.05,
    max_half_life_days: float = 30.0,
) -> PairCalibration:
    """Fit Engle-Granger cointegration, OLS hedge ratio, and OU half-life strictly on train data."""
    y = np.asarray(train_y, dtype=np.float64)
    x = np.asarray(train_x, dtype=np.float64)
    if y.size != x.size or y.size < 30:
        raise ValueError("Training series must have equal length >= 30.")

    log_y = np.log(y)
    log_x = np.log(x)

    _, pvalue, _ = coint(log_y, log_x)
    ols = sm.OLS(log_y, sm.add_constant(log_x)).fit()
    intercept = float(ols.params[0])
    hedge_ratio = float(ols.params[1])

    spread = log_y - (intercept + hedge_ratio * log_x)
    spread_mean = float(np.mean(spread))
    spread_std = float(np.std(spread, ddof=1))
    half_life = estimate_half_life(spread)

    is_tradeable = (
        np.isfinite(pvalue)
        and float(pvalue) <= pvalue_max
        and np.isfinite(half_life)
        and 1.0 <= half_life <= max_half_life_days
        and spread_std > 1e-8
    )

    return PairCalibration(
        symbol_y=symbol_y,
        symbol_x=symbol_x,
        hedge_ratio=round(hedge_ratio, 6),
        intercept=round(intercept, 6),
        coint_pvalue=round(float(pvalue), 6),
        half_life_days=round(half_life, 4) if np.isfinite(half_life) else float("inf"),
        spread_mean=round(spread_mean, 6),
        spread_std=round(spread_std, 6),
        is_tradeable=is_tradeable,
    )


def compute_spread_zscore(price_y: float, price_x: float, calib: PairCalibration) -> float:
    """Compute point-in-time spread z-score using frozen training calibration."""
    if price_y <= 0.0 or price_x <= 0.0 or calib.spread_std <= 1e-12:
        return 0.0
    spread_t = float(np.log(price_y) - (calib.intercept + calib.hedge_ratio * np.log(price_x)))
    return (spread_t - calib.spread_mean) / calib.spread_std


def next_pairs_state(
    current_state: PositionState,
    zscore: float,
    entry_z: float = 2.0,
    exit_z: float = 0.5,
    stop_z: float = 4.0,
) -> PositionState:
    """Deterministic state machine for pairs entry, mean-reversion exit, and stop-loss."""
    if abs(zscore) >= stop_z:
        return "FLAT"

    if current_state == "FLAT":
        if zscore <= -entry_z:
            return "LONG_SPREAD"   # Long Y, Short beta * X
        if zscore >= entry_z:
            return "SHORT_SPREAD"  # Short Y, Long beta * X
        return "FLAT"

    if current_state == "LONG_SPREAD" and zscore >= -exit_z:
        return "FLAT"
    if current_state == "SHORT_SPREAD" and zscore <= exit_z:
        return "FLAT"

    return current_state