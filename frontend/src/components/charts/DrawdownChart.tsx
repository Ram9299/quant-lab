import React from "react";
import type { Data } from "plotly.js";
import { PlotlyWrapper, useChartPalette } from "./PlotlyWrapper";

export interface DrawdownPoint {
  tsUtc: string;
  drawdownPct: number;
}

export const DrawdownChart: React.FC<{ data: DrawdownPoint[]; thresholdPct: number }> = ({
  data,
  thresholdPct,
}) => {
  const palette = useChartPalette();
  const limit = -Math.abs(thresholdPct);

  const traces: Data[] = [
    {
      type: "scatter",
      mode: "lines",
      name: "Underwater Drawdown",
      x: data.map((d) => d.tsUtc),
      y: data.map((d) => d.drawdownPct),
      fill: "tozeroy",
      fillcolor: palette.ddFill,
      line: { color: palette.ddLine, width: 2 },
      hovertemplate: "Drawdown: %{y:.2f}%<extra></extra>",
    },
  ];

  return (
    <PlotlyWrapper
      data={traces}
      layout={{
        yaxis: { ticksuffix: "%" },
        shapes: [
          {
            type: "line",
            xref: "paper",
            x0: 0,
            x1: 1,
            y0: limit,
            y1: limit,
            line: { color: palette.killLine, width: 1.5, dash: "dot" },
          },
        ],
        annotations: [
          {
            xref: "paper",
            x: 0.99,
            xanchor: "right",
            y: limit,
            yanchor: "bottom",
            text: `Kill-Switch (${limit.toFixed(1)}%)`,
            showarrow: false,
            font: { color: palette.killLine, size: 11 },
          },
        ],
      }}
    />
  );
};