import { defineConfig } from "@playwright/test";

// End-to-end smoke tests of the farmer app on a 360 px phone screen, in Kannada and English, against the real
// production build and API (`npm run e2e`). They read live prices, so a run needs internet; nothing is
// submitted anywhere except the app's own read-only endpoints. The API server is started if it is not running.
// Browser: Playwright's Chromium (`npx playwright install chromium`), or use a browser already on the machine
// with PLAYWRIGHT_CHANNEL=chrome (or msedge), or PLAYWRIGHT_CHROMIUM_PATH=<path to chrome.exe>.
const python = process.platform === "win32" ? "backend\\.venv\\Scripts\\python.exe" : "backend/.venv/bin/python";
const executablePath = process.env.PLAYWRIGHT_CHROMIUM_PATH || undefined;
const channel = process.env.PLAYWRIGHT_CHANNEL || undefined;

export default defineConfig({
  testDir: "e2e",
  timeout: 90_000,
  expect: { timeout: 20_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:8080",
    viewport: { width: 360, height: 800 },
    hasTouch: true,
    locale: "kn-IN",
    channel,
    launchOptions: executablePath ? { executablePath } : {},
    trace: "retain-on-failure",
  },
  webServer: {
    command: `${python} -m maaru.cli api serve --prod --port 8080`,
    cwd: "..",
    url: "http://localhost:8080/api/health",
    reuseExistingServer: true,
    timeout: 180_000,
  },
});
