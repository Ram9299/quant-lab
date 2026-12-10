import React from "react";
import styles from "./KpiCard.module.css";

export interface KpiCardProps {
  label: string;
  value: string;
  sublabel: string;
  tone?: "neutral" | "positive" | "negative";
  isLoading?: boolean;
  isError?: boolean;
}

export const KpiCard: React.FC<KpiCardProps> = ({
  label,
  value,
  sublabel,
  tone = "neutral",
  isLoading = false,
  isError = false,
}) => {
  const toneClass =
    tone === "positive" ? styles.positive : tone === "negative" ? styles.negative : "";

  return (
    <article className={styles.card}>
      <span className={styles.label}>{label}</span>
      {isLoading ? (
        <>
          <div className={styles.skeletonValue} aria-hidden="true" />
          <div className={styles.skeletonSub} aria-hidden="true" />
        </>
      ) : (
        <>
          <span className={`mono-num ${styles.value} ${toneClass}`}>
            {isError ? "—" : value}
          </span>
          <span className={`mono-num ${styles.sublabel}`}>
            {isError ? "Unavailable" : sublabel}
          </span>
        </>
      )}
    </article>
  );
};