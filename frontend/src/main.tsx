import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import App from "@/App";
import { CabinetGate } from "@/components/auth/CabinetGate";
import "@/lib/theme";
import "@/index.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <CabinetGate>
          {(cabinet, panelContent, cabinetError) => (
            <App cabinet={cabinet} panelContent={panelContent} cabinetError={cabinetError} />
          )}
        </CabinetGate>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>
);
