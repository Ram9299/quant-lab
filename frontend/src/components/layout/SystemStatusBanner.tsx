import React from "react";
import {
  formatRelativeAge,
  formatSignedPct,
  formatUtcTimeOnly,
} from "../../utils/formatters";
import styles from "./SystemStatusBanner.module.css";

export interface SystemStatusBannerProps {
  killSwitchActive: boolean;
  killSwitchReason: string | null;
  intradayDrawdownPct: number | null;
  drawdownLimitPct: number;
  isStale: boolean;
  heartbeatAgeSec: number | null;
  lastHeartbeatUtc: string | null;
  isShowingCachedError?: boolean;
  onRetry?: () => void;
}

export const SystemStatusBanner: React.FC<SystemStatusBannerProps> = ({
  killSwitchActive,
  killSwitchReason,
  intradayDrawdownPct,
  drawdownLimitPct,
  isStale,
  heartbeatAgeSec,
  lastHeartbeatUtc,
  isShowingCachedError = false,
  onRetry,
}) => {
  if (killSwitchActive) {
    const isHeartbeatLoss = killSwitchReason?.toLowerCase().includes("heartbeat");
    const message = isHeartbeatLoss
      ? `Kill-Switch Active: Alpaca Paper API heartbeat lost for >60s (last seen ${formatUtcTimeOnly(lastHeartbeatUtc)}). Order routing is paused to prevent unmonitored execution.`
      : `Kill-Switch Active: Intraday drawdown reached ${formatSignedPct(intradayDrawdownPct)} (limit: -${Math.abs(drawdownLimitPct).toFixed(2)}%) at ${formatUtcTimeOnly(lastHeartbeatUtc)}. New order submissions are halted; open positions require manual review.`;

    return (
      <div className={`${styles.banner} ${styles.alert}`} role="alert" aria-live="assertive">
        <span>{message}</span>
      </div>
    );
  }

  if (isShowingCachedError) {
    return (
      <div className={`${styles.banner} ${styles.stale}`} role="status" aria-live="polite">
        <span>Telemetry API unreachable — showing cached snapshot.</span>
        {onRetry && (
          <button type="button" className={styles.actionBtn} onClick={onRetry}>
            Retry
          </button>
        )}
      </div>
    );
  }

  if (isStale) {
    return (
      <div className={`${styles.banner} ${styles.stale}`} role="status" aria-live="polite">
        <span>
          Data Stale: Last broker heartbeat received {formatRelativeAge(heartbeatAgeSec)} (
          {formatUtcTimeOnly(lastHeartbeatUtc)}). Charts reflect the latest persisted snapshot; live
          updates will resume automatically upon reconnect.
        </span>
      </div>
    );
  }

  return null;
};