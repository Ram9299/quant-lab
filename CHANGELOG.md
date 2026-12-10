# Changelog

All notable changes to the **Open-Source Quantitative Research & Backtesting Lab (`quant-lab`)** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Planned (Post-MVP / Phase 2 Backlog)
- Interactive Brokers (IBKR) Paper API execution adapter.
- Automated Slack and Email alerting for drawdown and slippage breach thresholds.
- Point-in-time corporate actions and delisted equity universe ingestion.

## [1.0.0] - 2026-12-10

### Added
- **ETL & Analytical Data Layer:** Automated CLI (`etl run --source <yahoo|fred|dukascopy>`) writing Hive-partitioned Apache Parquet under `data/lake/`, deduplicated on `(symbol, ts_utc, source)` in `data/lake/catalog.duckdb` with audit logging to `logs/etl_audit.log`.
- **Event-Driven Backtesting Engine & Anti-Bias Guardrails:**
  - `PointInTimeDataHandler` blocking `t + 1` bar access and FRED publication-lag look-ahead (`LookAheadViolationError`).
  - `SimulatedExecutionHandler` modeling realistic spread, slippage, commission, and latency with `< 1e-6` net equity reconciliation.
- **Quantitative Alpha & Risk Research Suite:** Reproducible studies covering Pairs Trading & Statistical Arbitrage (`pairs-coint-v1`), Volatility Regime Detection (GARCH vs. HMM), Market Microstructure (L2 order-book imbalance), and Portfolio Allocation (Hierarchical Risk Parity vs. Mean-Variance).
- **Live Paper-Trading Execution & Safety Controls:**
  - `AlpacaPaperExecutionHandler` strictly enforcing `ALPACA_BASE_URL == https://paper-api.alpaca.markets` (`LiveBrokerGuardrailError`).
  - `KillSwitchGuard` automatically halting execution on `> 3.0%` intraday drawdown or `> 60s` stale heartbeat.
  - Background paper worker (`python -m quantlab.execution.worker --strategy pairs-coint-v1`) with `--dry-run` support and online SQLite WAL backup utility (`python infra/backup_state.py` to `data/backups/`).
- **FastAPI Telemetry API & React Dashboard:**
  - REST endpoints (`/api/v1/health`, `/api/v1/strategies`, `/api/v1/strategies/{id}/telemetry`, `/api/v1/strategies/{id}/trades`, and Bearer-protected `POST /api/v1/strategies/{id}/kill-switch`) with exported `docs/openapi.json` and parameterized `CORS_ORIGINS` in `.env.example`.
  - Live React Telemetry Dashboard tracking `backtest_sharpe`, `heartbeat_age_sec`, `latency_ms`, cumulative PnL drift, underwater drawdown, and slippage variance.
- **CI/CD & Containerization:** `Dockerfile`, `docker-compose.yml` (API `:8000`, worker, Frontend `:8080`), and `.github/workflows/backend-ci.yml` running Gitleaks secret scanning, `ruff check`, `pytest -v` (`12/12` passing), and Quarto GitHub Pages deployment.
