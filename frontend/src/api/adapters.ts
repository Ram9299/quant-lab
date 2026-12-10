import type { z } from "zod";
import type {
  StrategyDtoSchema,
  TelemetryDtoSchema,
  TradesResponseSchema,
} from "./schemas";

const STUDY_SLUG_MAP: Record<number, string> = {
  1: "pairs-trading",
  2: "volatility-regimes",
  3: "l2-orderbook-imbalance",
  4: "hrp-allocation",
};

export type StrategyViewModel = ReturnType<typeof adaptStrategy>;
export type TelemetryViewModel = ReturnType<typeof adaptTelemetry>;
export type TradesViewModel = ReturnType<typeof adaptTrades>;
export type TradeItemViewModel = TradesViewModel["items"][number];

export function adaptStrategy(dto: z.infer<typeof StrategyDtoSchema>) {
  return {
    strategyId: dto.strategy_id,
    name: dto.name,
    studyNumber: dto.study_number,
    studySlug: STUDY_SLUG_MAP[dto.study_number] ?? "pairs-trading",
    status: dto.status,
    killSwitchActive: dto.kill_switch_active,
    killSwitchReason: dto.kill_switch_reason ?? null,
    lastHeartbeatUtc: dto.last_heartbeat_utc,
    isStale: dto.is_stale,
    backtestBaseline: dto.backtest_baseline
      ? {
          runId: dto.backtest_baseline.run_id,
          gitCommitSha: dto.backtest_baseline.git_commit_sha,
          cagr: dto.backtest_baseline.cagr,
          sharpe: dto.backtest_baseline.sharpe,
          maxDrawdown: dto.backtest_baseline.max_drawdown,
          costDragPct: dto.backtest_baseline.cost_drag_pct,
        }
      : null,
    liveSummary: dto.live_summary
      ? {
          netPnlUsd: dto.live_summary.net_pnl_usd,
          intradayDdPct: dto.live_summary.intraday_dd_pct,
          rolling30dSharpe: dto.live_summary.rolling_30d_sharpe,
        }
      : null,
  };
}

export function adaptTelemetry(
  dto: z.infer<typeof TelemetryDtoSchema>,
  strategyMeta?: StrategyViewModel
) {
  const latestPnl = dto.pnl_overlay.at(-1);
  const latestSharpe = dto.rolling_sharpe.at(-1);
  const latestDd = dto.underwater_drawdown.at(-1);

  const computedAgeSec =
    dto.heartbeat_age_sec ??
    (dto.last_heartbeat_utc
      ? Math.max(0, Math.floor((Date.now() - Date.parse(dto.last_heartbeat_utc)) / 1000))
      : null);

  return {
    strategyId: dto.strategy_id,
    window: dto.window,
    health: {
      lastHeartbeatUtc: dto.last_heartbeat_utc,
      heartbeatAgeSec: computedAgeSec,
      isStale: dto.is_stale || (computedAgeSec !== null && computedAgeSec > 300),
      killSwitchActive: dto.kill_switch_active ?? strategyMeta?.killSwitchActive ?? false,
      killSwitchReason: dto.kill_switch_reason ?? strategyMeta?.killSwitchReason ?? null,
      drawdownLimitPct: Math.abs(dto.drawdown_alert_threshold_pct),
      heartbeatTimeoutSec: dto.heartbeat_timeout_sec ?? 60,
    },
    summaryKpis: {
      liveCumReturnPct: latestPnl?.live_cum_return_pct ?? null,
      backtestExpectedReturnPct: latestPnl?.backtest_expected_return_pct ?? null,
      rolling30dSharpe:
        latestSharpe?.sharpe ?? strategyMeta?.liveSummary?.rolling30dSharpe ?? null,
      backtestSharpeCiLow: latestSharpe?.ci_low ?? null,
      backtestSharpeCiHigh: latestSharpe?.ci_high ?? null,
      currentDrawdownPct:
        latestDd?.drawdown_pct ?? strategyMeta?.liveSummary?.intradayDdPct ?? null,
      meanExpectedSlippageBps: dto.slippage_distribution.mean_expected_bps,
      meanRealizedSlippageBps: dto.slippage_distribution.mean_realized_bps,
    },
    pnlOverlay: dto.pnl_overlay.map((p) => ({
      tsUtc: p.ts_utc,
      liveCumReturnPct: p.live_cum_return_pct,
      backtestExpectedReturnPct: p.backtest_expected_return_pct,
    })),
    rollingSharpe: dto.rolling_sharpe.map((p) => ({
      tsUtc: p.ts_utc,
      sharpe: p.sharpe,
      ciLow: p.ci_low,
      ciHigh: p.ci_high,
      backtestSharpe: p.backtest_sharpe,
    })),
    underwaterDrawdown: dto.underwater_drawdown.map((p) => ({
      tsUtc: p.ts_utc,
      drawdownPct: p.drawdown_pct,
    })),
    slippageDistribution: {
      meanExpectedBps: dto.slippage_distribution.mean_expected_bps,
      meanRealizedBps: dto.slippage_distribution.mean_realized_bps,
      p95RealizedBps: dto.slippage_distribution.p95_realized_bps,
      bins: dto.slippage_distribution.bins.map((b) => ({
        bucketBps: b.bucket_bps,
        expectedCount: b.expected_count,
        realizedCount: b.realized_count,
      })),
    },
  };
}

export function adaptTrades(dto: z.infer<typeof TradesResponseSchema>) {
  return {
    strategyId: dto.strategy_id,
    nextCursor: dto.next_cursor,
    items: dto.items.map((t) => ({
      fillId: t.fill_id,
      orderId: t.order_id,
      symbol: t.symbol,
      side: t.side,
      qty: t.qty,
      signalPrice: t.signal_price,
      fillPrice: t.fill_price,
      spreadCost: t.spread_cost,
      slippageCost: t.slippage_cost,
      commissionCost: t.commission_cost,
      expectedSlipBps: t.expected_slip_bps,
      realizedSlipBps: t.realized_slip_bps,
      filledAtUtc: t.filled_at_utc,
      latencyMs: t.latency_ms ?? null,
    })),
  };
}