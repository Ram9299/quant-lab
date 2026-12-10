import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const MOCK_STRATEGIES = {
  strategies: [
    {
      strategy_id: "pairs-coint-v1",
      name: "Study 1: Cointegrated Equities Pairs",
      study_number: 1,
      status: "PAPER_ACTIVE",
      kill_switch_active: false,
      kill_switch_reason: null,
      last_heartbeat_utc: "2026-12-08T14:32:00Z",
      is_stale: false,
      backtest_baseline: {
        run_id: "0193a5c2-7f10-7b2a-91d0-4a8e2c91b102",
        git_commit_sha: "a91f3c8d1234",
        cagr: 0.142,
        sharpe: 1.68,
        max_drawdown: -0.064,
        cost_drag_pct: 0.112,
      },
      live_summary: {
        net_pnl_usd: 1842.5,
        intraday_dd_pct: -0.42,
        rolling_30d_sharpe: 1.54,
      },
    },
  ],
};

const MOCK_TELEMETRY = {
  strategy_id: "pairs-coint-v1",
  window: "30d",
  last_heartbeat_utc: "2026-12-08T14:32:00Z",
  heartbeat_age_sec: 30,
  is_stale: false,
  drawdown_alert_threshold_pct: -3.0,
  pnl_overlay: [
    { ts_utc: "2026-12-01T21:00:00Z", live_cum_return_pct: 0.4, backtest_expected_return_pct: 0.45 },
    { ts_utc: "2026-12-02T21:00:00Z", live_cum_return_pct: 0.9, backtest_expected_return_pct: 0.95 },
    { ts_utc: "2026-12-03T21:00:00Z", live_cum_return_pct: 1.3, backtest_expected_return_pct: 1.4 },
    { ts_utc: "2026-12-04T21:00:00Z", live_cum_return_pct: 1.6, backtest_expected_return_pct: 1.7 },
    { ts_utc: "2026-12-05T21:00:00Z", live_cum_return_pct: 1.84, backtest_expected_return_pct: 1.92 },
  ],
  rolling_sharpe: [
    { ts_utc: "2026-12-01T21:00:00Z", sharpe: 1.45, ci_low: 1.1, ci_high: 1.9, backtest_sharpe: 1.68 },
    { ts_utc: "2026-12-02T21:00:00Z", sharpe: 1.48, ci_low: 1.1, ci_high: 1.9, backtest_sharpe: 1.68 },
    { ts_utc: "2026-12-03T21:00:00Z", sharpe: 1.5, ci_low: 1.1, ci_high: 1.9, backtest_sharpe: 1.68 },
    { ts_utc: "2026-12-04T21:00:00Z", sharpe: 1.52, ci_low: 1.1, ci_high: 1.9, backtest_sharpe: 1.68 },
    { ts_utc: "2026-12-05T21:00:00Z", sharpe: 1.54, ci_low: 1.12, ci_high: 1.96, backtest_sharpe: 1.68 },
  ],
  underwater_drawdown: [
    { ts_utc: "2026-12-01T21:00:00Z", drawdown_pct: -0.1 },
    { ts_utc: "2026-12-05T21:00:00Z", drawdown_pct: -0.42 },
  ],
  slippage_distribution: {
    mean_expected_bps: 2.5,
    mean_realized_bps: 3.1,
    p95_realized_bps: 6.4,
    bins: [
      { bucket_bps: "0-2", expected_count: 18, realized_count: 14 },
      { bucket_bps: "2-5", expected_count: 24, realized_count: 22 },
    ],
  },
};

const MOCK_TRADES = {
  strategy_id: "pairs-coint-v1",
  next_cursor: null,
  items: [
    {
      fill_id: "f-9081",
      order_id: "o-4412",
      symbol: "KO",
      side: "BUY",
      qty: 100.0,
      signal_price: 62.4,
      fill_price: 62.42,
      spread_cost: 1.0,
      slippage_cost: 1.0,
      commission_cost: 0.0,
      expected_slip_bps: 2.5,
      realized_slip_bps: 5.2,
      filled_at_utc: "2026-12-07T15:30:01.412Z",
    },
  ],
};

test.describe("Quant Lab Telemetry Dashboard — Critical Flows", () => {
  test.beforeEach(async ({ page }) => {
    await page.route("**/api/v1/strategies", (route) =>
      route.fulfill({ json: MOCK_STRATEGIES })
    );
    await page.route("**/api/v1/strategies/pairs-coint-v1/telemetry*", (route) =>
      route.fulfill({ json: MOCK_TELEMETRY })
    );
    await page.route("**/api/v1/strategies/pairs-coint-v1/trades*", (route) =>
      route.fulfill({ json: MOCK_TRADES })
    );
  });

  test("David (Desk Reviewer): audits all 4 charts, a11y table toggle, and WCAG 2.1 AA", async ({
    page,
  }) => {
    await page.goto("/strategies/pairs-coint-v1");

    await expect(page.getByRole("heading", { name: "Cumulative PnL Overlay" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Rolling 30-Day Sharpe Ratio" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Underwater Drawdown" })).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Execution Slippage Distribution" })
    ).toBeVisible();

    await page.getByRole("button", { name: "View Data Summary" }).first().click();
    await expect(page.getByRole("table").first()).toBeVisible();

    const a11yResults = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa"])
      .exclude(".js-plotly-plot")
      .analyze();
    expect(a11yResults.violations).toEqual([]);
  });

  test("Maya (Strategy Author): detects stale banner and inspects slippage outlier reconciliation", async ({
    page,
  }) => {
    await page.route("**/api/v1/strategies/pairs-coint-v1/telemetry*", (route) =>
      route.fulfill({
        json: { ...MOCK_TELEMETRY, is_stale: true, heartbeat_age_sec: 420 },
      })
    );

    await page.goto("/strategies/pairs-coint-v1");
    await expect(
      page.getByRole("status").filter({ hasText: "Data Stale:" })
    ).toBeVisible();

    await page.getByRole("link", { name: /View Full Execution Ledger/i }).click();
    await expect(page).toHaveURL(/\/strategies\/pairs-coint-v1\/trades/);

    await page.getByLabel(/Slippage Outliers/i).check();
    await page.getByRole("row", { name: /KO/ }).click();
    await expect(page.getByText("Reconciled <1e-6")).toBeVisible();
  });

  test("Responsive >=768px viewports have zero horizontal overflow", async ({ page }) => {
    for (const width of [768, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto("/strategies/pairs-coint-v1");
      const hasOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth > document.documentElement.clientWidth
      );
      expect(hasOverflow, `Horizontal overflow detected at ${width}px`).toBe(false);
    }
  });
});