import React, { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import type { TelemetryWindow } from "../api/schemas";
import { useStrategies, useStrategyTelemetry, useStrategyTrades } from "../hooks/useTelemetry";
import { TopNav } from "../components/layout/TopNav";
import { SystemStatusBanner } from "../components/layout/SystemStatusBanner";
import { KpiCard } from "../components/KpiCard";
import { TelemetryChartCard } from "../components/charts/TelemetryChartCard";
import { PnlOverlayChart } from "../components/charts/PnlOverlayChart";
import { RollingSharpeChart } from "../components/charts/RollingSharpeChart";
import { DrawdownChart } from "../components/charts/DrawdownChart";
import { SlippageHistogramChart } from "../components/charts/SlippageHistogramChart";
import { MethodologyModal } from "../components/MethodologyModal";
import {
  formatBps,
  formatCurrency,
  formatRatio,
  formatRelativeAge,
  formatSignedPct,
  formatUtcTimestamp,
} from "../utils/formatters";
import styles from "./StrategyOverviewPage.module.css";

const WINDOWS: { label: string; value: TelemetryWindow }[] = [
  { label: "7D", value: "7d" },
  { label: "30D", value: "30d" },
  { label: "90D", value: "90d" },
  { label: "All", value: "all" },
];

export const StrategyOverviewPage: React.FC = () => {
  const { id = "" } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [modalOpen, setModalOpen] = useState(false);

  const rawWindow = searchParams.get("window") as TelemetryWindow | null;
  const activeWindow: TelemetryWindow =
    rawWindow && ["7d", "30d", "90d", "all"].includes(rawWindow) ? rawWindow : "30d";

  const strategiesQuery = useStrategies();
  const activeStrategy = strategiesQuery.data?.find((s) => s.strategyId === id);

  const telemetryQuery = useStrategyTelemetry(id, activeWindow, activeStrategy);
  const recentTradesQuery = useStrategyTrades(id, { limit: 5 });

  const telemetry = telemetryQuery.data;
  const isCachedFallback = telemetryQuery.isError && Boolean(telemetry);

  const handleWindowChange = (win: TelemetryWindow) => {
    setSearchParams({ window: win }, { replace: true });
  };

  const sharpePoints = telemetry?.rollingSharpe.filter((p) => p.sharpe !== null) ?? [];
  const sharpeWarmupInsufficient = !telemetryQuery.isLoading && sharpePoints.length < 5;

  const pnlTone =
    telemetry?.summaryKpis.liveCumReturnPct == null
      ? "neutral"
      : telemetry.summaryKpis.liveCumReturnPct >= 0
      ? "positive"
      : "negative";

  return (
    <div className={styles.shell}>
      <TopNav
        strategies={strategiesQuery.data ?? []}
        strategiesLoading={strategiesQuery.isLoading}
        strategiesError={strategiesQuery.isError}
        onRetryStrategies={() => strategiesQuery.refetch()}
        activeStrategyId={id}
        onSelectStrategy={(nextId) => navigate(`/strategies/${nextId}?window=${activeWindow}`)}
        windows={WINDOWS}
        activeWindow={activeWindow}
        onSelectWindow={handleWindowChange}
        onOpenMethodology={() => setModalOpen(true)}
      />

      {telemetry && (
        <SystemStatusBanner
          killSwitchActive={telemetry.health.killSwitchActive}
          killSwitchReason={telemetry.health.killSwitchReason}
          intradayDrawdownPct={telemetry.summaryKpis.currentDrawdownPct}
          drawdownLimitPct={telemetry.health.drawdownLimitPct}
          isStale={telemetry.health.isStale}
          heartbeatAgeSec={telemetry.health.heartbeatAgeSec}
          lastHeartbeatUtc={telemetry.health.lastHeartbeatUtc}
          isShowingCachedError={isCachedFallback}
          onRetry={() => telemetryQuery.refetch()}
        />
      )}

      <main className={styles.main}>
        <header className={styles.pageHeader}>
          <div>
            <h1 className={styles.title}>{activeStrategy?.name ?? id}</h1>
            <p className={styles.subheader}>
              Comparing live Alpaca Paper execution against out-of-sample backtest assumptions. All
              timestamps in UTC.
            </p>
          </div>
          {activeStrategy?.backtestBaseline?.gitCommitSha && (
            <span className={`mono-num ${styles.commitBadge}`}>
              Commit {activeStrategy.backtestBaseline.gitCommitSha.slice(0, 7)}
            </span>
          )}
        </header>

        {telemetryQuery.isError && !telemetry ? (
          <div className={styles.fatalError} role="alert">
            <span>
              Unable to reach the telemetry service (<code>/api/v1/strategies/{id}/telemetry</code>
              ). Verify the FastAPI container is running or retry.
            </span>
            <button type="button" onClick={() => telemetryQuery.refetch()}>
              Retry
            </button>
          </div>
        ) : (
          <>
            <section className={styles.kpiGrid} aria-label="Strategy Key Performance Indicators">
              <KpiCard
                label="Live vs. Backtest PnL"
                value={formatSignedPct(telemetry?.summaryKpis.liveCumReturnPct)}
                sublabel={
                  telemetry?.summaryKpis.backtestExpectedReturnPct != null
                    ? `vs. ${formatSignedPct(telemetry.summaryKpis.backtestExpectedReturnPct)} expected`
                    : "Awaiting fills"
                }
                tone={pnlTone}
                isLoading={telemetryQuery.isLoading}
                isError={telemetryQuery.isError && !telemetry}
              />
              <KpiCard
                label="Rolling 30D Sharpe"
                value={formatRatio(telemetry?.summaryKpis.rolling30dSharpe)}
                sublabel={
                  telemetry?.summaryKpis.backtestSharpeCiLow != null
                    ? `95% CI [${formatRatio(telemetry.summaryKpis.backtestSharpeCiLow)}, ${formatRatio(telemetry.summaryKpis.backtestSharpeCiHigh)}]`
                    : "Pending warm-up"
                }
                isLoading={telemetryQuery.isLoading}
                isError={telemetryQuery.isError && !telemetry}
              />
              <KpiCard
                label="Current / Kill-Switch DD"
                value={formatSignedPct(telemetry?.summaryKpis.currentDrawdownPct)}
                sublabel={`-${Math.abs(telemetry?.health.drawdownLimitPct ?? 3.0).toFixed(2)}% limit`}
                isLoading={telemetryQuery.isLoading}
                isError={telemetryQuery.isError && !telemetry}
              />
              <KpiCard
                label="Realized vs. Expected Slippage"
                value={formatBps(telemetry?.summaryKpis.meanRealizedSlippageBps)}
                sublabel={`vs. ${formatBps(telemetry?.summaryKpis.meanExpectedSlippageBps)} expected`}
                isLoading={telemetryQuery.isLoading}
                isError={telemetryQuery.isError && !telemetry}
              />
              <KpiCard
                label="Broker Heartbeat"
                value={formatRelativeAge(telemetry?.health.heartbeatAgeSec)}
                sublabel={formatUtcTimestamp(telemetry?.health.lastHeartbeatUtc)}
                isLoading={telemetryQuery.isLoading}
                isError={telemetryQuery.isError && !telemetry}
              />
            </section>

            <section className={styles.chartGrid} aria-label="Telemetry Charts">
              <TelemetryChartCard
                title="Cumulative PnL Overlay"
                subtitle="Live Paper (solid) vs. Backtest Baseline (dashed)"
                isLoading={telemetryQuery.isLoading}
                isEmpty={!telemetry?.pnlOverlay.length}
                emptyTitle="No paper fills recorded yet"
                emptyBody="This strategy is connected to Alpaca Paper and listening for signals. Fills will appear here within 2 seconds of execution."
                summaryColumns={["Timestamp (UTC)", "Live Paper", "Backtest", "Drift"]}
                summaryRows={(telemetry?.pnlOverlay.slice(-10) ?? []).map((p) => ({
                  label: formatUtcTimestamp(p.tsUtc),
                  values: [
                    formatSignedPct(p.liveCumReturnPct),
                    formatSignedPct(p.backtestExpectedReturnPct),
                    formatSignedPct(p.liveCumReturnPct - p.backtestExpectedReturnPct),
                  ],
                }))}
              >
                <PnlOverlayChart data={telemetry?.pnlOverlay ?? []} />
              </TelemetryChartCard>

              <TelemetryChartCard
                title="Rolling 30-Day Sharpe Ratio"
                subtitle="Live rolling Sharpe against Backtest 95% confidence band"
                isLoading={telemetryQuery.isLoading}
                isEmpty={sharpeWarmupInsufficient}
                emptyTitle="Rolling 30-day Sharpe pending"
                emptyBody="At least 5 active trading days are required to plot a stable rolling Sharpe curve. Check back after the initial warm-up period."
                summaryColumns={["Timestamp (UTC)", "Live 30D Sharpe", "Backtest 95% CI"]}
                summaryRows={sharpePoints.slice(-10).map((p) => ({
                  label: formatUtcTimestamp(p.tsUtc),
                  values: [
                    formatRatio(p.sharpe),
                    `[${formatRatio(p.ciLow)}, ${formatRatio(p.ciHigh)}]`,
                  ],
                }))}
              >
                <RollingSharpeChart data={sharpePoints} />
              </TelemetryChartCard>

              <TelemetryChartCard
                title="Underwater Drawdown"
                subtitle={`Shaded drawdown curve with -${Math.abs(telemetry?.health.drawdownLimitPct ?? 3.0).toFixed(1)}% kill-switch threshold`}
                isLoading={telemetryQuery.isLoading}
                isEmpty={!telemetry?.underwaterDrawdown.length}
                emptyTitle="No drawdown series recorded yet"
                emptyBody="Drawdown tracking starts once the first mark-to-market snapshot is persisted."
                summaryColumns={["Timestamp (UTC)", "Live Drawdown"]}
                summaryRows={(telemetry?.underwaterDrawdown.slice(-10) ?? []).map((p) => ({
                  label: formatUtcTimestamp(p.tsUtc),
                  values: [formatSignedPct(p.drawdownPct)],
                }))}
              >
                <DrawdownChart
                  data={telemetry?.underwaterDrawdown ?? []}
                  thresholdPct={telemetry?.health.drawdownLimitPct ?? 3.0}
                />
              </TelemetryChartCard>

              <TelemetryChartCard
                title="Execution Slippage Distribution"
                subtitle="Expected (hatched outline) vs. Realized (solid) slippage in basis points"
                isLoading={telemetryQuery.isLoading}
                isEmpty={!telemetry?.slippageDistribution.bins.length}
                emptyTitle="No slippage samples yet"
                emptyBody="Slippage distribution populates automatically after paper fills are recorded."
                summaryColumns={["Bucket (bps)", "Expected Fills", "Realized Fills"]}
                summaryRows={(telemetry?.slippageDistribution.bins ?? []).map((b) => ({
                  label: b.bucketBps,
                  values: [String(b.expectedCount), String(b.realizedCount)],
                }))}
              >
                {telemetry && <SlippageHistogramChart distribution={telemetry.slippageDistribution} />}
              </TelemetryChartCard>
            </section>

            <section className={styles.recentFills} aria-label="Recent Paper Fills">
              <div className={styles.recentHeader}>
                <h2>Recent Fills</h2>
                <Link to={`/strategies/${id}/trades`} className={styles.ledgerLink}>
                  View Full Execution Ledger →
                </Link>
              </div>
              {recentTradesQuery.data?.items.length ? (
                <div className={styles.tableScroll}>
                  <table className={styles.previewTable}>
                    <thead>
                      <tr>
                        <th>Fill Time (UTC)</th>
                        <th>Symbol</th>
                        <th>Side</th>
                        <th>Qty</th>
                        <th>Signal Price</th>
                        <th>Fill Price</th>
                        <th>Realized Slippage</th>
                      </tr>
                    </thead>
                    <tbody>
                      {recentTradesQuery.data.items.map((t) => (
                        <tr key={t.fillId}>
                          <td className="mono-num">{formatUtcTimestamp(t.filledAtUtc)}</td>
                          <td className="mono-num">{t.symbol}</td>
                          <td>{t.side}</td>
                          <td className="mono-num">{t.qty}</td>
                          <td className="mono-num">{formatCurrency(t.signalPrice)}</td>
                          <td className="mono-num">{formatCurrency(t.fillPrice)}</td>
                          <td className="mono-num">{formatBps(t.realizedSlipBps)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className={styles.muted}>No paper fills recorded yet.</p>
              )}
            </section>
          </>
        )}
      </main>

      <MethodologyModal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        drawdownLimitPct={telemetry?.health.drawdownLimitPct ?? 3.0}
        heartbeatTimeoutSec={telemetry?.health.heartbeatTimeoutSec ?? 60}
      />
    </div>
  );
};