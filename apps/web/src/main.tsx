import "./styles.css";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router";

import { StepUpProvider } from "./features/founder/StepUp";
import { ThemeProvider } from "./features/themes/ThemeProvider";
import { applyTokens, cachedTheme } from "./lib/theme";
import { router } from "./routes";

// Apply the last theme before the first paint, so a reload never flashes.
const cached = cachedTheme();
if (cached) applyTokens(cached.tokens);

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});

const root = document.getElementById("root");
if (!root) throw new Error("missing #root");

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <StepUpProvider>
          <RouterProvider router={router} />
        </StepUpProvider>
      </ThemeProvider>
    </QueryClientProvider>
  </StrictMode>,
);
