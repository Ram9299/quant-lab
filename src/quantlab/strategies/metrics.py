from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

TRADING_DAYS_PER_YEAR = 252


@dataclass(frozen=True)
class TearSheetMetrics:
    cagr: float
    annualized_vol: float
    sharpe: float
    sortino: float
    max_drawdown: float
    turnover: float
    cost_drag_pct: float
    n_periods: int

    def to_json(self, path: Path | None = None) -> str:
        payload = json.dumps(asdict(self), indent=2)
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(payload, encoding="utf-8")
        return payload


def compute_underwater_drawdown(equity_curve: np.ndarray) -> np.ndarray:
    """Return underwater drawdown series in decimal form (<= 0.0)."""
    eq = np.asarray(equity_curve, dtype=np.float64)
    if eq.size == 0:
        return np.array([], dtype=np.float64)
    running_max = np.maximum.accumulate(eq)
    return (eq - running_max) / np.where(running_max > 0.0, running_max, 1.0)


def compute_rolling_sharpe_with_ci(
    returns: np.ndarray,
    window: int = 30,
    periods_per_year: int = TRADING_DAYS_PER_YEAR,
    z_value: float = 1.96,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute rolling annualized Sharpe ratio with asymptotic confidence bands (Lo 2002)."""
    r = np.asarray(returns, dtype=np.float64)
    n = r.size
    sharpe = np.full(n, np.nan, dtype=np.float64)
    ci_low = np.full(n, np.nan, dtype=np.float64)
    ci_high = np.full(n, np.nan, dtype=np.float64)

    if n < window:
        return sharpe, ci_low, ci_high

    scale = np.sqrt(periods_per_year)
    for i in range(window - 1, n):
        w = r[i - window + 1 : i + 1]
        std = float(np.std(w, ddof=1))
        if std <= 1e-12:
            sr_step = 0.0
        else:
            sr_step = float(np.mean(w) / std)
        sr_ann = sr_step * scale
        # Asymptotic SE of non-annualized Sharpe: sqrt((1 + 0.5 * sr^2) / window)
        se_ann = float(np.sqrt((1.0 + 0.5 * sr_step * sr_step) / window) * scale)
        sharpe[i] = sr_ann
        ci_low[i] = sr_ann - z_value * se_ann
        ci_high[i] = sr_ann + z_value * se_ann

    return sharpe, ci_low, ci_high


def compute_tear_sheet(
    equity_curve: np.ndarray,
    total_traded_notional: float,
    gross_pnl_usd: float,
    total_costs_usd: float,
    periods_per_year: int = TRADING_DAYS_PER_YEAR,
) -> TearSheetMetrics:
    """Compute standardized OOS tear-sheet metrics from a net equity curve and trade totals."""
    eq = np.asarray(equity_curve, dtype=np.float64)
    if eq.size < 2 or eq[0] <= 0.0:
        return TearSheetMetrics(
            cagr=0.0,
            annualized_vol=0.0,
            sharpe=0.0,
            sortino=0.0,
            max_drawdown=0.0,
            turnover=0.0,
            cost_drag_pct=0.0,
            n_periods=int(eq.size),
        )

    returns = np.diff(eq) / eq[:-1]
    n_returns = returns.size
    years = n_returns / float(periods_per_year)

    total_return = eq[-1] / eq[0]
    cagr = float(total_return ** (1.0 / years) - 1.0) if total_return > 0.0 and years > 0.0 else -1.0

    std = float(np.std(returns, ddof=1)) if n_returns > 1 else 0.0
    ann_vol = float(std * np.sqrt(periods_per_year))
    sharpe = float((np.mean(returns) / std) * np.sqrt(periods_per_year)) if std > 1e-12 else 0.0

    downside = returns[returns < 0.0]
    downside_std = float(np.sqrt(np.mean(downside**2))) if downside.size > 0 else 0.0
    sortino = (
        float((np.mean(returns) / downside_std) * np.sqrt(periods_per_year))
        if downside_std > 1e-12
        else 0.0
    )

    underwater = compute_underwater_drawdown(eq)
    max_dd = float(np.min(underwater)) if underwater.size > 0 else 0.0

    avg_equity = float(np.mean(eq))
    annualized_turnover = (
        float((total_traded_notional / avg_equity) / years) if avg_equity > 0.0 and years > 0.0 else 0.0
    )

    if abs(gross_pnl_usd) > 1e-9:
        cost_drag_pct = float(total_costs_usd / abs(gross_pnl_usd))
    else:
        cost_drag_pct = 0.0

    return TearSheetMetrics(
        cagr=round(cagr, 6),
        annualized_vol=round(ann_vol, 6),
        sharpe=round(sharpe, 6),
        sortino=round(sortino, 6),
        max_drawdown=round(max_dd, 6),
        turnover=round(annualized_turnover, 6),
        cost_drag_pct=round(cost_drag_pct, 6),
        n_periods=int(eq.size),
    )