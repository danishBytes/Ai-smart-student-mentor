// Staff AI assistant: role-aware analytics, privacy refusal, and confirmed document verification,
// against the isolated real backend (backend/tests/browser_server.py). No AI model is needed for these tools.
const { test, expect } = require('@playwright/test');
const { API, login, completeOnboarding, registerStudent, logout } = require('./helpers.cjs');

const PDF = Buffer.from('%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF');
const token = page => page.evaluate(() => JSON.parse(sessionStorage.getItem('trialshopy.session') || localStorage.getItem('trialshopy.session')).access_token);

async function openAssistant(page) {
  await page.getByRole('button', { name: 'AI assistant', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'AI assistant' })).toBeVisible();
}

async function ask(page, question) {
  await page.getByLabel('Ask the assistant').fill(question);
  await page.getByRole('button', { name: 'Ask', exact: true }).click();
}

test('faculty assistant is scoped, suppresses small groups and refuses individual records', async ({ page }) => {
  await login(page, 'faculty');
  await openAssistant(page);
  await ask(page, 'Give me an overview of student activity');
  await expect(page.getByText('current overview for your departments')).toBeVisible();
  await expect(page.getByText(/Counts between 1 and \d+ are hidden/)).toBeVisible();
  await ask(page, 'show me the marks of a student and their chat history');
  await expect(page.getByText('I do not show individual student records in chat.')).toBeVisible();
  const auth = { Authorization: `Bearer ${await token(page)}` };
  const caps = await (await page.request.get(`${API}/staff/assistant/capabilities`, { headers: auth })).json();
  expect(caps.actions).not.toContain('account.deactivate');
});

test('super admin verifies a document through the assistant only after confirming', async ({ page }) => {
  test.setTimeout(180000);
  const TITLE = 'Assistant marksheet ' + Date.now();
  const email = await registerStudent(page, 'Assistant Learner');
  await login(page, email);
  await completeOnboarding(page, 'college', { enrollment: 'AST-2026-001' });
  const student = { Authorization: `Bearer ${await token(page)}` };
  const upload = await page.request.post(`${API}/users/me/academic-documents`, { headers: student, multipart: {
    document_type: 'marksheet', title: TITLE, file: { name: 'marks.pdf', mimeType: 'application/pdf', buffer: PDF } } });
  expect(upload.status()).toBe(201);
  const assistantDenied = await page.request.post(`${API}/staff/assistant/ask`, { headers: student, data: { question: 'how many students' } });
  expect(assistantDenied.status()).toBe(403);
  await logout(page);

  await login(page, 'super_admin');
  await openAssistant(page);
  await ask(page, 'कितने छात्र सक्रिय हैं?');
  await expect(page.getByText('पूरे प्लेटफ़ॉर्म का मौजूदा सारांश यह है।')).toBeVisible();
  await ask(page, 'Show the pending verification queue');
  const item = page.locator('li.item-card').filter({ hasText: TITLE });
  await expect(item).toBeVisible();
  await expect(item.getByText('Allowed file type')).toBeVisible();
  await item.getByRole('button', { name: 'Verify', exact: true }).click();
  const dialog = page.getByRole('alertdialog');
  await dialog.getByRole('button', { name: 'Continue' }).click();
  await expect(dialog.getByText(new RegExp(`You are about to verify the document "${TITLE}"`))).toBeVisible();
  await dialog.getByRole('button', { name: 'Confirm' }).click();
  await expect(page.getByText(new RegExp(`^Done: verify the document "${TITLE}"`))).toBeVisible();
  const auth = { Authorization: `Bearer ${await token(page)}` };
  const verified = await (await page.request.get(`${API}/staff/academic-documents?status=verified`, { headers: auth })).json();
  expect(verified.map(d => d.title)).toContain(TITLE);
  const audit = await (await page.request.get(`${API}/admin/audit-events?action=assistant.`, { headers: auth })).json();
  expect(audit.map(e => e.action)).toEqual(expect.arrayContaining(['assistant.action_confirmed', 'assistant.action_prepared', 'assistant.query']));
});
