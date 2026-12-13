import { defineConfig } from '@playwright/test';

// Runs the browser tests against a throwaway copy of the website (e2e/server.py:
// fresh database, one public demo server, test-only sign-in route).
//
//   cd e2e && npm test
//
// Set SDAC_E2E_URL to test a site that is already running instead, and
// SDAC_E2E_CHANNEL=msedge (or chrome) to use an installed browser rather than
// Playwright's own Chromium. SDAC_E2E_PYTHON picks the Python to run.
const port = Number(process.env.SDAC_E2E_PORT || 5055);
const python = process.env.SDAC_E2E_PYTHON || (process.platform === 'win32' ? 'py -3.12' : 'python');

export default defineConfig({
  testDir: './tests',
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  use: {
    baseURL: process.env.SDAC_E2E_URL || `http://127.0.0.1:${port}`,
    channel: process.env.SDAC_E2E_CHANNEL || undefined,
    trace: 'retain-on-failure',
  },
  webServer: process.env.SDAC_E2E_URL ? undefined : {
    command: `${python} server.py ${port}`,
    url: `http://127.0.0.1:${port}/health`,
    reuseExistingServer: false,
    cwd: __dirname,
    timeout: 120_000,
    env: { ...process.env, SDAC_SECRET_KEY: 'e2e-only-secret-key' },
  },
});
