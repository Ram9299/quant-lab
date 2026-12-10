import React from "react";
import type { Data } from "plotly.js";
import { PlotlyWrapper, useChartPalette } from "./PlotlyWrapper";

export interface PnlPoint {
  tsUtc: string;
  liveCumReturnPct: number;
  backtestExpectedReturnPct: number;
}

export const PnlOverlayChart: React.FC<{ data: PnlPoint[] }> = ({ data }) => {
  const palette = useChartPalette();
  const x = data.map((d) => d.tsUtc);

  const traces: Data[] = [
    {
      type: "scatter",
      mode: "lines",
      name: "Live Paper",
      x,
      y: data.map((d) => d.liveCumReturnPct),
      line: { color: palette.live, width: 2.5 },
      hovertemplate: "Live Paper: %{y:+.2f}%<extra></extra>",
    },
    {
      type: "scatter",
      mode: "lines",
      name: "Backtest Baseline",
      x,
      y: data.map((d) => d.backtestExpectedReturnPct),
      line: { color: palette.baseline, width: 2, dash: "dash" },
      hovertemplate: "Backtest: %{y:+.2f}%<extra></extra>",
    },
  ];

  return (
    <PlotlyWrapper
      data={traces}
      layout={{
        yaxis: { ticksuffix: "%" },
      }}
    />
  );
};