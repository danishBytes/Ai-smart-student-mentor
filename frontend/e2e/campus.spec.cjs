// Original-assignment journeys against the isolated real backend (tests/browser_server.py).
const { test, expect } = require('@playwright/test');
const { login, completeOnboarding } = require('./helpers.cjs');
const PASSWORD = 'Browser-Test-482!';
// Same origin the Playwright config uses, so the spec also passes on alternate ports.
const APP_ORIGIN = (process.env.PLAYWRIGHT_BASE_URL || 'http://localhost:3100').replace(/\/$/, '');

const ensureProfile = page => completeOnboarding(page, 'college');

test('student academics, report, QR link, PDF and human support', async ({ page, browser }) => {
  test.setTimeout(180000);
  await login(page, 'student');
  await ensureProfile(page);

  await page.getByRole('link', { name: 'Academic overview', exact: true }).click();
  const allow = page.getByRole('button', { name: 'Allow academic records' });
  const demo = page.getByRole('button', { name: 'Load synthetic demo records' });
  const loaded = page.getByText(/SYNTHETIC demonstration data/);
  await expect(allow.or(demo).or(loaded)).toBeVisible();
  if (await allow.isVisible()) { await allow.click(); await expect(demo.or(loaded)).toBeVisible(); }
  if (await demo.isVisible()) await demo.click();
  await expect(page.getByText(/SYNTHETIC demonstration data/)).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Data Structures and Algorithms' })).toBeVisible();
  await expect(page.getByText('How these indicators are calculated')).toBeVisible();

  await page.getByRole('link', { name: 'Roadmap & progress', exact: true }).click();
  const generate = page.getByRole('button', { name: 'Generate roadmap', exact: true });
  await expect(page.getByRole('heading', { name: 'Current roadmap', exact: true })).toBeVisible();
  if (await generate.isVisible()) await generate.click();
  const review = new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 10);
  await page.getByLabel('Review date').fill(review);
  await page.getByLabel('Is this plan realistic for you? (optional)').fill('Five hours a week works for me.');
  await page.getByRole('button', { name: 'Save review details' }).click();
  await expect(page.getByText(`Review on ${review}`).first()).toBeVisible();

  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download PDF report' }).click();
  expect((await download).suggestedFilename()).toMatch(/\.pdf$/);

  await page.getByRole('button', { name: 'Create QR code' }).click();
  await expect(page.getByRole('img', { name: 'QR code for your roadmap link' })).toBeVisible();
  const url = await page.locator('.share-qr p.break-all').innerText();
  expect(url).toContain('/shared/roadmap#t=');

  // A phone with no Trialshopy session can open the shared roadmap.
  const phone = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const mobile = await phone.newPage();
  await mobile.goto(url.replace(/^https?:\/\/[^/]+/, APP_ORIGIN));
  await expect(mobile.getByRole('heading', { level: 1 })).toContainText('Learning roadmap');
  await expect(mobile.getByText(/Academic records, skill levels, private notes and account details are not included/)).toBeVisible();
  expect(await mobile.content()).not.toContain('student@browser.example.com');
  // The token is removed from the address bar and history once read.
  expect(mobile.url()).not.toContain('#t=');
  await mobile.screenshot({ path: 'test-results/shared-roadmap-mobile.png', fullPage: true });

  await page.getByText(/Your links \(/).click();
  await page.getByRole('button', { name: 'Revoke' }).first().click();
  // Re-opening the same link (as a re-scan would) must now fail.
  await mobile.goto(url.replace(/^https?:\/\/[^/]+/, APP_ORIGIN));
  await expect(mobile.getByRole('alert').filter({ hasText: /invalid, expired or revoked/ })).toBeVisible();
  await phone.close();

  await page.getByRole('link', { name: 'Progress report', exact: true }).click();
  await expect(page.getByText('Verified academic record')).toBeVisible();
  await expect(page.getByText('Self-reported').first()).toBeVisible();
  await expect(page.getByText(review).first()).toBeVisible();

  await page.getByRole('link', { name: 'Human support', exact: true }).click();
  await page.getByLabel('What do you need help with?').selectOption('academic');
  await page.getByLabel('Tell us briefly what is happening').fill('I would like help planning Data Structures revision.');
  await page.getByLabel(/Share my progress report/).check();
  await page.getByRole('button', { name: 'Send request' }).click();
  await expect(page.getByText('Your request was sent. Staff will contact you.')).toBeVisible();

  await page.getByRole('link', { name: 'AI Mentor', exact: true }).click();
  await page.getByLabel('Language for voice and answers').selectOption('hi');
  await page.getByRole('button', { name: 'Chat history', exact: true }).click();
  await page.getByLabel('New conversation title').fill('Voice check');
  await page.getByRole('button', { name: 'New conversation', exact: true }).click();
  await expect(page.getByLabel('अपने मेंटर को संदेश लिखें')).toBeVisible();
  await expect(page.getByRole('status').filter({ hasText: 'माइक्रोफ़ोन बंद' })).toBeVisible();

  await page.getByRole('button', { name: 'Log out', exact: true }).first().click();
  await expect(page).toHaveURL(/\/$/);
  await page.goto('/dashboard/report');
  await expect(page).toHaveURL(/\/$|login$/);
});

