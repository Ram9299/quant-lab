# Sprint 8 Launch Checklist & v1.0.0 Release Sign-Off

**Project:** Open-Source Quantitative Research & Backtesting Lab (`quant-lab`)  
**Target Release:** `v1.0.0`  
**Release Owner:** Senior Product Manager & Project Lead  
**Date:** 2026-12-10

## 1. Backend, Data & Guardrail Gates (Verified)

- [x] **ETL & Analytical Data Layer:** `etl run --source <yahoo|fred|dukascopy>` writes Hive-partitioned Parquet under `data/lake/`, deduplicates on `(symbol, ts_utc, source)` in `data/lake/catalog.duckdb`, and writes audit entries to `logs/etl_audit.log` (`FRED_API_KEY` guard verified).
- [x] **Point-in-Time Engine & Anti-Bias Guardrails:** `PointInTimeDataHandler` blocks `t + 1` bar and FRED publication-lag peeks (`LookAheadViolationError`).
- [x] **Cost Reconciliation:** `SimulatedExecutionHandler` reconciles net equity within `< 1e-6`.
- [x] **Broker & Risk Safety:** `AlpacaPaperExecutionHandler` enforces `ALPACA_BASE_URL == https://paper-api.alpaca.markets` (`LiveBrokerGuardrailError`) and `KillSwitchGuard` halts on `> 3.0%` intraday drawdown or `> 60s` stale heartbeat.
- [x] **FastAPI Telemetry API:** `uvicorn quantlab.main:app --port 8000` serves `/api/v1/health`, `/api/v1/strategies`, `/api/v1/strategies/{id}/telemetry`, `/api/v1/strategies/{id}/trades`, and Bearer-protected `POST /api/v1/strategies/{id}/kill-switch`.
- [x] **API Contract & CORS:** `docs/openapi.json` exported and `CORS_ORIGINS` parameterized in `.env.example`.
- [x] **Paper Worker & WAL Backups:** `python -m quantlab.execution.worker --strategy pairs-coint-v1 --dry-run` and `python infra/backup_state.py` (`data/backups/`) verified.

## 2. Quality, Security & DevOps Gates (Verified)

- [x] **Linting:** `ruff check` passes with `0` errors.
- [x] **Automated Tests:** `pytest -v` passes `12/12` tests (anti-bias, reconciliation, kill-switch, quantitative studies, and API RBAC integration).
- [x] **4-Container Stack Verified Live:** `docker compose up --build` verified across FastAPI (`:8000/docs`), React Telemetry Dashboard (`:8080` and `:5173`), Quarto Publication Hub (`:4200`, `./notebooks/_site`), and `paper-worker` ticking live.
- [x] **CI/CD Pipeline:** `.github/workflows/backend-ci.yml` configured with Gitleaks secret scan, Ruff, pytest, and Quarto GitHub Pages deploy.
- [x] **Live Dashboard Telemetry Binding:** Numeric `backtest_sharpe`, `heartbeat_age_sec`, and `latency_ms` verified live in the React Telemetry Dashboard.

## 3. Product & Release Sign-Off Gates

- [x] **Changelog Finalized:** `CHANGELOG.md` created for `v1.0.0`.
- [x] **Root Documentation Finalized:** `README.md` updated with 4-container quickstart, `FRED_API_KEY` note, guardrails, and Post-MVP roadmap.
- [x] **Git Hygiene Confirmed:** Working tree clean, no untracked secrets or `.env` files staged.
- [x] **Release Tagged:** Annotated Git tag `v1.0.0` created and pushed to `main`.
- [x] **GitHub Release & Post-MVP Backlog:** CI/CD green on `main`, Publication Hub live at `https://ram9299.github.io/quant-lab/`, `v1.0.0` Release Notes ready, and Phase 2 backlog defined (IBKR adapter, Slack/Email alerts, delisted equity universe).



