// Real-model AI Mentor browser verification against trialshopy_dev_db (see playwright.mentor-live.config.cjs).
const { test, expect } = require('@playwright/test');
const fs = require('fs');
const path = require('path');

const SESSIONS = path.join(__dirname, '..', '.playwright-mentor-live.json');
const SHOTS = process.env.MENTOR_LIVE_SHOTS || path.join(__dirname, '..', '..', 'backend', 'docs', 'evaluations', 'browser');
const MODEL = 240000; // a cold local model can take minutes

function session(who) {
  const all = JSON.parse(fs.readFileSync(SESSIONS, 'utf8'));
  if (!all[who]) throw new Error(`No session for ${who}; start python -m tests.mentor_live_server`);
  return { ...all[who], id: `mentor-live-${who}`, persistent: false };
}
async function signIn(page, who) {
  await page.addInitScript(value => window.sessionStorage.setItem('trialshopy.session', value), JSON.stringify(session(who)));
  await page.goto('/dashboard/ai-tutor');
  await expect(page.getByRole('heading', { name: 'AI Mentor', exact: true })).toBeVisible({ timeout: 60000 });
}
async function newConversation(page, title) {
  // Conversation history lives in a slide-out drawer that starts closed.
  await page.getByRole('button', { name: 'Chat history', exact: true }).click();
  await page.getByLabel('New conversation title').fill(title);
  await page.getByRole('button', { name: 'New conversation', exact: true }).click();
  await expect(page.getByLabel('Message your mentor')).toBeEnabled();
}
async function ask(page, question) {
  const answers = page.locator('article[data-role="assistant"]');
  const before = await answers.count();
  await page.getByLabel('Message your mentor').fill(question);
  await page.getByRole('button', { name: 'Send message', exact: true }).click();
  // Loading state: composer locked and a status message while the model works.
  await expect(page.getByRole('status').filter({ hasText: 'Your mentor is preparing a response' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Sending…' })).toBeDisabled();
  await expect(page.getByLabel('Message your mentor')).toBeDisabled();
  await expect(answers).toHaveCount(before + 1, { timeout: MODEL });
  await expect(page.getByLabel('Message your mentor')).toHaveValue('');
  return answers.nth(before);
}
async function shot(page, name) {
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.screenshot({ path: path.join(SHOTS, name + '.png'), fullPage: true });
}
async function noHorizontalScroll(page) {
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll).toBeLessThanOrEqual(width + 1);
}

test('desktop: skill gaps, Markdown, citations, code, errors and history (student A)', async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 900 });
  await signIn(page, 'A');
  await expect(page.getByText('The AI Mentor is switched off')).toHaveCount(0);
  await expect(page.getByText('The AI Mentor is offline')).toHaveCount(0);
  const title = `Browser verification ${new Date().toISOString().slice(0, 16)}`;
  await newConversation(page, title);
  await expect(page.getByText('Ask your mentor a question to begin.')).toBeVisible();

  // 1. Skill gaps: every skill from the deterministic service, rendered as Markdown.
  const recordResponse = await page.request.get('http://localhost:8200/api/v1/intelligence/skill-gaps', {
    headers: { Authorization: `Bearer ${session('A').access_token}` },
  });
  expect(recordResponse.ok()).toBeTruthy();
  const record = await recordResponse.json();
  expect(record.status).toBe('ready');
  expect(record.skills.map(skill => skill.skill_name).sort()).toEqual(['JavaScript', 'Python', 'SQL']);
  const gaps = await ask(page, 'Explain my skill gaps using my actual assessment data.');
  for (const skill of record.skills) {
    const item = gaps.locator('li').filter({ has: page.locator('strong', { hasText: new RegExp(`^${skill.skill_name}$`) }) }).first();
    if (skill.skill_name === 'JavaScript') {
      expect(skill.status).toBe('no_assessment_evidence');
      expect(skill.measured_level).toBeNull();
      await expect(item).toContainText(`not assessed yet, so your level is unknown (target ${skill.required_level})`);
    } else {
      expect(skill.status).toBe('skill_gap');
      expect(skill.measured_level).not.toBeNull();
      expect(skill.priority_rank).toBeGreaterThan(0);
      await expect(item).toContainText(`skill gap (priority ${skill.priority_rank}). Measured level ${skill.measured_level} of 5, target ${skill.required_level}, gap ${skill.gap}.`);
    }
  }
  expect(await gaps.locator('li strong').count()).toBeGreaterThanOrEqual(3); // **bold** rendered, not literal
  expect(await gaps.innerText()).not.toContain('**');
  // The scale note is its own italic paragraph, not text folded into the last bullet.
  await expect(gaps.locator('p > span > em', { hasText: 'Levels use a 0-5 scale' })).toBeVisible();
  expect(await gaps.locator('li', { hasText: 'Levels use' }).count()).toBe(0);
  expect(await gaps.innerText()).not.toMatch(/(^|\s)_Levels/);
  expect(await gaps.innerText()).not.toMatch(/STUDENT RECORD|TRUSTED SOURCES/);
  await expect(gaps.locator('h3', { hasText: 'Sources' })).toHaveCount(0); // personal answers cite no documents
  await shot(page, 'desktop-skill-gaps');

  // 2. Code rendering for a general question.
  const code = await ask(page, 'Write a Python function to reverse a string.');
  await expect(code.locator('pre code, code').first()).toBeVisible();
  expect(await code.innerText()).not.toContain('```');

  // 3. Catalog question with citations.
  const catalog = await ask(page, 'Which Trialshopy resources can help me learn JavaScript?');
  await expect(catalog.locator('h3', { hasText: 'Sources' })).toBeVisible();
  expect(await catalog.innerText()).not.toMatch(/\]\(https?:/); // Markdown links render as links
  const source = catalog.locator('details').first();
  await expect(source.locator('summary')).toContainText(/\[S\d\] .*JavaScript.* · Version \d+/);
  await source.locator('summary').click();
  await expect(source.getByRole('link')).toBeVisible();
  await shot(page, 'desktop-citations');

  // 4. Error state: the provider times out. The typed message is kept and nothing is lost.
  await page.route('**/api/v1/mentor/conversations/*/messages', route => route.request().method() === 'POST'
    ? route.fulfill({ status: 504, contentType: 'application/json', body: JSON.stringify({ detail: 'Mentor provider timed out' }) })
    : route.continue());
  await page.getByLabel('Message your mentor').fill('This request will fail.');
  await page.getByRole('button', { name: 'Send message', exact: true }).click();
  await expect(page.getByRole('alert').filter({ hasText: 'Mentor provider timed out' })).toBeVisible();
  await expect(page.getByLabel('Message your mentor')).toHaveValue('This request will fail.');
  await expect(page.locator('article[data-role="assistant"]')).toHaveCount(3);
  await shot(page, 'desktop-error');
  await page.unroute('**/api/v1/mentor/conversations/*/messages');

  // 5. History survives a reload, in order.
  await page.reload();
  await page.getByRole('button', { name: 'Chat history', exact: true }).click();
  await page.getByRole('navigation', { name: 'Conversations' }).getByRole('button', { name: title }).click();
  const log = page.getByRole('log', { name: 'Message history' });
  await expect(log.locator('article')).toHaveCount(6);
  await expect(log.locator('article').nth(0)).toContainText('Explain my skill gaps');
  await expect(log.locator('article').nth(1)).toContainText('JavaScript');
  await expect(log.locator('article').nth(4)).toContainText('Which Trialshopy resources');
  await noHorizontalScroll(page);
});

