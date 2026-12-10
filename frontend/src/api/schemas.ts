import { z } from "zod";

export type TelemetryWindow = "7d" | "30d" | "90d" | "all";

export const StrategyDtoSchema = z.object({
  strategy_id: z.string(),
  name: z.string(),
  study_number: z.number().int(),
  status: z.enum(["BACKTEST_ONLY", "PAPER_ACTIVE", "HALTED"]),
  kill_switch_active: z.boolean(),
  kill_switch_reason: z.string().nullable().optional(),
  last_heartbeat_utc: z.string().nullable(),
  is_stale: z.boolean(),
  backtest_baseline: z
    .object({
      run_id: z.string(),
      git_commit_sha: z.string(),
      cagr: z.number(),
      sharpe: z.number(),
      max_drawdown: z.number(),
      cost_drag_pct: z.number(),
    })
    .nullable()
    .optional(),
  live_summary: z
    .object({
      net_pnl_usd: z.number(),
      intraday_dd_pct: z.number(),
      rolling_30d_sharpe: z.number().nullable(),
    })
    .nullable()
    .optional(),
});

export const StrategiesResponseSchema = z.object({
  strategies: z.array(StrategyDtoSchema),
});

export const TelemetryDtoSchema = z.object({
  strategy_id: z.string(),
  window: z.enum(["7d", "30d", "90d", "all"]),
  last_heartbeat_utc: z.string().nullable(),
  heartbeat_age_sec: z.number().nullable().optional(),
  is_stale: z.boolean(),
  kill_switch_active: z.boolean().optional(),
  kill_switch_reason: z.string().nullable().optional(),
  heartbeat_timeout_sec: z.number().optional(),
  drawdown_alert_threshold_pct: z.number(),
  pnl_overlay: z.array(
    z.object({
      ts_utc: z.string(),
      live_cum_return_pct: z.number(),
      backtest_expected_return_pct: z.number(),
    })
  ),
  rolling_sharpe: z.array(
    z.object({
      ts_utc: z.string(),
      sharpe: z.number().nullable(),
      ci_low: z.number().nullable(),
      ci_high: z.number().nullable(),
      backtest_sharpe: z.number(),
    })
  ),
  underwater_drawdown: z.array(
    z.object({
      ts_utc: z.string(),
      drawdown_pct: z.number(),
    })
  ),
  slippage_distribution: z.object({
    mean_expected_bps: z.number().nullable(),
    mean_realized_bps: z.number().nullable(),
    p95_realized_bps: z.number().nullable(),
    bins: z.array(
      z.object({
        bucket_bps: z.string(),
        expected_count: z.number(),
        realized_count: z.number(),
      })
    ),
  }),
});

export const TradesResponseSchema = z.object({
  strategy_id: z.string(),
  next_cursor: z.string().nullable(),
  items: z.array(
    z.object({
      fill_id: z.string(),
      order_id: z.string(),
      symbol: z.string(),
      side: z.enum(["BUY", "SELL"]),
      qty: z.number(),
      signal_price: z.number(),
      fill_price: z.number(),
      spread_cost: z.number(),
      slippage_cost: z.number(),
      commission_cost: z.number(),
      expected_slip_bps: z.number(),
      realized_slip_bps: z.number(),
      filled_at_utc: z.string(),
      latency_ms: z.number().nullable().optional(),
    })
  ),
});