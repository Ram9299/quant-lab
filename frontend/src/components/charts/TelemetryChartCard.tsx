import React, { useState } from "react";
import styles from "./TelemetryChartCard.module.css";

export interface SummaryTableRow {
  label: string;
  values: string[];
}

export interface TelemetryChartCardProps {
  title: string;
  subtitle?: string;
  isLoading: boolean;
  isEmpty: boolean;
  emptyTitle?: string;
  emptyBody?: string;
  errorMessage?: string | null;
  onRetry?: () => void;
  summaryColumns: string[];
  summaryRows: SummaryTableRow[];
  children: React.ReactNode;
}

export const TelemetryChartCard: React.FC<TelemetryChartCardProps> = ({
  title,
  subtitle,
  isLoading,
  isEmpty,
  emptyTitle = "No data available",
  emptyBody = "Awaiting persisted telemetry snapshots.",
  errorMessage,
  onRetry,
  summaryColumns,
  summaryRows,
  children,
}) => {
  const [showDataSummary, setShowDataSummary] = useState(false);

  return (
    <section className={styles.card} aria-label={title}>
      <header className={styles.header}>
        <div>
          <h3 className={styles.title}>{title}</h3>
          {subtitle && <p className={styles.subtitle}>{subtitle}</p>}
        </div>
        {!isLoading && !isEmpty && !errorMessage && (
          <button
            type="button"
            className={styles.toggleBtn}
            aria-expanded={showDataSummary}
            onClick={() => setShowDataSummary((prev) => !prev)}
          >
            {showDataSummary ? "View Chart" : "View Data Summary"}
          </button>
        )}
      </header>

      <div className={styles.body}>
        {isLoading ? (
          <div className={styles.skeleton} role="status" aria-label={`Loading ${title}`}>
            <span className="sr-only">Loading {title}</span>
          </div>
        ) : errorMessage ? (
          <div className={styles.errorBox} role="alert">
            <p>{errorMessage}</p>
            {onRetry && (
              <button type="button" className={styles.retryBtn} onClick={onRetry}>
                Retry Chart
              </button>
            )}
          </div>
        ) : isEmpty ? (
          <div className={styles.emptyState}>
            <p className={styles.emptyTitle}>{emptyTitle}</p>
            <p className={styles.emptyBody}>{emptyBody}</p>
          </div>
        ) : showDataSummary ? (
          <div className={styles.tableWrap}>
            <table className={styles.summaryTable}>
              <thead>
                <tr>
                  {summaryColumns.map((col) => (
                    <th key={col} scope="col">
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {summaryRows.map((row) => (
                  <tr key={row.label}>
                    <th scope="row" className="mono-num">
                      {row.label}
                    </th>
                    {row.values.map((val, idx) => (
                      <td key={idx} className="mono-num">
                        {val}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          children
        )}
      </div>
    </section>
  );
};