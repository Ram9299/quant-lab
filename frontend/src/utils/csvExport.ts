import type { TradeItemViewModel } from "../api/adapters";

function escapeCsvCell(value: string | number | null | undefined): string {
  const str = value === null || value === undefined ? "" : String(value);
  if (/[",\n\r]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

export function exportTradesToCsv(trades: TradeItemViewModel[], filename: string): void {
  const headers = [
    "fill_id",
    "order_id",
    "filled_at_utc",
    "symbol",
    "side",
    "qty",
    "signal_price",
    "fill_price",
    "expected_slip_bps",
    "realized_slip_bps",
    "spread_cost_usd",
    "slippage_cost_usd",
    "commission_cost_usd",
    "total_cost_usd",
  ];

  const rows = trades.map((t) =>
    [
      t.fillId,
      t.orderId,
      t.filledAtUtc,
      t.symbol,
      t.side,
      t.qty,
      t.signalPrice,
      t.fillPrice,
      t.expectedSlipBps,
      t.realizedSlipBps,
      t.spreadCost,
      t.slippageCost,
      t.commissionCost,
      t.spreadCost + t.slippageCost + t.commissionCost,
    ]
      .map(escapeCsvCell)
      .join(",")
  );

  const csvContent = [headers.join(","), ...rows].join("\r\n");
  const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);

  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  URL.revokeObjectURL(url);
}