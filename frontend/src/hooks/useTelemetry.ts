import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { apiFetch } from "../api/client";
import {
  StrategiesResponseSchema,
  TelemetryDtoSchema,
  TradesResponseSchema,
} from "../api/schemas";
import type { TelemetryWindow } from "../api/schemas";
import {
  adaptStrategy,
  adaptTelemetry,
  adaptTrades,
} from "../api/adapters";
import type { StrategyViewModel } from "../api/adapters";

export function useStrategies() {
  return useQuery({
    queryKey: ["strategies"],
    queryFn: async () => {
      const raw = await apiFetch<unknown>("/api/v1/strategies");
      return StrategiesResponseSchema.parse(raw).strategies.map(adaptStrategy);
    },
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
}

export function useStrategyTelemetry(
  strategyId: string,
  window: TelemetryWindow,
  strategyMeta?: StrategyViewModel
) {
  return useQuery({
    queryKey: ["telemetry", strategyId, window],
    enabled: Boolean(strategyId),
    queryFn: async () => {
      const raw = await apiFetch<unknown>(
        `/api/v1/strategies/${encodeURIComponent(strategyId)}/telemetry?window=${window}`
      );
      return adaptTelemetry(TelemetryDtoSchema.parse(raw), strategyMeta);
    },
    placeholderData: keepPreviousData,
    staleTime: 15_000,
    refetchInterval: 30_000,
  });
}

export function useStrategyTrades(
  strategyId: string,
  params: { limit?: number; cursor?: string } = {}
) {
  const qs = new URLSearchParams();
  if (params.limit) qs.set("limit", String(params.limit));
  if (params.cursor) qs.set("cursor", params.cursor);

  return useQuery({
    queryKey: ["trades", strategyId, params.limit ?? 50, params.cursor ?? null],
    enabled: Boolean(strategyId),
    queryFn: async () => {
      const querySuffix = qs.toString() ? `?${qs.toString()}` : "";
      const raw = await apiFetch<unknown>(
        `/api/v1/strategies/${encodeURIComponent(strategyId)}/trades${querySuffix}`
      );
      return adaptTrades(TradesResponseSchema.parse(raw));
    },
    staleTime: 15_000,
  });
}