import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import { useState } from "react";

import { RunStateProvider } from "./run-state";

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(() => new QueryClient());
  return (
    <QueryClientProvider client={queryClient}>
      <RunStateProvider>
        <BrowserRouter>{children}</BrowserRouter>
      </RunStateProvider>
    </QueryClientProvider>
  );
}
