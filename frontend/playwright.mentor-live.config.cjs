// Real-model AI Mentor browser verification. Opt-in; not part of the default e2e run.
// 1. backend:  python -m tests.mentor_live_server            (trialshopy_dev_db, port 8200)
// 2. frontend: NEXT_DIST_DIR=.next-mentor-live NEXT_PUBLIC_API_URL=http://localhost:8200 npx next dev -p 3200
// 3.           npx playwright test -c playwright.mentor-live.config.cjs
const { defineConfig } = require('@playwright/test');
module.exports = defineConfig({
  testDir: './e2e', testMatch: 'mentor-live.spec.cjs', workers: 1, timeout: 600000,
  use: { actionTimeout: 20000, baseURL: 'http://localhost:3200', channel: 'msedge', headless: true,
         screenshot: 'only-on-failure', trace: 'retain-on-failure' },
  reporter: 'list',
});
