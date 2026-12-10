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

## Prerequisites

- **Option A (Recommended — Docker):** [Git](https://git-scm.com/) and [Docker Desktop](https://www.docker.com/products/docker-desktop/) (no local Python or Node.js required).
- **Option B (Local Development):** Git, **Python 3.12+**, and **Node.js 22+**.

## Quickstart: Option A — Run with Docker Compose (Fastest)

You can launch the full 4-container stack in **dry-run mode with zero API keys**.

### 1. Clone the Repository
```bash
git clone [https://github.com/Ram9299/quant-lab.git](https://github.com/Ram9299/quant-lab.git)
cd quant-lab
```

### 2. Create Your `.env` File
- **macOS / Linux:**
  ```bash
  cp .env.example .env
  ```
- **Windows (PowerShell):**
  ```powershell
  Copy-Item .env.example .env
  ```

> **Which keys do you actually need?**
> - **Just exploring / Dry-run demo:** No API keys needed—the defaults in `.env.example` work out of the box.
> - **Live Alpaca Paper Trading:** Add your free Alpaca Paper keys (`ALPACA_API_KEY`, `ALPACA_SECRET_KEY`) and keep `ALPACA_BASE_URL=https://paper-api.alpaca.markets`.
> - **FRED Macro ETL (`--source fred`):** Add a free `FRED_API_KEY` from the St. Louis Fed.

### 3. Build and Launch All 4 Services
```bash
docker compose up --build
```

Once the logs show `Application startup complete` and `worker_tick_ok`, open:
- **Telemetry Dashboard:** `http://localhost:8080` (also mapped on `http://localhost:5173`)
- **Research Publication Hub:** `http://localhost:4200`
- **FastAPI Interactive Docs:** `http://localhost:8000/docs`

### 4. Stop the Stack
Press `Ctrl+C` in the terminal, then clean up containers:
```bash
docker compose down
```

## Quickstart: Option B — Local Development (Without Docker)

### 1. Set Up the Python Environment
- **macOS / Linux:**
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  pip install --upgrade pip
  pip install -e ".[dev]"
  ```
- **Windows (PowerShell):**
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\Activate.ps1
  python -m pip install --upgrade pip
  pip install -e ".[dev]"
  ```

### 2. Run ETL, API, and Paper Worker Locally
Open separate terminals (with `.venv` activated) from the `quant-lab/` root:

```bash
# Terminal 1 — Ingest market data (Yahoo works without an API key)
etl run --source yahoo --symbols SPY,QQQ --start 2020-01-01 --end 2025-12-31
# Optional (requires FRED_API_KEY in .env):
etl run --source fred --symbols DFF,CPIAUCSL --start 2020-01-01 --end 2025-12-31

# Terminal 1 — Start the FastAPI Telemetry API on :8000
uvicorn quantlab.main:app --port 8000 --reload
```

```bash
# Terminal 2 — Start the Paper-Trading Worker (omit --dry-run to route to Alpaca Paper)
python -m quantlab.execution.worker --strategy pairs-coint-v1 --dry-run
```

```bash
# Terminal 3 — Start the React Telemetry Dashboard
cd frontend
npm ci
npm run dev
```

### 3. Back Up Runtime State
Create an online SQLite WAL snapshot in `data/backups/`:
```bash
python infra/backup_state.py
```

## Running Tests & Linting

```bash
ruff check .
pytest -v
```

CI (`.github/workflows/backend-ci.yml`) automatically runs Gitleaks secret scanning (`.gitleaks.toml`), `ruff check`, `pytest -v` (`12/12` passing across anti-bias, reconciliation, kill-switch, quantitative studies, and API RBAC tests), and Quarto GitHub Pages deployment.

## Troubleshooting

- **`ValueError: Set a valid FRED_API_KEY in .env`:** Only triggered by `etl run --source fred`. Add a free key from FRED to `.env`, or use `--source yahoo` without a key.
- **`LiveBrokerGuardrailError`:** Triggered intentionally if `ALPACA_BASE_URL` is changed away from `https://paper-api.alpaca.markets`.
- **Port already in use (`8000`, `8080`, `5173`, or `4200`):** Stop any local dev servers or run `docker compose down` before restarting.

## Release Documentation & Post-MVP Roadmap

- **Release History:** `CHANGELOG.md`
- **Launch Sign-Off:** `docs/LAUNCH_CHECKLIST.md`
- **API Specification:** `docs/openapi.json`

### Post-MVP (Phase 2 Backlog)
- Interactive Brokers (IBKR) Paper API execution adapter.
- Automated Slack and Email alerting for drawdown and slippage drift breaches.
- Point-in-time corporate actions and delisted equity universe ingestion.
