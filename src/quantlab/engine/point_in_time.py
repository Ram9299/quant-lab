import duckdb

from quantlab.core.errors import LookAheadViolationError
from quantlab.engine.events import MarketEvent


class PointInTimeDataHandler:
    """Enforces strict ts_utc <= current_sim_time across bars and macro releases."""

    def __init__(self, conn: duckdb.DuckDBPyConnection):
        self._conn = conn
        self._current_sim_time: int = 0

    @property
    def current_sim_time(self) -> int:
        return self._current_sim_time

    def advance_clock(self, ts_utc: int) -> None:
        if ts_utc < self._current_sim_time:
            raise LookAheadViolationError("Simulation clock cannot move backwards.")
        self._current_sim_time = ts_utc

    def get_bars(self, symbol: str, start_ts_utc: int, end_ts_utc: int) -> list[MarketEvent]:
        if end_ts_utc > self._current_sim_time:
            raise LookAheadViolationError(
                f"Look-ahead blocked: requested end_ts_utc={end_ts_utc} > current_sim_time={self._current_sim_time}."
            )
        rows = self._conn.execute(
            """
            SELECT symbol, ts_utc, open, high, low, close, volume
            FROM market_bars
            WHERE symbol = ? AND ts_utc BETWEEN ? AND ?
            ORDER BY ts_utc ASC
            """,
            [symbol, start_ts_utc, end_ts_utc],
        ).fetchall()
        return [
            MarketEvent(
                symbol=r[0],
                ts_utc=int(r[1]),
                open=float(r[2]),
                high=float(r[3]),
                low=float(r[4]),
                close=float(r[5]),
                volume=float(r[6]),
            )
            for r in rows
        ]

    def get_latest_macro(self, series_id: str) -> tuple | None:
        """Uses release_timestamp (not observation_date) to eliminate publication-lag leakage."""
        rows = self._conn.execute(
            """
            SELECT observation_date, release_timestamp, value
            FROM macro_releases
            WHERE series_id = ? AND release_timestamp <= ?
            ORDER BY release_timestamp DESC
            LIMIT 1
            """,
            [series_id, self._current_sim_time],
        ).fetchall()
        return rows[0] if rows else None