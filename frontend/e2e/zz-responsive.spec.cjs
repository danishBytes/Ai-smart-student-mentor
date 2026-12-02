const path = require('path');
const { test, expect } = require('@playwright/test');
const { login, registerStudent, completeOnboarding } = require('./helpers.cjs');

const sizes = { desktop: { width: 1440, height: 1000 }, tablet: { width: 820, height: 1180 }, mobile: { width: 390, height: 844 } };
const output = path.join(__dirname, '../../docs/ui-verification/2026-12-02-redesign');

for (const role of ['super_admin', 'admin', 'faculty', 'college', 'school', 'self']) {
  test(`responsive dashboard evidence: ${role}`, async ({ page }) => {
    test.setTimeout(180000);
    if (['college', 'school', 'self'].includes(role)) {
      const email = await registerStudent(page, `Responsive ${role}`);
      await login(page, email);
      await completeOnboarding(page, role);
    } else {
      await login(page, role);
    }
    for (const [size, viewport] of Object.entries(sizes)) {
      await page.setViewportSize(viewport);
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
      await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
      await page.evaluate(() => document.fonts.ready);
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
      // Top bar: the breadcrumb must not run into the account actions, and buttons must not wrap.
      const header = await page.evaluate(() => {
        const bar = document.querySelector('.student-topbar');
        if (!bar) return null;
        const context = bar.querySelector('.topbar-context')?.getBoundingClientRect();
        const actions = bar.lastElementChild.getBoundingClientRect();
        const wrapped = [...bar.querySelectorAll('button')].filter(b => b.offsetParent && b.textContent.trim() && b.getBoundingClientRect().height > 46).map(b => b.textContent.trim());
        return { overlap: context ? Math.max(0, context.right - actions.left) : 0, wrapped, height: bar.getBoundingClientRect().height };
      });
      if (header) {
        expect(header.overlap, `${role}-${size} breadcrumb overlaps actions`).toBeLessThanOrEqual(1);
        expect(header.wrapped, `${role}-${size} wrapped top-bar buttons`).toEqual([]);
      }
      await page.screenshot({ path: path.join(output, `${role}-${size}.png`), fullPage: true });
    }
  });
}
