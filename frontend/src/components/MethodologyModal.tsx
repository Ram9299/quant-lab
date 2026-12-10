import React, { useEffect } from "react";
import { getApiBaseUrl } from "../api/client";
import styles from "./MethodologyModal.module.css";

export interface MethodologyModalProps {
  isOpen: boolean;
  onClose: () => void;
  drawdownLimitPct: number;
  heartbeatTimeoutSec: number;
}

export const MethodologyModal: React.FC<MethodologyModalProps> = ({
  isOpen,
  onClose,
  drawdownLimitPct,
  heartbeatTimeoutSec,
}) => {
  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const openApiDocsUrl = `${getApiBaseUrl()}/docs`;

  return (
    <div
      className={styles.backdrop}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className={styles.dialog}
        role="dialog"
        aria-modal="true"
        aria-labelledby="methodology-modal-title"
      >
        <div className={styles.header}>
          <h2 id="methodology-modal-title" className={styles.title}>
            Methodology &amp; Kill-Switch Specification
          </h2>
          <button type="button" className={styles.closeBtn} onClick={onClose}>
            Close
          </button>
        </div>

        <section className={styles.section}>
          <h3>1. Metric Formulas</h3>
          <p>
            <strong>Rolling 30-Day Sharpe:</strong> Annualized excess return over rolling 30-day
            realized volatility, overlaid against the out-of-sample backtest 95% confidence band.
            Requires at least 5 active trading days to plot.
          </p>
          <p>
            <strong>Realized Slippage (bps):</strong>{" "}
            <span className="mono-num">
              ((fill_price - signal_price) / signal_price) * 10000 * side_sign
            </span>
            . Cost accounting reconciles net PnL against gross PnL minus spread, slippage, and
            commission within <span className="mono-num">1e-6 USD</span>.
          </p>
        </section>

        <section className={styles.section}>
          <h3>2. Active Kill-Switch Rules</h3>
          <p>
            New order submissions halt automatically if intraday drawdown exceeds{" "}
            <strong className="mono-num">-{Math.abs(drawdownLimitPct).toFixed(2)}%</strong> or
            broker heartbeat lags beyond{" "}
            <strong className="mono-num">{heartbeatTimeoutSec}s</strong>.
          </p>
        </section>

        <section className={styles.section}>
          <h3>3. API Reference</h3>
          <p>
            Inspect live REST contracts and response schemas in the{" "}
            <a href={openApiDocsUrl} target="_blank" rel="noreferrer">
              FastAPI OpenAPI Specification (/docs)
            </a>
            .
          </p>
        </section>
      </div>
    </div>
  );
};