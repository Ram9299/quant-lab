import React from "react";
import { Navigate } from "react-router-dom";
import { useStrategies } from "../hooks/useTelemetry";

export const StrategyRedirectPage: React.FC = () => {
  const { data, isLoading, isError, refetch } = useStrategies();

  if (isLoading) {
    return (
      <main style={{ padding: "32px", textAlign: "center" }}>
        <p>Loading paper-trading strategies…</p>
      </main>
    );
  }

  if (isError) {
    return (
      <main style={{ padding: "32px", maxWidth: "560px", margin: "48px auto" }} role="alert">
        <h1>Unable to reach Telemetry API</h1>
        <p>
          Verify the FastAPI server is running on your configured <code>VITE_API_BASE_URL</code>.
        </p>
        <button type="button" onClick={() => refetch()}>
          Retry
        </button>
      </main>
    );
  }

  const primary = data?.find((s) => s.status === "PAPER_ACTIVE") ?? data?.[0];

  if (!primary) {
    return (
      <main style={{ padding: "32px", textAlign: "center" }}>
        <h1>No paper strategies deployed</h1>
        <p>Register at least one strategy in the backend database to view telemetry.</p>
      </main>
    );
  }

  return <Navigate to={`/strategies/${primary.strategyId}`} replace />;
};