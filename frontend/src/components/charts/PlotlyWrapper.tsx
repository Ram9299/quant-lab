import React, { Suspense, lazy } from "react";
import type { Config, Data, Layout } from "plotly.js";
import { useTheme } from "../../context/ThemeContext";

const LazyPlot = lazy(async () => {
  const [plotlyModule, factoryModule] = await Promise.all([
    import("plotly.js-basic-dist-min"),
    import("react-plotly.js/factory"),
  ]);
  const createPlotlyComponent = factoryModule.default;
  return { default: createPlotlyComponent(plotlyModule.default) };
});

export interface PlotlyPalette {
  bgSurface: string;
  textPrimary: string;
  textSecondary: string;
  grid: string;
  live: string;
  baseline: string;
  ciFill: string;
  ddFill: string;
  ddLine: string;
  killLine: string;
  slipExpected: string;
  slipRealized: string;
}

export function useChartPalette(): PlotlyPalette {
  const { theme } = useTheme();
  if (theme === "light") {
    return {
      bgSurface: "#FFFFFF",
      textPrimary: "#0F172A",
      textSecondary: "#475569",
      grid: "rgba(100, 116, 139, 0.16)",
      live: "#1D4ED8",
      baseline: "#64748B",
      ciFill: "rgba(147, 197, 253, 0.20)",
      ddFill: "rgba(220, 38, 38, 0.15)",
      ddLine: "#DC2626",
      killLine: "#B91C1C",
      slipExpected: "#64748B",
      slipRealized: "#D97706",
    };
  }
  return {
    bgSurface: "#121821",
    textPrimary: "#F1F5F9",
    textSecondary: "#94A3B8",
    grid: "rgba(148, 163, 184, 0.14)",
    live: "#60A5FA",
    baseline: "#94A3B8",
    ciFill: "rgba(59, 130, 246, 0.18)",
    ddFill: "rgba(248, 113, 113, 0.18)",
    ddLine: "#F87171",
    killLine: "#FCA5A5",
    slipExpected: "#94A3B8",
    slipRealized: "#FBBF24",
  };
}

export interface PlotlyWrapperProps {
  data: Data[];
  layout?: Partial<Layout>;
}

export const PlotlyWrapper: React.FC<PlotlyWrapperProps> = ({ data, layout }) => {
  const palette = useChartPalette();

  const mergedLayout: Partial<Layout> = {
    autosize: true,
    height: 300,
    margin: { l: 52, r: 18, t: 16, b: 42 },
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    font: {
      family: '"JetBrains Mono", monospace',
      size: 11,
      color: palette.textSecondary,
    },
    hovermode: "x unified",
    hoverlabel: {
      bgcolor: palette.bgSurface,
      bordercolor: palette.baseline,
      font: { family: '"JetBrains Mono", monospace', size: 12, color: palette.textPrimary },
    },
    legend: {
      orientation: "h",
      y: 1.12,
      x: 0,
      font: { family: '"Inter", sans-serif', size: 12, color: palette.textSecondary },
    },
    ...layout,
    xaxis: {
      gridcolor: palette.grid,
      zeroline: false,
      ...layout?.xaxis,
    },
    yaxis: {
      gridcolor: palette.grid,
      zerolinecolor: palette.grid,
      ...layout?.yaxis,
    },
  };

  const config: Partial<Config> = {
    responsive: true,
    displaylogo: false,
    modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"],
  };

  return (
    <Suspense fallback={<div style={{ height: 300 }} aria-label="Loading chart" />}>
      <LazyPlot
        data={data}
        layout={mergedLayout}
        config={config}
        useResizeHandler
        style={{ width: "100%", height: "300px" }}
      />
    </Suspense>
  );
};