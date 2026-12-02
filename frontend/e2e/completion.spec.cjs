// Completion pass: kiosk health monitoring, institution settings, faculty scoping UI, portfolio, career
// comparison and data export, against the isolated real backend (tests/browser_server.py).
const { test, expect } = require('@playwright/test');
const { login } = require('./helpers.cjs');


test('admin registers a kiosk, the kiosk reports a heartbeat, and the dashboard shows it online', async ({ page, browser }) => {
  test.setTimeout(120000);
  await login(page, 'admin');
  await page.getByRole('button', { name: 'Kiosks', exact: true }).click();
  await page.getByLabel('Kiosk name').fill('Library ground floor');
  await page.getByLabel('Location').fill('Central library');
  await page.getByRole('button', { name: 'Register kiosk' }).click();
  const notice = page.getByRole('alert').filter({ hasText: 'Kiosk setup link (shown once)' });
  await expect(notice).toBeVisible();
  const path = (await notice.locator('code').innerText()).trim();
  expect(path).toMatch(/^\/kiosk#device=kd_/);
  await expect(page.getByRole('cell', { name: /Library ground floor/ })).toBeVisible();
  await expect(page.getByText('never seen', { exact: true })).toBeVisible();
  await expect(page.getByText(/System status/)).toBeVisible();
  await expect(page.getByText(/database: ok/)).toBeVisible();

  const device = await browser.newContext({ viewport: { width: 1920, height: 1080 } });
  const kiosk = await device.newPage();
  const beat = kiosk.waitForResponse(r => r.url().endsWith('/api/v1/kiosk/heartbeat') && r.status() === 200);
  await kiosk.goto(path);
  await beat;
  expect(kiosk.url()).not.toContain('device=');
  expect(await kiosk.evaluate(() => window.localStorage.getItem('trialshopy-kiosk-device'))).toMatch(/^kd_/);
  await device.close();

  await page.getByRole('button', { name: 'Refresh status' }).click();
  await expect(page.getByText('online', { exact: true })).toBeVisible();
  await expect(page.getByText(/speech-to-text/)).toBeVisible();
});

test('admin manages institution settings, departments and faculty access', async ({ page }) => {
  await login(page, 'admin');
  await page.getByRole('button', { name: 'Institution', exact: true }).click();
  const idle = page.getByLabel(/Kiosk inactivity timeout/);
  await expect(idle).toHaveValue('90');
  await page.getByLabel('Institution name').fill('Browser Test Institute');
  await idle.fill('120');
  await page.getByRole('button', { name: 'Save institution settings' }).click();
  await expect(page.getByRole('status').filter({ hasText: /^Saved\./ })).toBeVisible();
  await idle.fill('90');
  await page.getByRole('button', { name: 'Save institution settings' }).click();
  await expect(page.getByRole('status').filter({ hasText: /^Saved\./ })).toBeVisible();

  await expect(page.getByRole('cell', { name: 'CSE', exact: true })).toBeVisible();
  await page.getByLabel('Code').fill('ECE');
  await page.getByLabel('Name', { exact: true }).fill('Electronics and Communication');
  await page.getByRole('button', { name: 'Add department' }).click();
  await expect(page.getByRole('cell', { name: 'ECE', exact: true })).toBeVisible();
  const row = page.getByRole('row').filter({ hasText: 'faculty@browser.example.com' });
  await expect(row.getByRole('checkbox', { name: 'CSE' })).toBeChecked();
  await expect(row.getByRole('checkbox', { name: 'ECE' })).not.toBeChecked();

  const response = await page.request.get((process.env.BROWSER_API || 'http://localhost:8100/api/v1') + '/institution');
  expect((await response.json()).name).toBe('Browser Test Institute');
});

test('student saves a self-reported portfolio, compares roles and downloads their data', async ({ page }) => {
  test.setTimeout(120000);
  await login(page, 'student');
  await page.goto('/dashboard/profile');
  await expect(page.getByRole('heading', { name: 'Skills, projects and portfolio' })).toBeVisible();
  await expect(page.getByText(/is self-reported/).first()).toBeVisible();
  await page.getByRole('button', { name: 'Add skill' }).click();
  await page.getByRole('textbox', { name: 'Skill 1' }).fill('Python');
  await page.getByLabel('Your own estimate').selectOption('intermediate');
  await page.getByRole('button', { name: 'Add link' }).click();
  await page.getByRole('textbox', { name: 'Label' }).fill('GitHub');
  await page.getByRole('textbox', { name: 'Address' }).fill('https://github.com/example');
  await page.getByLabel(/Learning interests/).fill('Data engineering, Testing');
  await page.getByRole('button', { name: 'Save portfolio' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Portfolio saved.' })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('textbox', { name: 'Skill 1' })).toHaveValue('Python');

  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download my data' }).click();
  const file = await download;
  expect(file.suggestedFilename()).toBe('trialshopy-my-data.json');
  const exported = JSON.parse(require('fs').readFileSync(await file.path(), 'utf-8'));
  expect(exported.account.email).toBe('student@browser.example.com');
  expect(exported.profile.technical_skills[0].name).toBe('Python');
  expect(JSON.stringify(exported)).not.toContain('hashed_password');

  await page.goto('/dashboard/careers');
  await expect(page.getByRole('heading', { name: 'Compare your target roles' })).toBeVisible();
  await expect(page.getByText(/Measured levels come only from Trialshopy assessments|No catalog role matches/)).toBeVisible();

  // Account deletion requires the exact confirmation phrase; the button stays disabled otherwise.
  await page.goto('/dashboard/profile');
  await page.getByText('Delete my account', { exact: true }).click();
  await page.getByLabel(/to confirm/).fill('delete');
  await expect(page.getByRole('button', { name: 'Delete my account permanently' })).toBeDisabled();
});
