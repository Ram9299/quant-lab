from pathlib import Path

import duckdb

from quantlab.core.config import settings

SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS market_bars (
    symbol          VARCHAR NOT NULL,
    source          VARCHAR NOT NULL,
    asset_class     VARCHAR NOT NULL,
    ts_utc          BIGINT NOT NULL,
    timeframe       VARCHAR NOT NULL,
    open            DOUBLE NOT NULL CHECK (open > 0),
    high            DOUBLE NOT NULL CHECK (high >= open AND high >= close),
    low             DOUBLE NOT NULL CHECK (low > 0 AND low <= open AND low <= close),
    close           DOUBLE NOT NULL CHECK (close > 0),
    volume          DOUBLE NOT NULL CHECK (volume >= 0),
    adj_factor      DOUBLE NOT NULL DEFAULT 1.0,
    ingested_at_utc BIGINT NOT NULL,
    PRIMARY KEY (symbol, ts_utc, source)
);

CREATE TABLE IF NOT EXISTS macro_releases (
    series_id          VARCHAR NOT NULL,
    source             VARCHAR NOT NULL DEFAULT 'fred',
    observation_date   DATE NOT NULL,
    release_timestamp  BIGINT NOT NULL,
    value              DOUBLE NOT NULL,
    revision_seq       INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (series_id, observation_date, release_timestamp)
);

CREATE TABLE IF NOT EXISTS l2_orderbook_snapshots (
    symbol          VARCHAR NOT NULL,
    source          VARCHAR NOT NULL,
    ts_utc          BIGINT NOT NULL,
    best_bid        DOUBLE NOT NULL CHECK (best_bid > 0),
    best_ask        DOUBLE NOT NULL CHECK (best_ask > 0),
    bid_sizes       DOUBLE[10] NOT NULL,
    bid_prices      DOUBLE[10] NOT NULL,
    ask_sizes       DOUBLE[10] NOT NULL,
    ask_prices      DOUBLE[10] NOT NULL,
    CHECK (best_bid <= best_ask),
    PRIMARY KEY (symbol, ts_utc, source)
);

CREATE TABLE IF NOT EXISTS backtest_runs (
    run_id              VARCHAR PRIMARY KEY,
    strategy_id         VARCHAR NOT NULL,
    git_commit_sha      VARCHAR NOT NULL,
    config_hash         VARCHAR NOT NULL,
    random_seed         INTEGER NOT NULL,
    train_start_utc     BIGINT NOT NULL,
    oos_start_utc       BIGINT NOT NULL,
    oos_end_utc         BIGINT NOT NULL,
    cagr                DOUBLE NOT NULL,
    annualized_vol      DOUBLE NOT NULL,
    sharpe              DOUBLE NOT NULL,
    sortino             DOUBLE NOT NULL,
    max_drawdown        DOUBLE NOT NULL,
    turnover            DOUBLE NOT NULL,
    cost_drag_pct       DOUBLE NOT NULL,
    equity_curve_uri    VARCHAR NOT NULL,
    created_at_utc      BIGINT NOT NULL
);
"""


def get_duckdb_connection(db_path: Path | None = None, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    target = db_path or settings.duckdb_path
    if str(target) != ":memory:":
        target.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(target), read_only=read_only)


def init_analytical_catalog(db_path: Path | None = None) -> list[str]:
    conn = get_duckdb_connection(db_path=db_path, read_only=False)
    try:
        conn.execute(SCHEMA_DDL)
        rows = conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main' ORDER BY table_name"
        ).fetchall()
        return [r[0] for r in rows]
    finally:
        conn.close()