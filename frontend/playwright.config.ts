import { defineConfig } from "@playwright/test";
export default defineConfig({
  testMatch: "**/*.spec.ts",
  workers: 1,
  use: { baseURL: "http://127.0.0.1:3101", browserName: "chromium" },
  webServer: {
    command: "cd ../backend && .venv/bin/python -m tests.server",
    url: "http://127.0.0.1:3101/health",
    reuseExistingServer: false,
  },
});
