const { test, expect } = require('@playwright/test');
const { login, logout, completeOnboarding } = require('./helpers.cjs');
const path = require('path');
const fs = require('fs');
const evidence = path.join(__dirname, '../../docs/ui-verification/rubric-v2');

async function capture(page, name) {
  fs.mkdirSync(evidence, { recursive: true });
  for (const [device, width, height] of [['desktop', 1440, 1000], ['tablet', 1024, 900], ['mobile', 390, 844]]) {
    await page.setViewportSize({ width, height });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
    await page.screenshot({ path: path.join(evidence, `${device}-${name}.png`), fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
}

test('student submits coding evidence and scoped faculty grades it with a persisted history', async ({ page }) => {
  test.setTimeout(180000);
  await login(page, 'student');
  if (page.url().endsWith('/onboarding')) await completeOnboarding(page);
  await page.goto('/dashboard/skills');
  await expect(page.getByRole('heading', { name: 'Demonstrate your skills' })).toBeVisible();
  await page.getByLabel('Skill', { exact: true }).selectOption({ index: 1 });
  await page.getByLabel('Evidence type').selectOption('coding');
  await page.getByLabel('Difficulty', { exact: true }).selectOption('intermediate');
  await page.getByLabel('Title', { exact: true }).fill('Reviewed browser coding exercise');
  await page.getByLabel('Work and evidence').fill('Implemented a pure parser and supplied ten reproducible test cases for faculty grading.');
  await page.getByRole('button', { name: 'Submit for review' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Submitted for review. Your skill level can change after your work is approved.' })).toBeVisible();
  await capture(page, 'student-skills');
  await logout(page);
  await login(page, 'faculty');
  await expect(page.getByRole('heading', { name: 'Assigned learners' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Browser student', exact: true })).toBeVisible();
  await capture(page, 'faculty-roster');
  await page.getByRole('button', { name: 'Practical evidence', exact: true }).click();
  const submission = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'Reviewed browser coding exercise' }) });
  await expect(submission).toBeVisible();
  await submission.getByLabel('Review notes').fill('Inspected the solution and independently ran ten test cases; seven passed.');
  await submission.getByLabel('Tests passed').fill('7');
  await submission.getByLabel('Total tests').fill('10');
  await capture(page, 'faculty-evidence');
  page.once('dialog', dialog => dialog.accept());
  await submission.getByRole('button', { name: 'Approve evidence' }).click();
  await expect(submission).toHaveCount(0);
  await logout(page);
  await login(page, 'student');
  await page.goto('/dashboard/skills');
  const reviewed = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'Reviewed browser coding exercise' }) });
  await expect(reviewed.getByText('approved', { exact: true })).toBeVisible();
  await expect(reviewed.getByText('7 / 10 test cases passed')).toBeVisible();
  await page.reload();
  await expect(reviewed.getByText('7 / 10 test cases passed')).toBeVisible();
});
