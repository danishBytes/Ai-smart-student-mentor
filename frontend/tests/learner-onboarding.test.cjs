/* eslint-disable @typescript-eslint/no-require-imports -- Match the existing Node/TypeScript test harness. */
const { test, beforeEach } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');
require.extensions['.ts'] = (module, filename) => module._compile(ts.transpileModule(fs.readFileSync(filename, 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText, filename);
process.env.NEXT_PUBLIC_API_URL = 'https://api.example.test';
const auth = require('../src/lib/auth.ts');
const learner = require('../src/lib/learner-onboarding.ts');
const staff = require('../src/lib/staff.ts');

class Storage { data = new Map(); getItem(k) { return this.data.get(k) ?? null; } setItem(k, v) { this.data.set(k, v); } removeItem(k) { this.data.delete(k); } }
const response = (body, status = 200) => new Response(JSON.stringify(body), { status });
const token = () => `h.${Buffer.from(JSON.stringify({ exp: Date.now() / 1000 + 3600 })).toString('base64url')}.s`;
beforeEach(() => {
  global.window = Object.assign(new EventTarget(), { localStorage: new Storage(), sessionStorage: new Storage() });
  global.fetch = async () => { throw new Error('Unexpected request'); };
});
const base = (patch = {}) => ({ ...learner.learnerValues(null), age_band: '18_plus', preferred_language: 'en', learning_interests: ['Python'], learning_goal: 'Build things', ...patch });

test('learner type, age range and language are required first', () => {
  const errors = learner.validateLearner(learner.learnerValues(null), 0);
  assert.ok(errors.learner_type && errors.age_band);
  assert.equal(learner.learnerValues(null).preferred_language, 'en');
});

test('only college learners must give academic details', () => {
  assert.deepEqual(Object.keys(learner.validateLearner(base({ learner_type: 'college' }), 'all')).sort(), ['current_year', 'field_of_study', 'institution', 'qualification']);
  assert.deepEqual(Object.keys(learner.validateLearner(base({ learner_type: 'school' }), 'all')), ['grade_level']);
  assert.deepEqual(learner.validateLearner(base({ learner_type: 'self' }), 'all'), {});
});

test('interests and goal are required for everyone; formats are checked', () => {
  const errors = learner.validateLearner(base({ learner_type: 'self', learning_interests: [], learning_goal: ' ' }), 'all');
  assert.ok(errors.learning_interests && errors.learning_goal);
  assert.ok(learner.validateLearner(base({ learner_type: 'college', graduation_year: '27' })).graduation_year);
  assert.ok(learner.validateLearner(base({ learner_type: 'self', weekly_learning_hours: '200' })).weekly_learning_hours);
});

test('draft clears details that do not apply to the chosen learner type', () => {
  const values = base({ learner_type: 'self', institution: 'Old College', grade_level: 'Class 9', subjects: ['Maths'], graduation_year: '2026' });
  const draft = learner.learnerDraft(values);
  assert.equal(draft.learner_type, 'self');
  assert.equal(draft.education_level, 'Independent learner');
  assert.equal(draft.institution, null); assert.equal(draft.grade_level, null); assert.equal(draft.subjects, null); assert.equal(draft.graduation_year, null);
  const college = learner.learnerDraft(base({ learner_type: 'college', institution: ' EIT ', graduation_year: '2027', subjects: ['Maths'] }));
  assert.equal(college.institution, 'EIT'); assert.equal(college.graduation_year, 2027); assert.equal(college.subjects, null);
  for (const key of ['institution_status', 'guardian_consent_status']) assert.equal(key in draft, false);
});

test('resume step points at the first incomplete step', () => {
  assert.equal(learner.learnerResumeStep(learner.learnerValues(null)), 0);
  assert.equal(learner.learnerResumeStep(base({ learner_type: 'college' })), 1);
  assert.equal(learner.learnerResumeStep(base({ learner_type: 'school', grade_level: 'Class 7', learning_goal: '' })), 2);
  assert.equal(learner.learnerResumeStep(base({ learner_type: 'self' })), 3);
});

test('tags are trimmed, de-duplicated case-insensitively and capped', () => {
  assert.deepEqual(learner.addTag(['Python'], ' python '), ['Python']);
  assert.deepEqual(learner.addTag(['Python'], '  SQL '), ['Python', 'SQL']);
  assert.deepEqual(learner.addTag(Array.from({ length: 20 }, (_, i) => 't' + i), 'extra').length, 20);
  assert.deepEqual(learner.addTag([], '   '), []);
});

test('persist saves the draft before completing, and stops if the session changed', async () => {
  auth.saveSession({ access_token: token(), refresh_token: 'r', user: { id: 's', full_name: 'S', email: 's@test.example' } });
  const calls = [];
  global.fetch = async (url, options) => { calls.push({ url, method: options.method, body: options.body && JSON.parse(options.body) }); return response({ onboarding_status: url.endsWith('/complete') ? 'completed' : 'in_progress' }); };
  await learner.persistLearner(base({ learner_type: 'self' }), true);
  assert.match(calls[0].url, /profile\/draft$/); assert.equal(calls[0].body.learner_type, 'self'); assert.match(calls[1].url, /profile\/complete$/);
  await assert.rejects(learner.persistLearner(base({ learner_type: 'self' }), true, () => false), /session changed/);
  await assert.rejects(learner.persistLearner(base({ learner_type: 'college' }), true), /check your input/);
});

test('staff sessions without email are valid and route by role and password state', () => {
  const user = { id: 'a', full_name: 'Admin', email: null, role: 'admin', username: 'admin_x', must_change_password: true };
  const session = auth.saveSession({ access_token: token(), refresh_token: 'r', user });
  assert.equal(session.user.email, null);
  assert.equal(auth.homeFor(user), '/staff/change-password');
  assert.equal(auth.homeFor({ ...user, must_change_password: false }), '/admin');
  assert.equal(auth.homeFor({ ...user, role: 'student' }), '/dashboard');
  assert.equal(auth.isStaff({ role: 'faculty' }), true);
});

test('staff password feedback mirrors the backend policy', () => {
  assert.ok(staff.passwordProblems('short').length);
  assert.ok(staff.passwordProblems('Admin_danish-2026', 'admin_danish').includes('not your username or name'));
  assert.deepEqual(staff.passwordProblems('Lighthouse-Orbit-2026', 'admin_danish', 'Md Danish'), []);
});
