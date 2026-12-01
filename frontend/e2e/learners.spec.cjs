// Learner categories, guardian consent, academic verification and username staff provisioning,
// against the isolated real backend (backend/tests/browser_server.py).
const fs = require('fs');
const { test, expect } = require('@playwright/test');
const { API, PASSWORD, login, completeOnboarding, latestMessage, registerStudent, logout } = require('./helpers.cjs');

const PDF = Buffer.from('%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF');
const token = page => page.evaluate(() => JSON.parse(sessionStorage.getItem('trialshopy.session') || localStorage.getItem('trialshopy.session')).access_token);

test('college learner: onboarding, evidence upload, staff verification, assessment and report', async ({ page }) => {
  test.setTimeout(240000);
  const email = await registerStudent(page, 'College Learner');
  await login(page, email);
  await completeOnboarding(page, 'college', { enrollment: 'BTI-2024-001' });
  await expect(page.getByText('College / university student')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Academic overview' })).toBeVisible();

  await page.goto('/dashboard/profile');
  await expect(page.getByRole('heading', { name: 'Verification and consent' })).toBeVisible();
  await expect(page.getByText('Not requested')).toBeVisible();
  await page.getByRole('button', { name: 'Request verification' }).click();
  await expect(page.getByText('Waiting for review').first()).toBeVisible();
  await page.getByLabel('Document type').selectOption('marksheet');
  await page.getByLabel('Title (optional)').fill('Semester 4 marksheet');
  await page.getByLabel(/^File/).setInputFiles({ name: 'marks.pdf', mimeType: 'application/pdf', buffer: PDF });
  await page.getByRole('button', { name: 'Upload document' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Uploaded. Staff will review it.' })).toBeVisible();
  await expect(page.getByText('Semester 4 marksheet')).toBeVisible();
  // A student cannot mark their own evidence as verified.
  const ownToken = await token(page);
  const docs = await (await page.request.get(`${API}/users/me/academic-documents`, { headers: { Authorization: `Bearer ${ownToken}` } })).json();
  const selfReview = await page.request.post(`${API}/staff/academic-documents/${docs[0].id}/review`, { headers: { Authorization: `Bearer ${ownToken}` }, data: { decision: 'verified' } });
  expect(selfReview.status()).toBe(403);

  await logout(page);
  await login(page, 'admin');
  await page.getByRole('button', { name: 'Verification', exact: true }).click();
  const card = page.getByRole('listitem').filter({ hasText: 'Semester 4 marksheet' });
  await expect(card).toContainText('BTI-2024-001');
  const download = page.waitForEvent('download');
  await card.getByRole('button', { name: 'Open file' }).click();
  expect(fs.readFileSync(await (await download).path()).subarray(0, 5).toString()).toBe('%PDF-');
  await card.getByRole('button', { name: 'Verify', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Document verified.' })).toBeVisible();
  const row = page.getByRole('row').filter({ hasText: 'College Learner' });
  await row.getByRole('button', { name: 'Verify', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Association verified.' })).toBeVisible();

  await logout(page);
  await login(page, email);
  await page.goto('/dashboard/profile');
  await expect(page.getByText('Verified by staff').first()).toBeVisible();
  await page.goto('/dashboard/assessments');
  await expect(page.getByRole('link', { name: /Data structures and algorithms: diagnostic/ })).toBeVisible();
  await page.goto('/dashboard/report');
  await expect(page.getByRole('heading', { name: /progress report/i }).first()).toBeVisible();
});

test('school learner: simple onboarding, guardian consent unlocks the Mentor, no academic pages', async ({ page }) => {
  test.setTimeout(180000);
  const email = await registerStudent(page, 'School Learner');
  await login(page, email);
  await completeOnboarding(page, 'school', { language: 'hinglish' });
  await expect(page.getByText('Ask a parent or guardian to confirm.')).toBeVisible();
  await expect(page.getByText('School student', { exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Academic overview' })).toHaveCount(0);
  await expect(page.getByText('Hinglish (Hindi in English letters)')).toBeVisible();

  const auth = { Authorization: `Bearer ${await token(page)}` };
  const conversation = await (await page.request.post(`${API}/mentor/conversations`, { headers: auth, data: { title: 'Fractions' } })).json();
  const blocked = await page.request.post(`${API}/mentor/conversations/${conversation.id}/messages`, { headers: auth, data: { content: 'What is a fraction?' } });
  expect(blocked.status()).toBe(403);
  expect((await blocked.json()).detail).toContain('guardian');

  await page.goto('/dashboard/profile');
  await page.getByLabel('Parent or guardian email').fill('parent-of-school@browser.example.com');
  await page.getByRole('button', { name: 'Email my guardian' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'We emailed your parent or guardian' })).toBeVisible();
  const { token: consentToken } = await latestMessage('parent-of-school@browser.example.com', 'guardian');

  const guardian = await page.context().browser().newContext();
  const parent = await guardian.newPage();
  await parent.goto(`/guardian-consent#token=${consentToken}`);
  await expect(parent.getByRole('heading', { name: /School asked for your consent/ })).toBeVisible();
  expect(parent.url()).not.toContain('token');
  await expect(parent.getByRole('button', { name: 'I agree' })).toBeDisabled();
  await parent.getByLabel(/parent or legal guardian/).check();
  await parent.getByRole('button', { name: 'I agree' }).click();
  await expect(parent.getByRole('heading', { name: 'Thank you' })).toBeVisible();
  await guardian.close();

  const after = await page.request.post(`${API}/mentor/conversations/${conversation.id}/messages`, { headers: auth, data: { content: 'What is a fraction?' } });
  expect(after.status()).not.toBe(403); // The browser backend has no AI provider, so the guardian gate is what is tested.
  await page.reload();
  await expect(page.getByText('Confirmed by guardian')).toBeVisible();
  await page.goto('/dashboard/assessments');
  await expect(page.getByRole('link', { name: /School mathematics: diagnostic/ })).toBeVisible();
});

test('independent learner skips academics and gets an independent workspace', async ({ page }) => {
  test.setTimeout(150000);
  const email = await registerStudent(page, 'Self Learner');
  await login(page, email);
  await completeOnboarding(page, 'self', { career: 'Data Analyst' });
  await expect(page.getByText('Independent learner', { exact: true })).toBeVisible();
  await expect(page.getByText('YOUR INDEPENDENT LEARNING WORKSPACE')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Academic overview' })).toHaveCount(0);
  const profile = await (await page.request.get(`${API}/users/me/profile`, { headers: { Authorization: `Bearer ${await token(page)}` } })).json();
  expect(profile).toMatchObject({ learner_type: 'self', institution: null, qualification: null, guardian_consent_status: 'not_required' });
  await page.goto('/dashboard/roadmap');
  await expect(page.getByRole('heading', { name: /roadmap/i }).first()).toBeVisible();
});

test('super admin provisions an admin who must change the temporary password and sees only granted sections', async ({ page }) => {
  test.setTimeout(180000);
  await login(page, 'super_admin');
  await expect(page.getByRole('heading', { name: 'Security in the last 24 hours' })).toBeVisible();
  await page.getByRole('button', { name: 'Staff accounts', exact: true }).click();
  const username = `admin_e2e${Date.now() % 100000}`;
  await page.locator('#staff-name').fill('Verification Admin');
  await page.locator('#staff-username').fill(username);
  await page.locator('#staff-role').selectOption('admin');
  for (const name of ['Learner accounts', 'Support & contact']) await page.getByLabel(name).uncheck();
  await page.getByLabel('Academic verification').check();
  await page.getByRole('button', { name: 'Create account' }).click();
  const secret = page.locator('.secret-box code');
  await expect(secret).toBeVisible();
  const temporary = (await secret.innerText()).trim();
  expect(temporary.length).toBeGreaterThanOrEqual(16);
  await expect(page.getByRole('cell', { name: username })).toBeVisible();

  await logout(page);
  await page.goto('/staff/login');
  await page.getByLabel('Username').fill(username);
  await page.getByLabel('Password', { exact: true }).fill(temporary);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL(/staff\/change-password$/);
  await page.getByLabel('Temporary password').fill(temporary);
  await page.getByLabel('New password', { exact: true }).fill('Verify-Desk-2026!');
  await page.getByLabel('Confirm new password').fill('Verify-Desk-2026!');
  await page.getByRole('button', { name: 'Save new password' }).click();
  await expect(page).toHaveURL(/admin$/);
  await expect(page.getByRole('button', { name: 'Verification', exact: true })).toBeVisible();
  for (const hidden of ['Staff accounts', 'Audit log', 'Accounts', 'Skills', 'Platform overview']) await expect(page.getByRole('button', { name: hidden, exact: true })).toHaveCount(0);
  const auth = { Authorization: `Bearer ${await token(page)}` };
  expect((await page.request.get(`${API}/admin/audit-events`, { headers: auth })).status()).toBe(403);
  expect((await page.request.post(`${API}/staff-accounts`, { headers: auth, data: { full_name: 'Sneaky', username: 'sneaky_admin', role: 'admin' } })).status()).toBe(403);
  expect((await page.request.get(`${API}/super-admin/overview`, { headers: auth })).status()).toBe(403);
});

test('faculty portal is department-scoped and staff cannot use student sign-in', async ({ page }) => {
  test.setTimeout(120000);
  await login(page, 'faculty');
  for (const hidden of ['Audit log', 'Staff accounts', 'Accounts', 'Institution']) await expect(page.getByRole('button', { name: hidden, exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Verification', exact: true }).click();
  await expect(page.getByText(/No pending documents in your scope/)).toBeVisible();
  const auth = { Authorization: `Bearer ${await token(page)}` };
  expect((await page.request.get(`${API}/admin/users`, { headers: auth })).status()).toBe(403);
  await logout(page);

  // Staff are refused at the email sign-in, even with the right password; students are refused at staff sign-in.
  const refused = await page.request.post(`${API}/auth/login`, { data: { email: 'admin@browser.example.com', password: PASSWORD } });
  expect(refused.status()).toBe(403);
  expect((await refused.json()).detail).toContain('username');
  const student = await page.request.post(`${API}/auth/staff/login`, { data: { username: 'student', password: PASSWORD } });
  expect(student.status()).toBe(401);
  await page.goto('/staff/login');
  await page.getByLabel('Username').fill('browser_admin');
  await page.getByLabel('Password', { exact: true }).fill('wrong-password-1');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.locator('.auth-message')).toHaveText('Invalid username or password');
  await page.getByRole('button', { name: 'Forgot password?' }).click();
  await expect(page.getByText('Staff passwords are not reset by email.')).toBeVisible();
});

test('learners cannot read each other’s documents or reach staff APIs', async ({ page }) => {
  test.setTimeout(150000);
  const first = await registerStudent(page, 'Isolation One');
  await login(page, first);
  await completeOnboarding(page, 'college', { enrollment: 'ISO-1' });
  const firstAuth = { Authorization: `Bearer ${await token(page)}` };
  const upload = await page.request.post(`${API}/users/me/academic-documents`, { headers: firstAuth, multipart: { document_type: 'id_card', title: 'ID card', file: { name: 'id.pdf', mimeType: 'application/pdf', buffer: PDF } } });
  expect(upload.status()).toBe(201);
  const doc = await upload.json();
  await logout(page);

  const second = await registerStudent(page, 'Isolation Two');
  await login(page, second);
  await completeOnboarding(page, 'self');
  const auth = { Authorization: `Bearer ${await token(page)}` };
  expect((await page.request.get(`${API}/users/me/academic-documents/${doc.id}/file`, { headers: auth })).status()).toBe(404);
  expect((await page.request.delete(`${API}/users/me/academic-documents/${doc.id}`, { headers: auth })).status()).toBe(404);
  expect(await (await page.request.get(`${API}/users/me/academic-documents`, { headers: auth })).json()).toEqual([]);
  for (const [method, url] of [['get', '/staff/academic-documents'], ['get', '/staff-accounts'], ['get', '/admin/users'], ['get', '/admin/contact-messages'], ['get', '/super-admin/overview']]) {
    expect((await page.request[method](`${API}${url}`, { headers: auth })).status(), url).toBe(403);
  }
  // A student cannot promote themself through the profile API.
  expect((await page.request.patch(`${API}/users/me/profile`, { headers: auth, data: { institution_status: 'verified' } })).status()).toBe(422);
  await page.goto('/admin');
  await expect(page.getByRole('heading', { name: 'Staff access required.' })).toBeVisible();
});

test('public contact form works without signing in', async ({ page }) => {
  await page.goto('/contact');
  await page.getByRole('button', { name: 'Send message' }).click();
  await expect(page.getByText('Enter your name.')).toBeVisible();
  await page.getByLabel('Your name').fill('Asha Verma');
  await page.getByLabel('Email').fill('asha@browser.example.com');
  await page.getByLabel('What is it about?').selectOption('institution');
  await page.getByLabel('Subject').fill('Campus pilot');
  await page.getByLabel('Message').fill('We would like to discuss a campus pilot for our college.');
  await page.getByRole('button', { name: 'Send message' }).click();
  await expect(page.getByRole('heading', { name: 'Message received' })).toBeVisible();
});
