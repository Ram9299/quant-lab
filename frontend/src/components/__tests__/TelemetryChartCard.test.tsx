import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "vitest-axe";
import { describe, expect, it, vi } from "vitest";
import { TelemetryChartCard } from "../charts/TelemetryChartCard";

describe("TelemetryChartCard (States & Accessible Data Summary)", () => {
  it("toggles between chart view and accessible data summary table", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <TelemetryChartCard
        title="Cumulative PnL Overlay"
        isLoading={false}
        isEmpty={false}
        summaryColumns={["Timestamp (UTC)", "Live Paper", "Backtest"]}
        summaryRows={[
          { label: "2026-12-07 21:00:00 UTC", values: ["+1.84%", "+1.92%"] },
        ]}
      >
        <div data-testid="mock-plotly-chart">Chart Canvas</div>
      </TelemetryChartCard>
    );

    expect(screen.getByTestId("mock-plotly-chart")).toBeInTheDocument();

    const toggleBtn = screen.getByRole("button", { name: "View Data Summary" });
    await user.click(toggleBtn);

    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByText("+1.84%")).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("renders empty state copy when no data is available", () => {
    render(
      <TelemetryChartCard
        title="Rolling 30-Day Sharpe Ratio"
        isLoading={false}
        isEmpty={true}
        emptyTitle="Rolling 30-day Sharpe pending"
        emptyBody="At least 5 active trading days are required."
        summaryColumns={[]}
        summaryRows={[]}
      >
        <div>Chart</div>
      </TelemetryChartCard>
    );
    expect(screen.getByText("Rolling 30-day Sharpe pending")).toBeInTheDocument();
  });

  it("renders inline error state with Retry Chart button", async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    render(
      <TelemetryChartCard
        title="Underwater Drawdown"
        isLoading={false}
        isEmpty={false}
        errorMessage="Failed to load drawdown series"
        onRetry={onRetry}
        summaryColumns={[]}
        summaryRows={[]}
      >
        <div>Chart</div>
      </TelemetryChartCard>
    );
    await user.click(screen.getByRole("button", { name: "Retry Chart" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});