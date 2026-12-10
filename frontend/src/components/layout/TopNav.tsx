import React from "react";
import { Link } from "react-router-dom";
import type { StrategyViewModel } from "../../api/adapters";
import type { TelemetryWindow } from "../../api/schemas";
import { useTheme } from "../../context/ThemeContext";
import styles from "./TopNav.module.css";

export interface TopNavProps {
  strategies: StrategyViewModel[];
  strategiesLoading: boolean;
  strategiesError: boolean;
  onRetryStrategies: () => void;
  activeStrategyId: string;
  onSelectStrategy: (strategyId: string) => void;
  windows?: { label: string; value: TelemetryWindow }[];
  activeWindow?: TelemetryWindow;
  onSelectWindow?: (win: TelemetryWindow) => void;
  onOpenMethodology: () => void;
}

export const TopNav: React.FC<TopNavProps> = ({
  strategies,
  strategiesLoading,
  strategiesError,
  onRetryStrategies,
  activeStrategyId,
  onSelectStrategy,
  windows,
  activeWindow,
  onSelectWindow,
  onOpenMethodology,
}) => {
  const { theme, toggleTheme } = useTheme();
  const hubUrl = (import.meta.env.VITE_PUBLICATION_HUB_URL as string | undefined) ?? "";
  const repoUrl = (import.meta.env.VITE_GITHUB_REPO_URL as string | undefined) ?? "";

  return (
    <header className={styles.header}>
      <div className={styles.left}>
        <Link to="/" className={styles.brand}>
          <span className={styles.liveDot} aria-hidden="true" />
          Quant Lab Telemetry
        </Link>

        {hubUrl && (
          <a href={hubUrl} target="_blank" rel="noreferrer" className={styles.navLink}>
            Publication Hub
          </a>
        )}
        {repoUrl && (
          <a href={repoUrl} target="_blank" rel="noreferrer" className={styles.navLink}>
            GitHub
          </a>
        )}

        {strategiesLoading ? (
          <div className={styles.skeletonPill} aria-label="Loading strategies" />
        ) : strategiesError ? (
          <div className={styles.errorPill} role="alert">
            <span>Failed to load strategies</span>
            <button type="button" className={styles.iconBtn} onClick={onRetryStrategies}>
              Retry
            </button>
          </div>
        ) : (
          <label>
            <span className="sr-only">Active Strategy</span>
            <select
              aria-label="Active Strategy"
              className={styles.select}
              value={activeStrategyId}
              disabled={strategies.length === 0}
              onChange={(e) => onSelectStrategy(e.target.value)}
            >
              {strategies.length === 0 ? (
                <option value="">No paper strategies deployed</option>
              ) : (
                strategies.map((s) => (
                  <option key={s.strategyId} value={s.strategyId}>
                    {s.name} ({s.status === "HALTED" ? "HALTED" : s.status === "PAPER_ACTIVE" ? "LIVE" : "BACKTEST"})
                  </option>
                ))
              )}
            </select>
          </label>
        )}
      </div>

      <div className={styles.right}>
        {windows && activeWindow && onSelectWindow && (
          <div className={styles.segmented} role="group" aria-label="Lookback timeframe">
            {windows.map((w) => (
              <button
                key={w.value}
                type="button"
                aria-pressed={activeWindow === w.value}
                className={`${styles.segBtn} ${activeWindow === w.value ? styles.segBtnActive : ""}`}
                onClick={() => onSelectWindow(w.value)}
              >
                {w.label}
              </button>
            ))}
          </div>
        )}

        <button
          type="button"
          className={styles.iconBtn}
          onClick={onOpenMethodology}
          aria-label="Methodology and Kill-Switch Specification"
        >
          Methodology (?)
        </button>

        <button
          type="button"
          className={styles.iconBtn}
          onClick={toggleTheme}
          aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
        >
          {theme === "dark" ? "Light" : "Dark"}
        </button>
      </div>
    </header>
  );
};