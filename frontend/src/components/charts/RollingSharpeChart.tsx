import React from "react";
import type { Data } from "plotly.js";
import { PlotlyWrapper, useChartPalette } from "./PlotlyWrapper";

export interface SharpePoint {
  tsUtc: string;
  sharpe: number | null;
  ciLow: number | null;
  ciHigh: number | null;
  backtestSharpe: number;
}

export const RollingSharpeChart: React.FC<{ data: SharpePoint[] }> = ({ data }) => {
  const palette = useChartPalette();
  const x = data.map((d) => d.tsUtc);

  const traces: Data[] = [
    {
      type: "scatter",
      mode: "lines",
      name: "95% CI Lower",
      x,
      y: data.map((d) => d.ciLow),
      line: { width: 0 },
      showlegend: false,
      hoverinfo: "skip",
    },
    {
      type: "scatter",
      mode: "lines",
      name: "Backtest 95% CI",
      x,
      y: data.map((d) => d.ciHigh),
      fill: "tonexty",
      fillcolor: palette.ciFill,
      line: { width: 0 },
      hovertemplate: "CI Upper: %{y:.2f}<extra></extra>",
    },
    {
      type: "scatter",
      mode: "lines",
      name: "Backtest Sharpe",
      x,
      y: data.map((d) => d.backtestSharpe),
      line: { color: palette.baseline, width: 1.5, dash: "dash" },
      hovertemplate: "Backtest: %{y:.2f}<extra></extra>",
    },
    {
      type: "scatter",
      mode: "lines",
      name: "Live 30D Sharpe",
      x,
      y: data.map((d) => d.sharpe),
      line: { color: palette.live, width: 2.5 },
      hovertemplate: "Rolling 30D Sharpe: %{y:.2f}<extra></extra>",
    },
  ];

  return <PlotlyWrapper data={traces} />;
};