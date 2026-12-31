import { defineConfig } from "@playwright/test";
export default defineConfig({
  testMatch: "**/*.spec.ts",
  workers: 1,
  use: { baseURL: "http://127.0.0.1:3101", browserName: "chromium" },
  webServer: [3101, 3102, 3103, 3104, 3105, 3106].map((port) => ({
    command: "cd ../backend && .venv/bin/python -m tests.server " + port,
    url: "http://127.0.0.1:" + port + "/health",
    reuseExistingServer: false,
  })),
});
