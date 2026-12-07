import { defineConfig } from "@playwright/test";

// End-to-end tests run the real API against a disposable database
// (agora_e2e) and the web app through the Vite dev server.
const repoRoot = new URL("../..", import.meta.url).pathname;
export const E2E_DATABASE_URL =
  process.env.AGORA_E2E_DATABASE_URL ?? "postgresql+psycopg://agora@localhost:5434/agora_e2e";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  use: { baseURL: "http://localhost:5174", trace: "retain-on-failure" },
  webServer: [
    {
      // Reset the disposable database, then start the API against it.
      command: `uv run python scripts/reset_database.py ${E2E_DATABASE_URL} && uv run agora serve --port 8100`,
      cwd: repoRoot,
      url: "http://127.0.0.1:8100/healthz",
      env: {
        AGORA__DATABASE__URL: E2E_DATABASE_URL,
        AGORA__SERVER__WEB_ORIGIN: "http://localhost:5174",
        AGORA__SERVER__LOG_LEVEL: "WARNING",
        // The demo pull requests do not exist on GitHub; the API tests cover verification.
        AGORA__BOUNTIES__VERIFY_PULL_REQUESTS: "false",
      },
      reuseExistingServer: false,
    },
    {
      command: "pnpm exec vite --port 5174 --strictPort",
      url: "http://localhost:5174",
      env: { AGORA_API_URL: "http://127.0.0.1:8100" },
      reuseExistingServer: false,
    },
  ],
});
