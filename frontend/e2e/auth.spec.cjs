const fs = require('fs');
const path = require('path');
const { test, expect } = require('@playwright/test');

// Written by backend/tests/browser_server.py instead of sending real email.
const OUTBOX = process.env.BROWSER_OUTBOX || path.join(__dirname, '..', '.playwright-outbox.json');

async function latestOtp(email, kind) {
  let found;
  await expect.poll(() => {
    const messages = JSON.parse(fs.readFileSync(OUTBOX, 'utf-8'));
    found = messages.filter((m) => m.to === email && m.kind === kind).pop();
    return Boolean(found);
  }, { timeout: 10000 }).toBe(true);
  return found.otp;
}

test('student registers, verifies email with OTP, resets password and logs in', async ({ page }) => {
  test.setTimeout(120000);
  const email = `new-${Date.now()}@browser.example.com`;
  const password = 'Fresh-Student-913!';

  await page.goto('/register');
  await page.getByLabel('Full name').fill('Browser Newcomer');
  await page.getByLabel('Email', { exact: true }).fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByLabel('Confirm Password').fill(password);
  await page.getByRole('button', { name: 'Register', exact: true }).click();
  await expect(page).toHaveURL(/\/verify-email\?email=/, { timeout: 15000 });

  // Unverified accounts cannot log in yet.
  const blocked = await page.request.post((process.env.BROWSER_API || 'http://localhost:8100/api/v1') + '/auth/login', { data: { email, password } });
  expect(blocked.status()).toBe(403);

  const otp = await latestOtp(email, 'verify');
  expect(otp).toMatch(/^\d{6}$/);

  const wrong = otp === '000000' ? '111111' : '000000';
  await page.getByLabel('Verification Code').fill(wrong);
  await page.getByRole('button', { name: 'Verify Email', exact: true }).click();
  await expect(page.getByRole('status')).toBeVisible();
  await expect(page).toHaveURL(/verify-email/);

  await page.getByLabel('Verification Code').fill(otp);
  await page.getByRole('button', { name: 'Verify Email', exact: true }).click();
  await expect(page).toHaveURL(/\/login\?verified=true/, { timeout: 15000 });
  await expect(page.getByText('Email verified successfully! You can now login.')).toBeVisible();

  // Forgot / reset password with the emailed OTP.
  const newPassword = 'Reset-Student-274!';
  await page.goto('/forgot-password');
  await page.getByLabel('Email', { exact: true }).fill(email);
  await page.getByRole('button', { name: 'Send Reset OTP', exact: true }).click();
  await expect(page).toHaveURL(/\/reset-password\?email=/, { timeout: 15000 });
  const resetOtp = await latestOtp(email, 'reset');
  await page.getByLabel('6-Digit OTP').fill(resetOtp);
  await page.getByLabel('New Password', { exact: true }).fill(newPassword);
  await page.getByLabel(/Confirm/).fill(newPassword);
  await page.getByRole('button', { name: 'Reset Password', exact: true }).click();
  await expect(page).toHaveURL(/\/login$/, { timeout: 15000 });

  await page.getByLabel('Email', { exact: true }).fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Login', exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);

  await page.getByLabel('Password', { exact: true }).fill(newPassword);
  await page.getByRole('button', { name: 'Login', exact: true }).click();
  await expect(page).toHaveURL(/onboarding$|dashboard$/, { timeout: 15000 });
});