test('desktop: student B record matches the Skills page and stays isolated', async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 900 });
  await signIn(page, 'B');
  await newConversation(page, 'Browser verification B');
  const answer = await ask(page, 'Explain my skill gaps.');
  const text = await answer.innerText();
  expect(text).toMatch(/JavaScript: skill gap \(priority 1\)\. Measured level 0 of 5, target 4, gap 4\./);
  expect(text).toMatch(/SQL: not assessed yet, so your level is unknown/);
  expect(text).not.toMatch(/Computer Science|Software Developer/); // student A's data
  await shot(page, 'desktop-student-b-skill-gaps');

  await page.goto('/dashboard/skills');
  const table = page.getByRole('table');
  await expect(table.getByRole('row', { name: /JavaScript/ })).toContainText(/0\s*4\s*4/);
  await expect(table.getByRole('row', { name: /SQL/ })).toContainText(/Unknown\s*4\s*Unknown/);
  await shot(page, 'desktop-student-b-skills-page');
});

test('mobile: conversation list, Markdown answer and composer fit a phone (student A)', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, 'A');
  await noHorizontalScroll(page);
  // Conversation history starts in a closed drawer, so it never pushes the chat below the fold.
  await expect(page.getByRole('navigation', { name: 'Conversations' })).toBeHidden();
  await newConversation(page, 'Browser verification mobile');
  const answer = await ask(page, 'What should I learn next?');
  await expect(answer.locator('li').first()).toBeVisible();
  await expect(answer).toContainText('JavaScript');
  await noHorizontalScroll(page);
  const box = await answer.boundingBox();
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(391);
  await expect(page.getByRole('button', { name: 'Send message', exact: true })).toBeVisible();
  await shot(page, 'mobile-answer');
});

// A student without a completed profile cannot open the Mentor: the student shell sends them to
// onboarding first. (The Mentor's own "complete your profile" answer is covered by the API evaluation.)
test('student without a profile is routed to onboarding before the Mentor', async ({ page }) => {
  test.skip(!JSON.parse(fs.readFileSync(SESSIONS, 'utf8')).none, 'no profile-less student in trialshopy_dev_db');
  await page.addInitScript(value => window.sessionStorage.setItem('trialshopy.session', value), JSON.stringify(session('none')));
  await page.goto('/dashboard/ai-tutor');
  await expect(page).toHaveURL(/onboarding$/, { timeout: 60000 });
  await expect(page.getByRole('heading', { name: /set up your learning profile|build your learning profile/ })).toBeVisible();
  await shot(page, 'desktop-no-profile-onboarding');
});
