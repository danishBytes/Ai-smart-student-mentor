const { defineConfig } = require('@playwright/test');
module.exports = defineConfig({ testDir: './e2e', testIgnore: 'mentor-live.spec.cjs', workers: 1, use: { actionTimeout: 15000, baseURL: process.env.PLAYWRIGHT_BASE_URL || 'http://localhost:3100', channel: 'msedge', headless: true, screenshot: 'only-on-failure', trace: 'retain-on-failure' }, reporter: 'list' });
