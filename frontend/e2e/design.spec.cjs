// Redesign pass: no horizontal overflow at phone width on every route, staff portal navigation on a phone,
// and keyboard behaviour of kiosk dialogs. Runs against the isolated real backend (tests/browser_server.py).
const { test, expect } = require('@playwright/test');
const { login } = require('./helpers.cjs');
const PASSWORD = 'Browser-Test-482!';
const PHONE = { width: 390, height: 844 };


async function expectNoHorizontalOverflow(page, route) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow, `horizontal overflow on ${route}`).toBeLessThanOrEqual(1);
}

const PUBLIC_ROUTES = ['/', '/about', '/how-it-works', '/services', '/resources', '/success-stories', '/contact', '/privacy',
  '/terms', '/login', '/register', '/forgot-password', '/kiosk', '/shared/roadmap'];
const STUDENT_ROUTES = ['/dashboard', '/dashboard/profile', '/dashboard/careers', '/dashboard/skills', '/dashboard/academics',
  '/dashboard/report', '/dashboard/assessments', '/dashboard/resources', '/dashboard/roadmap', '/dashboard/ai-tutor',
  '/dashboard/support'];

test('public pages fit a phone screen', async ({ page }) => {
  test.setTimeout(120000);
  await page.setViewportSize(PHONE);
  for (const route of PUBLIC_ROUTES) {
    await page.goto(route);
    await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible();
    await expectNoHorizontalOverflow(page, route);
  }
});

test('unknown addresses get a helpful not-found page', async ({ page }) => {
  await page.setViewportSize(PHONE);
  const response = await page.goto('/this-page-does-not-exist');
  expect(response.status()).toBe(404);
  await expect(page.getByRole('heading', { level: 1, name: "We couldn't find that page." })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Go to the home page' })).toBeVisible();
  await expectNoHorizontalOverflow(page, '/this-page-does-not-exist');
});

test('every student workspace page fits a phone screen and has one main heading', async ({ page }) => {
  test.setTimeout(180000);
  await page.setViewportSize(PHONE);
  await login(page, 'student');
  if (page.url().endsWith('/onboarding')) {
    await expectNoHorizontalOverflow(page, '/onboarding');
    return;
  }
  for (const route of STUDENT_ROUTES) {
    await page.goto(route);
    await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1, { timeout: 15000 });
    await expect(page.locator('[role=status]').filter({ hasText: 'Loading your learning data' })).toHaveCount(0, { timeout: 15000 });
    await expectNoHorizontalOverflow(page, route);
  }
});

test('staff portal navigation works on a phone and keeps one sign-out control', async ({ page }) => {
  await page.setViewportSize(PHONE);
  await login(page, 'faculty');
  await expect(page.getByRole('heading', { level: 1, name: 'Assigned learners' })).toBeVisible();
  await expect(page.getByText('Faculty mentor', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Academic data', exact: true })).toBeHidden();
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await expect(page.getByRole('button', { name: 'Audit log', exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Academic data', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Academic data', exact: true })).toBeHidden();
  await expect(page.getByText(/Cohort-level analytics/)).toBeVisible();
  await expect(page.getByRole('button', { name: 'Log out', exact: true })).toHaveCount(1);
  await expectNoHorizontalOverflow(page, '/admin (faculty)');
});

test('admin sees grouped sections and the current section is marked', async ({ page }) => {
  await login(page, 'admin');
  const nav = page.getByRole('navigation', { name: 'Administration sections' });
  await expect(nav.getByText('Governance')).toBeVisible();
  await expect(nav.getByText('Content catalogs')).toBeVisible();
  await nav.getByRole('button', { name: 'Accounts', exact: true }).click();
  await expect(nav.getByRole('button', { name: 'Accounts', exact: true })).toHaveAttribute('aria-current', 'page');
  await expect(page.getByRole('columnheader', { name: 'Email' })).toBeVisible();
});

test('a student sent to the staff portal gets a way back', async ({ page }) => {
  await login(page, 'student');
  await page.goto('/admin');
  await expect(page.getByRole('heading', { name: 'Staff access required.' })).toBeVisible();
  await page.getByRole('link', { name: 'Go to my workspace' }).click();
  await expect(page).toHaveURL(/dashboard$|onboarding$/);
});

test('kiosk end-session dialog closes with Escape and keeps keyboard focus inside', async ({ page }) => {
  test.setTimeout(90000);
  await page.setViewportSize({ width: 1920, height: 1080 });
  await page.goto('/kiosk');
  await page.getByRole('button', { name: 'Touch to start' }).click();
  await page.getByRole('button', { name: 'I understand and want to continue' }).click();
  await page.getByLabel('University email').fill('student@browser.example.com');
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('heading', { name: /Hello, Browser/ })).toBeVisible();
  await page.getByRole('button', { name: 'End session' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await expect(page.getByRole('button', { name: 'Yes, end session' })).toBeFocused();
  for (let i = 0; i < 3; i++) {
    await page.keyboard.press('Tab');
    expect(await dialog.evaluate(node => node.contains(document.activeElement))).toBe(true);
  }
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(page.getByRole('heading', { name: /Hello, Browser/ })).toBeVisible();
  await page.getByRole('button', { name: 'End session' }).click();
  await page.getByRole('button', { name: 'Yes, end session' }).click();
  await expect(page.getByRole('heading', { name: 'Session ended. Thank you!' })).toBeVisible();
});
