// Remaining-work item 6 (25 Nov 2026): a cold local model is reported to the learner, never hidden.
// The status response is intercepted so the check does not depend on the real engine's state; the
// cold-start 503 from sending a message is covered by backend tests (test_mentor_remaining_fixes.py).
const { test, expect } = require('@playwright/test');
const { login, completeOnboarding, registerStudent } = require('./helpers.cjs');

const STATUS = { configured: true, ready: true, engine: 'ok', provider: 'ollama', model: 'qwen2.5:3b',
  active_documents: 0, indexed_documents: 0 };

async function openMentor(page, status) {
  await page.route('**/api/v1/mentor/status', route => route.fulfill({ json: { ...STATUS, ...status } }));
  await page.goto('/dashboard/ai-tutor');
  await expect(page.getByRole('heading', { level: 1, name: 'AI Mentor' })).toBeVisible({ timeout: 15000 });
}

test('a cold or loading model is announced with a recheck button; a loaded model shows no banner', async ({ page }) => {
  test.setTimeout(120000);
  const email = await registerStudent(page, 'Cold Start Learner');
  await login(page, email);
  await completeOnboarding(page, 'college');

  const message = 'The local AI model is loading (cold start). This can take one to two minutes on this computer.';
  await openMentor(page, { model_state: 'loading', message });
  const banner = page.getByRole('status').filter({ hasText: 'cold start' });
  await expect(banner).toBeVisible();
  await expect(banner).toHaveAttribute('data-model-state', 'loading');
  await expect(banner.getByRole('button', { name: 'Check again' })).toBeVisible();

  await page.unroute('**/api/v1/mentor/status');
  await openMentor(page, { model_state: 'loaded', message: 'Ready: the local AI model is running.' });
  await expect(page.getByRole('status').filter({ hasText: 'cold start' })).toHaveCount(0);
  await expect(page.getByText('Ready: the local AI model is running.')).toHaveCount(0);
});
