---
title: "Architecture, Schemas & Local CLI"
---

## System Overview

The platform separates analytical research storage from live paper-trading state to guarantee zero look-ahead bias and sub-300ms telemetry API latency:

- **Analytical Store (DuckDB + Hive-Partitioned Parquet):** Immutable multi-asset bars, dual-timestamp FRED macro releases, L2 order-book snapshots, and backtest tear-sheet runs.
- **Transactional Store (SQLite WAL):** Concurrent order, fill, heartbeat, and telemetry snapshot persistence with `<2s` broker write durability.
- **Execution Parity:** Both `SimulatedExecutionHandler` and `AlpacaPaperExecutionHandler` implement a single `ExecutionHandler` interface so strategy code runs unmodified from backtest to paper trading.

## Core Analytical Schemas (DuckDB)

| Table | Primary Key | Point-in-Time Guardrail |
| :--- | :--- | :--- |
| `market_bars` | `(symbol, ts_utc, source)` | Cursor enforces `ts_utc <= current_sim_time` |
| `macro_releases` | `(series_id, observation_date, release_timestamp)` | Cursor filters on `release_timestamp` (never `observation_date`) |
| `l2_orderbook_snapshots` | `(symbol, ts_utc, source)` | Enforces `best_bid <= best_ask` and fixed `DOUBLE[10]` levels |
| `backtest_runs` | `run_id` | Pins `git_commit_sha`, `config_hash`, and `random_seed` |

## `BaseStrategy` Interface

Every research module implements three deterministic hooks:

```python
class BaseStrategy:
    def on_market_event(self, event: MarketEvent) -> None: ...
    def generate_signals(self, event: MarketEvent) -> list[SignalEvent]: ...
    def size_positions(self, signal: SignalEvent) -> OrderEvent | None: ...