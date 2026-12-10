import React, { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useStrategies, useStrategyTrades } from "../hooks/useTelemetry";
import { TopNav } from "../components/layout/TopNav";
import { MethodologyModal } from "../components/MethodologyModal";
import { exportTradesToCsv } from "../utils/csvExport";
import {
  formatBps,
  formatCurrency,
  formatUtcTimestamp,
  isCostReconciled,
} from "../utils/formatters";
import styles from "./TradesAuditPage.module.css";

export const TradesAuditPage: React.FC = () => {
  const { id = "" } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [symbolFilter, setSymbolFilter] = useState("");
  const [sideFilter, setSideFilter] = useState<"ALL" | "BUY" | "SELL">("ALL");
  const [outliersOnly, setOutliersOnly] = useState(false);
  const [expandedFillId, setExpandedFillId] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const strategiesQuery = useStrategies();
  const tradesQuery = useStrategyTrades(id, { limit: 100 });
  const allItems = tradesQuery.data?.items ?? [];

  const filteredTrades = useMemo(() => {
    const q = symbolFilter.trim().toUpperCase();
    return allItems.filter((t) => {
      if (q && !t.symbol.toUpperCase().includes(q)) return false;
      if (sideFilter !== "ALL" && t.side !== sideFilter) return false;
      if (outliersOnly && t.realizedSlipBps <= t.expectedSlipBps + 2.0) return false;
      return true;
    });
  }, [allItems, symbolFilter, sideFilter, outliersOnly]);

  const aggregates = useMemo(() => {
    return filteredTrades.reduce(
      (acc, t) => ({
        slippage: acc.slippage + t.slippageCost,
        spreadAndCommission: acc.spreadAndCommission + t.spreadCost + t.commissionCost,
      }),
      { slippage: 0, spreadAndCommission: 0 }
    );
  }, [filteredTrades]);

  const handleExport = () => {
    try {
      setExportError(null);
      exportTradesToCsv(filteredTrades, `${id}-trades.csv`);
    } catch {
      setExportError(
        "Trade ledger export failed. Try narrowing the date range or reloading the page."
      );
    }
  };

  return (
    <>
      <TopNav
        strategies={strategiesQuery.data ?? []}
        strategiesLoading={strategiesQuery.isLoading}
        strategiesError={strategiesQuery.isError}
        onRetryStrategies={() => strategiesQuery.refetch()}
        activeStrategyId={id}
        onSelectStrategy={(nextId) => navigate(`/strategies/${nextId}/trades`)}
        onOpenMethodology={() => setModalOpen(true)}
      />

      <main className={styles.container}>
        <header className={styles.header}>
          <Link to={`/strategies/${id}`} className={styles.backLink}>
            ← Telemetry Overview
          </Link>
          <h1>Execution Ledger &amp; Cost Audit</h1>
        </header>

        <section className={styles.filterBar} aria-label="Trade Filters">
          <label>
            <span className="sr-only">Filter by Symbol</span>
            <input
              type="search"
              placeholder="Filter symbol (e.g. KO)"
              value={symbolFilter}
              onChange={(e) => setSymbolFilter(e.target.value)}
            />
          </label>

          <label>
            <span className="sr-only">Filter by Side</span>
            <select
              aria-label="Filter by Side"
              value={sideFilter}
              onChange={(e) => setSideFilter(e.target.value as "ALL" | "BUY" | "SELL")}
            >
              <option value="ALL">All Sides</option>
              <option value="BUY">Buy</option>
              <option value="SELL">Sell</option>
            </select>
          </label>

          <label className={styles.checkbox}>
            <input
              type="checkbox"
              checked={outliersOnly}
              onChange={(e) => setOutliersOnly(e.target.checked)}
            />
            <span>Slippage Outliers (&gt; Expected + 2 bps)</span>
          </label>

          <button
            type="button"
            className={styles.exportBtn}
            onClick={handleExport}
            disabled={filteredTrades.length === 0}
          >
            Export CSV ({filteredTrades.length})
          </button>
        </section>

        {exportError && (
          <div role="alert" className={styles.inlineError}>
            {exportError}
          </div>
        )}

        <section className={styles.frictionStrip} aria-label="Friction Totals">
          <div className={styles.frictionCard}>
            <span>Total Fills</span>
            <strong className="mono-num">{filteredTrades.length}</strong>
          </div>
          <div className={styles.frictionCard}>
            <span>Cumulative Slippage Cost</span>
            <strong className="mono-num">{formatCurrency(aggregates.slippage)}</strong>
          </div>
          <div className={styles.frictionCard}>
            <span>Cumulative Spread + Commission</span>
            <strong className="mono-num">{formatCurrency(aggregates.spreadAndCommission)}</strong>
          </div>
        </section>

        <div className={styles.tableWrap}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Fill Time (UTC)</th>
                <th className={styles.stickyCol}>Symbol</th>
                <th>Side</th>
                <th>Qty</th>
                <th>Signal Price</th>
                <th>Fill Price</th>
                <th>Realized Slippage</th>
                <th>Total Cost (USD)</th>
                <th>Latency (ms)</th>
              </tr>
            </thead>
            <tbody>
              {tradesQuery.isLoading ? (
                <tr>
                  <td colSpan={9} className={styles.centerCell}>
                    Loading execution ledger…
                  </td>
                </tr>
              ) : tradesQuery.isError ? (
                <tr>
                  <td colSpan={9} className={styles.centerCell}>
                    Failed to load trades.{" "}
                    <button type="button" onClick={() => tradesQuery.refetch()}>
                      Reload Trades
                    </button>
                  </td>
                </tr>
              ) : filteredTrades.length === 0 ? (
                <tr>
                  <td colSpan={9} className={styles.centerCell}>
                    <p>No fills match your filters</p>
                    <button
                      type="button"
                      onClick={() => {
                        setSymbolFilter("");
                        setSideFilter("ALL");
                        setOutliersOnly(false);
                      }}
                    >
                      Clear filters
                    </button>
                  </td>
                </tr>
              ) : (
                filteredTrades.map((t) => {
                  const isExpanded = expandedFillId === t.fillId;
                  const reconciled = isCostReconciled({
                    side: t.side,
                    qty: t.qty,
                    signalPrice: t.signalPrice,
                    fillPrice: t.fillPrice,
                    spreadCost: t.spreadCost,
                    slippageCost: t.slippageCost,
                  });
                  const totalCost = t.spreadCost + t.slippageCost + t.commissionCost;

                  return (
                    <React.Fragment key={t.fillId}>
                      <tr
                        className={styles.clickableRow}
                        tabIndex={0}
                        aria-expanded={isExpanded}
                        onClick={() => setExpandedFillId(isExpanded ? null : t.fillId)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            setExpandedFillId(isExpanded ? null : t.fillId);
                          }
                        }}
                      >
                        <td className="mono-num">{formatUtcTimestamp(t.filledAtUtc, true)}</td>
                        <td className={`mono-num ${styles.stickyCol}`}>{t.symbol}</td>
                        <td>{t.side}</td>
                        <td className="mono-num">{t.qty}</td>
                        <td className="mono-num">{formatCurrency(t.signalPrice)}</td>
                        <td className="mono-num">{formatCurrency(t.fillPrice)}</td>
                        <td className="mono-num">{formatBps(t.realizedSlipBps)}</td>
                        <td className="mono-num">{formatCurrency(totalCost)}</td>
                        <td className="mono-num">
                          {t.latencyMs != null ? `${t.latencyMs} ms` : "—"}
                        </td>
                      </tr>
                      {isExpanded && (
                        <tr className={styles.drawerRow}>
                          <td colSpan={9}>
                            <div className={styles.drawerGrid}>
                              <div>
                                <strong>Order ID:</strong>{" "}
                                <span className="mono-num">{t.orderId}</span>
                              </div>
                              <div>
                                <strong>Spread Cost:</strong>{" "}
                                <span className="mono-num">{formatCurrency(t.spreadCost, 4)}</span>
                              </div>
                              <div>
                                <strong>Slippage Cost:</strong>{" "}
                                <span className="mono-num">
                                  {formatCurrency(t.slippageCost, 4)}
                                </span>
                              </div>
                              <div>
                                <strong>Commission:</strong>{" "}
                                <span className="mono-num">
                                  {formatCurrency(t.commissionCost, 4)}
                                </span>
                              </div>
                              <div>
                                <strong>Accounting Check:</strong>{" "}
                                <span className={reconciled ? styles.badgeOk : styles.badgeWarn}>
                                  {reconciled ? "Reconciled <1e-6" : "Variance Detected"}
                                </span>
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </main>

      <MethodologyModal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        drawdownLimitPct={3.0}
        heartbeatTimeoutSec={60}
      />
    </>
  );
};