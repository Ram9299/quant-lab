export function formatUtcTimestamp(iso: string | null | undefined, includeMs = false): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  const yyyy = d.getUTCFullYear();
  const mm = String(d.getUTCMonth() + 1).padStart(2, "0");
  const dd = String(d.getUTCDate()).padStart(2, "0");
  const hh = String(d.getUTCHours()).padStart(2, "0");
  const min = String(d.getUTCMinutes()).padStart(2, "0");
  const sec = String(d.getUTCSeconds()).padStart(2, "0");
  const ms = includeMs ? `.${String(d.getUTCMilliseconds()).padStart(3, "0")}` : "";
  return `${yyyy}-${mm}-${dd} ${hh}:${min}:${sec}${ms} UTC`;
}

export function formatUtcTimeOnly(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return `${d.toISOString().slice(11, 19)} UTC`;
}

export function formatSignedPct(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(2)}%`;
}

export function formatBps(value: number | null | undefined, signed = false): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const sign = signed && value > 0 ? "+" : "";
  return `${sign}${value.toFixed(1)} bps`;
}

export function formatRatio(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toFixed(2);
}

export function formatCurrency(value: number | null | undefined, decimals = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const sign = value < 0 ? "-" : "";
  return `${sign}$${Math.abs(value).toFixed(decimals)}`;
}

export function formatRelativeAge(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || seconds < 0) return "—";
  if (seconds < 60) return `${Math.round(seconds)}s ago`;
  const mins = Math.floor(seconds / 60);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  return `${hrs}h ${mins % 60}m ago`;
}

/** Verifies fill cost accounting within the PRD 1e-6 USD tolerance. */
export function isCostReconciled(params: {
  side: "BUY" | "SELL";
  qty: number;
  signalPrice: number;
  fillPrice: number;
  spreadCost: number;
  slippageCost: number;
}): boolean {
  const direction = params.side === "BUY" ? 1 : -1;
  const impliedExecutionCost = direction * (params.fillPrice - params.signalPrice) * params.qty;
  const itemizedExecutionCost = params.spreadCost + params.slippageCost;
  return Math.abs(impliedExecutionCost - itemizedExecutionCost) < 1e-6;
}