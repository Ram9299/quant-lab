import { describe, expect, it } from "vitest";
import {
  formatBps,
  formatRatio,
  formatRelativeAge,
  formatSignedPct,
  formatUtcTimestamp,
  isCostReconciled,
} from "../formatters";

describe("formatters & cost accounting (PRD Story 2.2 & 4.2)", () => {
  it("formats UTC timestamps deterministically", () => {
    expect(formatUtcTimestamp("2026-12-08T14:32:05.412Z")).toBe("2026-12-08 14:32:05 UTC");
    expect(formatUtcTimestamp("2026-12-08T14:32:05.412Z", true)).toBe("2026-12-08 14:32:05.412 UTC");
    expect(formatUtcTimestamp(null)).toBe("—");
  });

  it("formats signed percentages, bps, ratios, and relative heartbeat age", () => {
    expect(formatSignedPct(4.214)).toBe("+4.21%");
    expect(formatSignedPct(-1.84)).toBe("-1.84%");
    expect(formatBps(4.82)).toBe("4.8 bps");
    expect(formatBps(1.3, true)).toBe("+1.3 bps");
    expect(formatRatio(1.423)).toBe("1.42");
    expect(formatRelativeAge(42)).toBe("42s ago");
    expect(formatRelativeAge(420)).toBe("7m ago");
  });

  it("verifies BUY and SELL fill cost reconciliation within 1e-6 USD", () => {
    expect(
      isCostReconciled({
        side: "BUY",
        qty: 100,
        signalPrice: 62.4,
        fillPrice: 62.42,
        spreadCost: 1.0,
        slippageCost: 1.0,
      })
    ).toBe(true);

    expect(
      isCostReconciled({
        side: "SELL",
        qty: 100,
        signalPrice: 155.0,
        fillPrice: 154.97,
        spreadCost: 1.5,
        slippageCost: 1.5,
      })
    ).toBe(true);

    expect(
      isCostReconciled({
        side: "BUY",
        qty: 100,
        signalPrice: 62.4,
        fillPrice: 62.42,
        spreadCost: 0.5,
        slippageCost: 0.5,
      })
    ).toBe(false);
  });
});