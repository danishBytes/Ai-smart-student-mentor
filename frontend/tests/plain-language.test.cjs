/* eslint-disable @typescript-eslint/no-require-imports -- Node harness transpiles the existing TypeScript sources. */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');
require.extensions['.ts'] = (module, filename) => module._compile(ts.transpileModule(fs.readFileSync(filename, 'utf8'), {compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText, filename);
const { plainSentence, plainSentences, plainTitle, friendlyMentorMessage } = require('../src/lib/plain-language.ts');

test('career next actions read as plain steps', () => {
  assert.equal(plainSentence('Assess or reassess Python to establish current evidence.'), 'Take a quiz on Python to find your level.');
  assert.equal(plainSentence('Practice SQL toward catalog level 4, then reassess.'), 'Practise SQL until you reach level 4, then retake the quiz.');
});

test('internal scoring sentences are hidden and unknown sentences pass through unchanged', () => {
  assert.deepEqual(plainSentences([
    'Weighted gap points 3; measured-proficiency difficulty fit 0.5000.',
    'Explicit format preference factor 1.',
    'SQL: measured 2/5, required 4/5, gap 2, importance 0.8.',
    'A sentence the rules do not know.',
  ]), ['SQL: you’re at level 2 and your goal needs level 4.', 'A sentence the rules do not know.']);
});

test('roadmap titles drop service wording', () => {
  assert.equal(plainTitle('Assess or reassess Statistics'), 'Take a quiz on Statistics');
  assert.equal(plainTitle('Learn with SQLBolt'), 'Learn with SQLBolt');
});

test('mentor status keeps the headline but never shows administrator set-up instructions', () => {
  const off = friendlyMentorMessage('The AI Mentor is switched off. Administrator: set MENTOR_PROVIDER=ollama in backend/.env and restart the backend.');
  assert.match(off, /^The AI Mentor is switched off\./);
  assert.doesNotMatch(off, /MENTOR_PROVIDER|backend\/|Administrator/);
  const offline = friendlyMentorMessage('The AI Mentor is offline because the local AI engine (Ollama) is not running. Administrator: start Ollama.');
  assert.match(offline, /^The AI Mentor is offline\. /);
  assert.doesNotMatch(offline, /Ollama/);
  assert.match(friendlyMentorMessage('The local AI model is loading (cold start). This can take one to two minutes.'), /cold start/);
  assert.equal(friendlyMentorMessage('Please check your input.'), 'Please check your input.');
});