test('faculty sees the request and the shared report; students cannot use staff APIs', async ({ page }) => {
  await login(page, 'faculty');
  await page.getByRole('button', { name: 'Support queue', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Support queue' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Audit log' })).toHaveCount(0);
  await expect(page.getByText(/Your departments: CSE/)).toBeVisible();
  await expect(page.getByText('I would like help planning Data Structures revision.')).toBeVisible();
  await page.getByRole('button', { name: 'View shared progress report' }).first().click();
  await expect(page.getByText(/Access to this report is recorded/)).toBeVisible();
  await page.getByRole('button', { name: 'Take this request' }).first().click();
  await expect(page.getByRole('status').filter({ hasText: 'Updated.' })).toBeVisible();
  await page.getByRole('button', { name: 'Academic data' }).click();
  await expect(page.getByText(/Groups with fewer than 5 students are suppressed/)).toBeVisible();
  const denied = await page.request.post((process.env.BROWSER_API || 'http://localhost:8100/api/v1') + '/admin/academic/import', { data: {} });
  expect(denied.status()).toBe(401);
});

test('admin sees audit events for sensitive access', async ({ page }) => {
  await login(page, 'admin');
  await page.getByRole('button', { name: 'Audit log' }).click();
  await page.getByLabel('Filter by action prefix').fill('report.');
  await page.getByRole('button', { name: 'Filter' }).click();
  await expect(page.getByRole('cell', { name: 'report.viewed_by_staff' }).first()).toBeVisible();
});

test('kiosk: consent, sign-in, panels, QR, idle-safe end session', async ({ page }) => {
  test.setTimeout(120000);
  await page.setViewportSize({ width: 1920, height: 1080 });
  await page.goto('/kiosk');
  await page.getByRole('button', { name: 'हिन्दी (Hindi)' }).click();
  await expect(page.getByRole('heading', { name: 'आपका AI पढ़ाई और करियर मेंटर' })).toBeVisible();
  await page.getByRole('button', { name: 'English' }).click();
  await expect(page.getByText('Camera off — not used')).toBeVisible();
  await page.getByRole('button', { name: 'Touch to start' }).click();
  await expect(page.getByRole('heading', { name: 'Before we begin' })).toBeVisible();
  await page.getByRole('button', { name: 'I understand and want to continue' }).click();
  await page.getByLabel('University email').fill('admin@browser.example.com');
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  // Staff are refused either by the kiosk (student-only) or by the API (staff use username sign-in).
  await expect(page.getByRole('alert').filter({ hasText: /student accounts only|username on the staff sign-in page/ })).toBeVisible();
  await page.getByLabel('University email').fill('student@browser.example.com');
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('heading', { name: /Hello, Browser/ })).toBeVisible();
  const kioskAllow = page.getByRole('button', { name: 'Allow my academic records' });
  await expect(kioskAllow.or(page.getByText('Average across subjects')).or(page.getByText(/No academic records/))).toBeVisible();
  if (await kioskAllow.isVisible()) await kioskAllow.click();
  await expect(page.getByText('Average across subjects').or(page.getByText(/No academic records/))).toBeVisible();
  await page.screenshot({ path: 'test-results/kiosk-summary.png' });
  await page.getByRole('button', { name: 'AI Mentor' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Microphone off' })).toBeVisible();
  await page.getByRole('button', { name: 'Roadmap & QR' }).click();
  await page.getByRole('button', { name: 'Create QR code' }).click();
  await expect(page.getByRole('img', { name: 'QR code for your roadmap link' })).toBeVisible();
  await page.screenshot({ path: 'test-results/kiosk-roadmap.png' });
  await page.getByRole('button', { name: 'End session' }).click();
  await page.getByRole('button', { name: 'Yes, end session' }).click();
  await expect(page.getByRole('heading', { name: 'Session ended. Thank you!' })).toBeVisible();
  expect(await page.evaluate(() => window.sessionStorage.length + window.localStorage.length)).toBe(0);
  await expect(page.getByRole('button', { name: 'Touch to start' })).toBeVisible({ timeout: 10000 });
  await expect(page.getByText(/Browser/)).toHaveCount(0);
});

test('kiosk ends an idle session automatically', async ({ page }) => {
  test.setTimeout(60000);
  await page.clock.install();
  await page.goto('/kiosk');
  await page.getByRole('button', { name: 'Touch to start' }).click();
  await page.getByRole('button', { name: 'I understand and want to continue' }).click();
  await page.getByLabel('University email').fill('student@browser.example.com');
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('heading', { name: /Hello, Browser/ })).toBeVisible();
  await page.clock.fastForward(95000);
  await expect(page.getByRole('alertdialog')).toContainText('Are you still there?');
  await page.clock.fastForward(20000);
  await expect(page.getByRole('button', { name: 'Touch to start' })).toBeVisible();
  expect(await page.evaluate(() => window.sessionStorage.length)).toBe(0);
});

test('skip link and login styles do not displace the student sidebar', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await login(page, 'student'); // Loads the auth page stylesheet first, then navigates client-side.
  await expect(page.getByRole('heading', { name: /Welcome back/ })).toBeVisible();
  const mark = await page.locator('.student-brand .brand-mark').boundingBox();
  expect(Math.round(mark.width)).toBe(34);
  const before = await page.getByRole('link', { name: 'Dashboard', exact: true }).boundingBox();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Skip to content' })).toBeFocused();
  const skip = await page.getByRole('link', { name: 'Skip to content' }).boundingBox();
  const sidebar = await page.locator('#student-sidebar').boundingBox();
  expect(skip.x).toBeGreaterThanOrEqual(sidebar.x + sidebar.width);
  expect(await page.getByRole('link', { name: 'Dashboard', exact: true }).boundingBox()).toEqual(before);
  await page.keyboard.press('Enter');
  await expect(page.locator('#student-main')).toBeFocused();
});
