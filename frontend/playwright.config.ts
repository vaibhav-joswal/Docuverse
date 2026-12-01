import { defineConfig, devices } from "@playwright/test";

const external = process.env.DOCUMIND_TEST_URL;
const browser = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE;

export default defineConfig({
  testDir: "./tests",
  timeout: 90_000,
  expect: { timeout: 40_000 },
  workers: 1,
  use: {
    ...devices["Desktop Chrome"],
    baseURL: external ?? "http://localhost:3000",
    launchOptions: browser ? { executablePath: browser } : undefined,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  webServer: external ? undefined : [
    { command: "python -m uvicorn backend.main:app --port 8000", cwd: "..", url: "http://127.0.0.1:8000/readyz", timeout: 90_000 },
    { command: "npm run start", env: { HOSTNAME: "127.0.0.1" }, url: "http://localhost:3000", timeout: 90_000 },
  ],
});
