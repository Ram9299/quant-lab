import base64
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, sessionmaker

from quantlab.core.errors import StrategyNotFoundError
from quantlab.data.catalog import get_duckdb_connection
from quantlab.storage.state_db import (
    PaperFillRow,
    PaperOrderRow,
    StrategyRow,
    TelemetrySnapshotRow,
    WorkerHeartbeatRow,
    get_session_factory,
    init_state_db,
)

WINDOW_SECONDS = {
    "7d": 7 * 86_400,
    "30d": 30 * 86_400,
    "90d": 90 * 86_400,
    "all": None,
}


def _ns_to_iso(ts_ns: int | None) -> str | None:
    if ts_ns is None:
        return None
    return datetime.fromtimestamp(ts_ns / 1_000_000_000, tz=UTC).isoformat()


def _encode_cursor(filled_at_utc: int, fill_id: str) -> str:
    raw = json.dumps({"ts": filled_at_utc, "id": fill_id}).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _decode_cursor(cursor: str) -> tuple[int, str]:
    payload = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8"))
    return int(payload["ts"]), str(payload["id"])


class TelemetryService:
    def __init__(
        self,
        session_factory: sessionmaker[Session] | None = None,
        duckdb_path: Path | None = None,
    ):
        self._session_factory = session_factory or get_session_factory(init_state_db())
        self._duckdb_path = duckdb_path

    def _get_backtest_baseline(self, run_id: str) -> dict[str, Any] | None:
        if not run_id or run_id == "unassigned":
            return None
        try:
            conn = get_duckdb_connection(db_path=self._duckdb_path, read_only=True)
            try:
                rows = conn.execute(
                    """
                    SELECT run_id, git_commit_sha, cagr, annualized_vol,
                           sharpe, sortino, max_drawdown, turnover, cost_drag_pct
                    FROM backtest_runs
                    WHERE run_id = ?
                    LIMIT 1
                    """,
                    [run_id],
                ).fetchall()
            finally:
                conn.close()
        except Exception: # noqa: BLE001
            return None

        if not rows:
            return None
        r = rows[0]
        return {
            "run_id": r[0],
            "git_commit_sha": r[1],
            "cagr": float(r[2]),
            "annualized_vol": float(r[3]),
            "sharpe": float(r[4]),
            "sortino": float(r[5]),
            "max_drawdown": float(r[6]),
            "turnover": float(r[7]),
            "cost_drag_pct": float(r[8]),
        }

    def _heartbeat_age_sec(self, heartbeat: WorkerHeartbeatRow | None) -> float | None:
        if heartbeat is None:
            return None
        return round(max(0.0, (time.time_ns() - heartbeat.last_heartbeat_utc) / 1_000_000_000), 2)

    def _is_stale(self, heartbeat: WorkerHeartbeatRow | None, stale_after_sec: int) -> bool:
        age_sec = self._heartbeat_age_sec(heartbeat)
        return age_sec is None or age_sec > stale_after_sec

    def list_strategies(self, stale_after_sec: int = 300) -> list[dict[str, Any]]:
        with self._session_factory() as session:
            strategies = session.execute(
                select(StrategyRow).order_by(StrategyRow.study_number.asc())
            ).scalars().all()

            results: list[dict[str, Any]] = []
            for strat in strategies:
                hb = session.get(WorkerHeartbeatRow, strat.strategy_id)
                latest_snap = session.execute(
                    select(TelemetrySnapshotRow)
                    .where(TelemetrySnapshotRow.strategy_id == strat.strategy_id)
                    .order_by(desc(TelemetrySnapshotRow.ts_utc))
                    .limit(1)
                ).scalar_one_or_none()

                results.append(
                    {
                        "strategy_id": strat.strategy_id,
                        "name": strat.name,
                        "study_number": strat.study_number,
                        "status": strat.status,
                        "kill_switch_active": bool(strat.kill_switch_active),
                        "kill_switch_reason": strat.kill_switch_reason,
                        "last_heartbeat_utc": _ns_to_iso(hb.last_heartbeat_utc) if hb else None,
                        "heartbeat_age_sec": self._heartbeat_age_sec(hb),
                        "is_stale": self._is_stale(hb, stale_after_sec),
                        "backtest_baseline": self._get_backtest_baseline(strat.baseline_run_id),
                        "live_summary": (
                            {
                                "equity_usd": latest_snap.equity_usd,
                                "net_pnl_usd": latest_snap.net_pnl_usd,
                                "intraday_dd_pct": latest_snap.intraday_dd_pct,
                                "rolling_30d_sharpe": latest_snap.rolling_30d_sharpe,
                            }
                            if latest_snap
                            else None
                        ),
                    }
                )
            return results

    def get_telemetry(
        self,
        strategy_id: str,
        window: str = "30d",
        stale_after_sec: int = 300,
    ) -> dict[str, Any]:
        with self._session_factory() as session:
            strat = session.get(StrategyRow, strategy_id)
            if not strat:
                raise StrategyNotFoundError(f"Strategy '{strategy_id}' not found.")

            hb = session.get(WorkerHeartbeatRow, strategy_id)
            baseline = self._get_backtest_baseline(strat.baseline_run_id)
            backtest_sharpe = baseline["sharpe"] if baseline else 0.0

            cutoff_ns = 0
            sec = WINDOW_SECONDS.get(window)
            if sec is not None:
                cutoff_ns = time.time_ns() - (sec * 1_000_000_000)

            snaps = session.execute(
                select(TelemetrySnapshotRow)
                .where(
                    TelemetrySnapshotRow.strategy_id == strategy_id,
                    TelemetrySnapshotRow.ts_utc >= cutoff_ns,
                )
                .order_by(TelemetrySnapshotRow.ts_utc.asc())
            ).scalars().all()

            base_equity = snaps[0].equity_usd if snaps and snaps[0].equity_usd > 0 else 100_000.0
            pnl_overlay = []
            rolling_sharpe = []
            underwater_drawdown = []
            for idx, s in enumerate(snaps):
                iso = _ns_to_iso(s.ts_utc)
                live_ret_pct = ((s.equity_usd - base_equity) / base_equity) * 100.0
                expected_ret_pct = (
                    (baseline["cagr"] * 100.0 * (idx / 252.0)) if baseline else 0.0
                )
                pnl_overlay.append(
                    {
                        "ts_utc": iso,
                        "live_cum_return_pct": round(live_ret_pct, 4),
                        "backtest_expected_return_pct": round(expected_ret_pct, 4),
                    }
                )
                if s.rolling_30d_sharpe is not None:
                    rolling_sharpe.append(
                        {
                            "ts_utc": iso,
                            "sharpe": round(s.rolling_30d_sharpe, 4),
                            "ci_low": round(s.sharpe_ci_low, 4) if s.sharpe_ci_low is not None else None,
                            "ci_high": round(s.sharpe_ci_high, 4) if s.sharpe_ci_high is not None else None,
                            "backtest_sharpe": backtest_sharpe,
                        }
                    )
                underwater_drawdown.append(
                    {
                        "ts_utc": iso,
                        "drawdown_pct": round(s.underwater_dd_pct, 4),
                    }
                )

            fills_with_orders = session.execute(
                select(PaperFillRow.realized_slip_bps, PaperOrderRow.expected_slip_bps)
                .join(PaperOrderRow, PaperFillRow.order_id == PaperOrderRow.order_id)
                .where(
                    PaperFillRow.strategy_id == strategy_id,
                    PaperFillRow.filled_at_utc >= cutoff_ns,
                )
            ).all()

            realized_vals = [float(r[0]) for r in fills_with_orders]
            expected_vals = [float(r[1]) for r in fills_with_orders]
            buckets = [("0-2", 0.0, 2.0), ("2-5", 2.0, 5.0), ("5-10", 5.0, 10.0), ("10+", 10.0, 1e9)]
            bins = []
            for label, lo, hi in buckets:
                bins.append(
                    {
                        "bucket_bps": label,
                        "expected_count": sum(1 for v in expected_vals if lo <= abs(v) < hi),
                        "realized_count": sum(1 for v in realized_vals if lo <= abs(v) < hi),
                    }
                )
            sorted_realized = sorted(realized_vals)
            p95_idx = int(0.95 * (len(sorted_realized) - 1)) if sorted_realized else 0

            return {
                "strategy_id": strategy_id,
                "window": window,
                "last_heartbeat_utc": _ns_to_iso(hb.last_heartbeat_utc) if hb else None,
                "heartbeat_age_sec": self._heartbeat_age_sec(hb),
                "is_stale": self._is_stale(hb, stale_after_sec),
                "drawdown_alert_threshold_pct": -abs(strat.max_intraday_dd_pct),
                "pnl_overlay": pnl_overlay,
                "rolling_sharpe": rolling_sharpe,
                "underwater_drawdown": underwater_drawdown,
                "slippage_distribution": {
                    "mean_expected_bps": round(sum(expected_vals) / len(expected_vals), 3) if expected_vals else 0.0,
                    "mean_realized_bps": round(sum(realized_vals) / len(realized_vals), 3) if realized_vals else 0.0,
                    "p95_realized_bps": round(sorted_realized[p95_idx], 3) if sorted_realized else 0.0,
                    "bins": bins,
                },
            }

    def get_trades(
        self,
        strategy_id: str,
        limit: int = 50,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        with self._session_factory() as session:
            strat = session.get(StrategyRow, strategy_id)
            if not strat:
                raise StrategyNotFoundError(f"Strategy '{strategy_id}' not found.")

            stmt = (
                select(PaperFillRow, PaperOrderRow)
                .join(PaperOrderRow, PaperFillRow.order_id == PaperOrderRow.order_id)
                .where(PaperFillRow.strategy_id == strategy_id)
            )
            if cursor:
                cursor_ts, cursor_id = _decode_cursor(cursor)
                stmt = stmt.where(
                    (PaperFillRow.filled_at_utc < cursor_ts)
                    | ((PaperFillRow.filled_at_utc == cursor_ts) & (PaperFillRow.fill_id < cursor_id))
                )

            rows = session.execute(
                stmt.order_by(desc(PaperFillRow.filled_at_utc), desc(PaperFillRow.fill_id)).limit(limit + 1)
            ).all()

            has_more = len(rows) > limit
            page = rows[:limit]
            next_cursor = (
                _encode_cursor(page[-1][0].filled_at_utc, page[-1][0].fill_id)
                if has_more and page
                else None
            )

            items = [
                {
                    "fill_id": fill.fill_id,
                    "order_id": fill.order_id,
                    "symbol": fill.symbol,
                    "side": order.side,
                    "qty": fill.fill_qty,
                    "signal_price": order.signal_price,
                    "fill_price": fill.fill_price,
                    "spread_cost": fill.spread_cost,
                    "slippage_cost": fill.slippage_cost,
                    "commission_cost": fill.commission_cost,
                    "expected_slip_bps": order.expected_slip_bps,
                    "realized_slip_bps": fill.realized_slip_bps,
                    "latency_ms": round(max(0.0, (fill.filled_at_utc - order.submitted_at_utc) / 1_000_000), 2),
                    "filled_at_utc": _ns_to_iso(fill.filled_at_utc),
                }
                for fill, order in page
            ]
            return {"strategy_id": strategy_id, "next_cursor": next_cursor, "items": items}

    def set_kill_switch(self, strategy_id: str, active: bool, reason: str) -> StrategyRow:
        with self._session_factory() as session:
            strat = session.get(StrategyRow, strategy_id)
            if not strat:
                raise StrategyNotFoundError(f"Strategy '{strategy_id}' not found.")
            strat.kill_switch_active = 1 if active else 0
            strat.kill_switch_reason = reason if active else None
            strat.status = "HALTED" if active else "PAPER_ACTIVE"
            strat.updated_at_utc = time.time_ns()
            session.commit()
            session.refresh(strat)
            return strat


_default_service: TelemetryService | None = None


def get_telemetry_service() -> TelemetryService:
    global _default_service
    if _default_service is None:
        _default_service = TelemetryService()
    return _default_service