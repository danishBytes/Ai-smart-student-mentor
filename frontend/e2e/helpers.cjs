// Shared browser-test steps for the isolated backend (backend/tests/browser_server.py).
const fs = require('fs');
const path = require('path');
const { expect } = require('@playwright/test');

const PASSWORD = 'Browser-Test-482!';
const STAFF = { admin: 'browser_admin', faculty: 'browser_faculty', super_admin: 'browser_root' };
const OUTBOX = process.env.BROWSER_OUTBOX || path.join(__dirname, '..', '.playwright-outbox.json');
const API = process.env.BROWSER_API || 'http://localhost:8100/api/v1';

/** Students sign in with email at /login; staff sign in with a username at /staff/login. */
async function login(page, role, password = PASSWORD) {
  if (STAFF[role]) {
    await page.goto('/staff/login');
    await page.getByLabel('Username').fill(STAFF[role]);
    await page.getByLabel('Password', { exact: true }).fill(password);
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    await expect(page).toHaveURL(/admin$/, { timeout: 15000 });
    return;
  }
  await page.goto('/login');
  await page.getByLabel('Email', { exact: true }).fill(role.includes('@') ? role : role + '@browser.example.com');
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Login', exact: true }).click();
  await expect(page).toHaveURL(/onboarding$|dashboard$/, { timeout: 15000 });
}

async function addTag(page, label, value) {
  const input = page.getByRole('textbox', { name: label });
  await input.fill(value);
  await input.press('Enter');
}

/** Complete learner onboarding for a college, school or independent learner. No-op on the dashboard. */
async function completeOnboarding(page, kind = 'college', options = {}) {
  await expect(page.getByRole('heading', { name: /set up your learning profile|Welcome back/ })).toBeVisible({ timeout: 15000 });
  if (!page.url().includes('onboarding')) return;
  const title = { college: 'College or university student', school: 'School student', self: 'Independent learner' }[kind];
  await page.locator('label.choice-card', { hasText: title }).click();
  await expect(page.getByRole('radio', { name: new RegExp(title) })).toBeChecked();
  await page.getByLabel(/Age range/).selectOption(options.age ?? (kind === 'school' ? '13_15' : '18_plus'));
  if (options.language) await page.getByLabel(/Preferred language/).selectOption(options.language);
  await page.getByRole('button', { name: 'Continue', exact: true }).click();
  if (kind === 'college') {
    await page.getByLabel(/College or university/).fill(options.institution ?? 'Browser Test Institute');
    await page.getByLabel(/Course or degree/).fill('B.Tech');
    await page.getByLabel(/Department or branch/).fill('Computer Science');
    await page.getByLabel(/Current year/).selectOption('3');
    if (options.enrollment) await page.getByLabel(/Enrolment or registration number/).fill(options.enrollment);
  } else if (kind === 'school') {
    await page.getByLabel(/Class or grade/).selectOption('Class 8');
    await addTag(page, /Subjects you study/, 'Mathematics');
  } else {
    await expect(page.getByText('No school or college details are needed.')).toBeVisible();
  }
  await page.getByRole('button', { name: 'Continue', exact: true }).click();
  await addTag(page, /Interests and skills you want to build|Skills you want to learn/, kind === 'school' ? 'Science' : 'Python');
  await page.getByLabel(/What do you want to achieve/).fill(kind === 'school' ? 'Get better at fractions' : 'Build and test software');
  if (kind !== 'school') await page.getByLabel(/Career goal/).fill(options.career ?? 'Software Developer');
  await page.getByRole('button', { name: 'Continue', exact: true }).click();
  await page.getByLabel(/Hours per week/).fill('5');
  await page.getByRole('button', { name: 'Finish and go to my dashboard' }).click();
  await expect(page).toHaveURL(/dashboard$/, { timeout: 15000 });
}

async function latestMessage(to, kind) {
  let found;
  await expect.poll(() => {
    const messages = JSON.parse(fs.readFileSync(OUTBOX, 'utf-8'));
    found = messages.filter(m => m.to === to && m.kind === kind).pop();
    return Boolean(found);
  }, { timeout: 10000 }).toBe(true);
  return found;
}

/** Register and verify a fresh student through the real UI, returning its email. */
async function registerStudent(page, name, password = PASSWORD) {
  const email = `${name.toLowerCase().replace(/\W+/g, '-')}-${Date.now()}@browser.example.com`;
  await page.goto('/register');
  await page.getByLabel('Full name').fill(name);
  await page.getByLabel('Email', { exact: true }).fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByLabel('Confirm Password').fill(password);
  await page.getByRole('button', { name: 'Register', exact: true }).click();
  await expect(page).toHaveURL(/\/verify-email\?email=/, { timeout: 15000 });
  const { otp } = await latestMessage(email, 'verify');
  await page.getByLabel('Verification Code').fill(otp);
  await page.getByRole('button', { name: 'Verify Email', exact: true }).click();
  await expect(page).toHaveURL(/login\?verified=true/, { timeout: 15000 });
  return email;
}

async function logout(page) {
  await page.evaluate(() => { localStorage.clear(); sessionStorage.clear(); });
}

module.exports = { PASSWORD, STAFF, API, OUTBOX, login, completeOnboarding, latestMessage, registerStudent, logout, addTag };
