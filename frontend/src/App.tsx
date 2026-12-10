import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ThemeProvider } from "./context/ThemeContext";
import { StrategyRedirectPage } from "./pages/StrategyRedirectPage";
import { StrategyOverviewPage } from "./pages/StrategyOverviewPage";
import { TradesAuditPage } from "./pages/TradesAuditPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<StrategyRedirectPage />} />
            <Route path="/strategies/:id" element={<StrategyOverviewPage />} />
            <Route path="/strategies/:id/trades" element={<TradesAuditPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </QueryClientProvider>
    </ThemeProvider>
  );
};

export default App;