import React from "react";
import type { Data } from "plotly.js";
import { PlotlyWrapper, useChartPalette } from "./PlotlyWrapper";

export interface SlippageDistribution {
  meanExpectedBps: number | null;
  meanRealizedBps: number | null;
  p95RealizedBps: number | null;
  bins: { bucketBps: string; expectedCount: number; realizedCount: number }[];
}

export const SlippageHistogramChart: React.FC<{ distribution: SlippageDistribution }> = ({
  distribution,
}) => {
  const palette = useChartPalette();
  const buckets = distribution.bins.map((b) => `${b.bucketBps} bps`);

  const traces: Data[] = [
    {
      type: "bar",
      name: "Expected Slippage",
      x: buckets,
      y: distribution.bins.map((b) => b.expectedCount),
      marker: {
        color: "rgba(0,0,0,0)",
        line: { color: palette.slipExpected, width: 2 },
        pattern: { shape: "/", fgcolor: palette.slipExpected },
      },
      hovertemplate: "Expected: %{y} fills<extra></extra>",
    },
    {
      type: "bar",
      name: "Realized Slippage",
      x: buckets,
      y: distribution.bins.map((b) => b.realizedCount),
      marker: { color: palette.slipRealized },
      opacity: 0.85,
      hovertemplate: "Realized: %{y} fills<extra></extra>",
    },
  ];

  return (
    <PlotlyWrapper
      data={traces}
      layout={{
        barmode: "group",
        yaxis: { title: { text: "Fills" } },
      }}
    />
  );
};