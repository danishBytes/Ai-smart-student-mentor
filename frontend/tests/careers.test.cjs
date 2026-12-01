/* eslint-disable @typescript-eslint/no-require-imports -- Node harness transpiles the existing TypeScript sources. */
const { test, beforeEach } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');
require.extensions['.ts'] = (module, filename) => module._compile(ts.transpileModule(fs.readFileSync(filename, 'utf8'), {compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText, filename);
process.env.NEXT_PUBLIC_API_URL = 'https://api.example.test';
const auth = require('../src/lib/auth.ts');
const { studentApi, targetValue } = require('../src/lib/student-api.ts');
const response = (data, status = 200) => new Response(JSON.stringify(data), {status});
class Storage { values = new Map(); getItem(k) {return this.values.get(k) ?? null;} setItem(k,v) {this.values.set(k,v);} removeItem(k) {this.values.delete(k);} }
beforeEach(() => {
  global.window = Object.assign(new EventTarget(), {localStorage:new Storage(),sessionStorage:new Storage()});
  auth.saveSession({access_token:`header.${Buffer.from(JSON.stringify({exp:Date.now()/1000+3600})).toString('base64url')}.sig`,refresh_token:'refresh',user:{id:'student',full_name:'Student',email:'student@example.test'}});
  global.fetch = async () => { throw new Error('Unexpected request'); };
});
test('target value matches the backend slug normalization exactly', () => {
  assert.equal(targetValue({name:'Software Engineer',slug:'software-engineer'}),'Software Engineer');
  assert.equal(targetValue({name:'  Data_Analyst ',slug:'data-analyst'}),'  Data_Analyst ');
  assert.equal(targetValue({name:'Backend Developer (Python)',slug:'backend-python'}),'backend-python');
  assert.equal(targetValue({name:'UI/UX Designer',slug:'ui-ux-designer'}),'ui-ux-designer');
  // The backend also matches the display name, so a clean name is used even when it differs from the slug.
  assert.equal(targetValue({name:'Python Backend Developer',slug:'backend-developer'}),'Python Backend Developer');
});
test('career and skill catalogs consume all pages and career detail uses the student route', async () => {
  const urls = [];
  global.fetch = async url => { urls.push(url); return response(url.includes('/careers/abc') ? {id:'abc',requirements:[]} : url.includes('offset=0') ? Array.from({length:100},(_,id)=>({id})) : []); };
  assert.equal((await studentApi.careerCatalog()).length,100);
  assert.match(urls[0],/\/api\/v1\/careers\?limit=100&offset=0$/); assert.match(urls[1],/offset=100$/);
  await studentApi.skillCatalog(); assert.match(urls[2],/\/api\/v1\/skills\?/);
  assert.deepEqual(await studentApi.career('abc'),{id:'abc',requirements:[]});
  assert.match(urls.at(-1),/\/api\/v1\/careers\/abc$/);
});
test('setting a target career patches only the target role', async () => {
  const calls = [];
  global.fetch = async (url, options) => { calls.push({url,method:options.method,body:JSON.parse(options.body)}); return response({target_role:'Software Engineer'}); };
  await studentApi.setTargetRole('Software Engineer');
  assert.equal(calls[0].method,'PATCH'); assert.match(calls[0].url,/\/api\/v1\/users\/me\/profile$/);
  assert.deepEqual(calls[0].body,{target_role:'Software Engineer'});
});
test('mentor readiness is read from the boolean ready flag', () => {
  const page = fs.readFileSync(require.resolve('../src/app/dashboard/ai-tutor/page.tsx'),'utf8');
  assert.match(page,/!status\.data\.ready/); assert.doesNotMatch(page,/message !== 'Ready'/);
});
