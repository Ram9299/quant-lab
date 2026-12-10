# Open-Source Quantitative Research & Backtesting Lab (`quant-lab`)

**Live Research Publication Hub:** https://ram9299.github.io/quant-lab/  
**CI/CD Status:** https://github.com/Ram9299/quant-lab/actions

An end-to-end, modular quantitative research platform, bias-hardened event-driven backtesting engine, and live paper-trading telemetry dashboard. Built to enforce institutional research hygiene—strict point-in-time data isolation, realistic market friction accounting, and continuous live-vs-backtest execution drift monitoring.

## Core Architecture

| Module | Responsibilities | Key Components & Stack |
| :--- | :--- | :--- |
| **ETL & Data Lake** | Automated historical/macro ingestion, schema validation, deduplication | `etl run`, Apache Parquet (`data/lake/`), DuckDB (`data/lake/catalog.duckdb`), `logs/etl_audit.log` |
| **Backtesting Engine** | Chronological event loop, friction modeling, anti-bias enforcement | `PointInTimeDataHandler`, `SimulatedExecutionHandler`, NumPy, Pandas, Numba |
| **Alpha & Risk Library** | Out-of-sample quantitative studies (Pairs, GARCH/HMM, L2 Microstructure, HRP) | `statsmodels`, `scikit-learn`, `scipy`, Quarto (`notebooks/_site`) |
| **Paper Execution & Ops** | Sandboxed broker routing, automated risk kill-switch, WAL backups | `AlpacaPaperExecutionHandler`, `KillSwitchGuard`, `infra/backup_state.py` |
| **Telemetry API & UI** | Live vs. backtest Sharpe, PnL, drawdown, and slippage drift monitoring | FastAPI (`:8000`), React Dashboard (`:8080` / `:5173`), Publication Hub (`:4200`), `docs/openapi.json` |

## Built-In Safety & Research Guardrails

- **Zero Look-Ahead Bias:** `PointInTimeDataHandler` blocks `t + 1` bar peeks and FRED macro publication-lag leaks (`LookAheadViolationError`).
- **Cost Accounting Precision:** `SimulatedExecutionHandler` reconciles net equity against gross PnL minus spread, slippage, and commissions within `< 1e-6`.
- **Paper-Only Broker Lock:** `AlpacaPaperExecutionHandler` strictly enforces `ALPACA_BASE_URL == https://paper-api.alpaca.markets` and raises `LiveBrokerGuardrailError` on any non-paper endpoint.
- **Automated Kill-Switch:** `KillSwitchGuard` halts order submission on `> 3.0%` intraday drawdown or `> 60s` stale heartbeat, with a Bearer-protected manual override at `POST /api/v1/strategies/{id}/kill-switch`.

## Quickstart

### 1. Environment Setup

Copy `.env.example` to `.env` and configure `CORS_ORIGINS`, your Alpaca Paper API keys, and a free `FRED_API_KEY` (required only for `--source fred`):

```bash
cp .env.example .env
```


