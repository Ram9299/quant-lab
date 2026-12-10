import { render } from "@testing-library/react";
import { screen } from "@testing-library/dom";
import userEvent from "@testing-library/user-event";
import { axe } from "vitest-axe";
import { describe, expect, it, vi } from "vitest";
import { SystemStatusBanner } from "../layout/SystemStatusBanner";

describe("SystemStatusBanner (PRD Story 4.2 & WCAG 2.1 AA)", () => {
  it("renders nothing when healthy and heartbeat <= 5 min", () => {
    const { container } = render(
      <SystemStatusBanner
        killSwitchActive={false}
        killSwitchReason={null}
        intradayDrawdownPct={-0.42}
        drawdownLimitPct={3.0}
        isStale={false}
        heartbeatAgeSec={42}
        lastHeartbeatUtc="2026-12-08T14:32:05Z"
      />
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("renders amber Data Stale banner with polite status role when >5m lag", async () => {
    const { container } = render(
      <SystemStatusBanner
        killSwitchActive={false}
        killSwitchReason={null}
        intradayDrawdownPct={-0.42}
        drawdownLimitPct={3.0}
        isStale={true}
        heartbeatAgeSec={420}
        lastHeartbeatUtc="2026-12-08T14:25:00Z"
      />
    );
    const banner = screen.getByRole("status");
    expect(banner).toHaveAttribute("aria-live", "polite");
    expect(banner).toHaveTextContent(
      /Data Stale: Last broker heartbeat received 7m ago \(14:25:00 UTC\)/
    );
    expect(await axe(container)).toHaveNoViolations();
  });

  it("prioritizes red Kill-Switch assertive alert on drawdown breach", async () => {
    const { container } = render(
      <SystemStatusBanner
        killSwitchActive={true}
        killSwitchReason="Intraday drawdown -3.12% breached limit -3.00%."
        intradayDrawdownPct={-3.12}
        drawdownLimitPct={3.0}
        isStale={true}
        heartbeatAgeSec={420}
        lastHeartbeatUtc="2026-12-08T14:31:10Z"
      />
    );
    const alert = screen.getByRole("alert");
    expect(alert).toHaveAttribute("aria-live", "assertive");
    expect(alert).toHaveTextContent(/Intraday drawdown reached -3.12% \(limit: -3.00%\)/);
    expect(await axe(container)).toHaveNoViolations();
  });

  it("renders cached-snapshot banner with working Retry action", async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    render(
      <SystemStatusBanner
        killSwitchActive={false}
        killSwitchReason={null}
        intradayDrawdownPct={-0.42}
        drawdownLimitPct={3.0}
        isStale={false}
        heartbeatAgeSec={20}
        lastHeartbeatUtc="2026-12-08T14:32:05Z"
        isShowingCachedError={true}
        onRetry={onRetry}
      />
    );
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});