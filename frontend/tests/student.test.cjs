/* eslint-disable @typescript-eslint/no-require-imports -- Node harness transpiles the existing TypeScript sources. */
const { test, beforeEach } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const ts = require('typescript');
require.extensions['.ts'] = (module, filename) => module._compile(ts.transpileModule(fs.readFileSync(filename, 'utf8'), {compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText, filename);
process.env.NEXT_PUBLIC_API_URL = 'https://api.example.test';
const auth = require('../src/lib/auth.ts');
const { studentApi, errorMessage, safeUrl } = require('../src/lib/student-api.ts');
const { ApiError } = require('../src/lib/api.ts');
const response = (data, status = 200) => new Response(JSON.stringify(data), {status});
const tick = () => new Promise(resolve => setImmediate(resolve));
class Storage { values = new Map(); getItem(k) {return this.values.get(k) ?? null;} setItem(k,v) {this.values.set(k,v);} removeItem(k) {this.values.delete(k);} }
beforeEach(() => {
  global.window = Object.assign(new EventTarget(), {localStorage:new Storage(),sessionStorage:new Storage()});
  auth.saveSession({access_token:`header.${Buffer.from(JSON.stringify({exp:Date.now()/1000+3600})).toString('base64url')}.sig`,refresh_token:'refresh',user:{id:'student',full_name:'Student',email:'student@example.test'}});
  global.fetch = async () => { throw new Error('Unexpected request'); };
});
test('feature requests use the existing authenticated API client and consume all pages', async () => {
  const urls = [];
  global.fetch = async (url, options) => { urls.push(url); assert.equal(options.headers.get('Authorization'), `Bearer ${auth.getSession().access_token}`); return response(url.includes('offset=0') ? Array.from({length:100}, (_,id) => ({id})) : [{id:100}]); };
  assert.equal((await studentApi.assessments()).length,101);
  assert.equal(urls.length,2); assert.match(urls[1], /limit=100&offset=100$/);
});
test('profile 404 is empty, other permission and network failures remain errors', async () => {
  global.fetch = async () => response({detail:'No profile'},404);
  assert.equal(await studentApi.profile(),null);
  for (const status of [403,422]) {
    global.fetch = async () => response({detail:'Rejected'},status);
    await assert.rejects(studentApi.profile(), e => e.status === status);
  }
  global.fetch = async () => {throw new TypeError('Failed to fetch');};
  await assert.rejects(studentApi.summary(), e => e.status === 0 && /Could not reach the Trialshopy server/.test(e.message));
  global.fetch = async () => response({detail:'The server’s database is not up to date.',code:'schema_outdated'},503);
  await assert.rejects(studentApi.summary(), e => { assert.equal(errorMessage(e),'The server’s database is not up to date.'); return e.status === 503; });
  global.fetch = async () => response(null);
  await assert.rejects(studentApi.summary(), /empty response/);
  assert.equal(await studentApi.roadmap(),null);
});
test('assessment start, execution, submit and result use exact answers including false', async () => {
  const calls = [];
  global.fetch = async (url, options) => {calls.push({url,method:options.method,body:options.body && JSON.parse(options.body)}); return response({id:'attempt',status:'completed',score:2,max_score:2});};
  await studentApi.start('assessment'); await studentApi.attempt('attempt');
  await studentApi.submit('attempt',[{question_id:'q1',submitted_answer:false},{question_id:'q2',submitted_answer:' exact option '}]); await studentApi.result('attempt');
  assert.match(calls[0].url,/assessments\/assessment\/attempts$/); assert.equal(calls[0].method,'POST');
  assert.deepEqual(calls[2].body,{answers:[{question_id:'q1',submitted_answer:false},{question_id:'q2',submitted_answer:' exact option '}]});
  assert.match(calls[3].url,/attempt\/result$/);
});
test('resource updates and completion have distinct contracts and cumulative minutes', async () => {
  const calls = [];
  global.fetch = async (url, options) => {calls.push({url,method:options.method,body:JSON.parse(options.body)}); return response({percent:100,minutes_spent:60});};
  await studentApi.progress('m','r',75,45); await studentApi.complete('m','r',60); await studentApi.milestone('m','completed');
  assert.deepEqual(calls[0].body,{percent:75,minutes_spent:45}); assert.equal(calls[0].method,'PUT');
  assert.deepEqual(calls[1].body,{minutes_spent:60}); assert.match(calls[1].url,/\/complete$/); assert.equal(calls[1].method,'POST');
  assert.deepEqual(calls[2].body,{status:'completed'});
});
test('mentor conversation creation, send, history and citations use backend responses', async () => {
  const source = {id:'source',title:'Reference',origin:'https://example.test/reference',text:'Evidence',version:1};
  const calls = [];
  global.fetch = async (url, options) => {
    calls.push({url,body:options.body && JSON.parse(options.body)});
    if (url.endsWith('/conversations')) return response({id:'conversation',title:'Learning'});
    const message = {id:'message',role:'assistant',content:'Answer',citations:[source]};
    return response(options.method === 'POST' ? message : [message]);
  };
  const conversation = await studentApi.newConversation('Learning');
  const answer = await studentApi.send(conversation.id,'Explain this');
  assert.deepEqual(answer.citations,[source]);
  assert.deepEqual((await studentApi.messages(conversation.id))[0],answer);
  // No language means the backend uses the learner's preferred language; an explicit choice is sent as-is.
  assert.deepEqual(calls[1].body,{content:'Explain this'});
  await studentApi.send(conversation.id,'Samjhao','hinglish');
  assert.deepEqual(calls.at(-1).body,{content:'Samjhao',language:'hinglish'});
});
test('API error labels retain validation details and source links reject executable schemes', () => {
  for (const status of [401,403,404,422,429]) assert.match(errorMessage(new ApiError('backend detail',status,{})),/backend detail/);
  assert.equal(safeUrl('javascript:alert(1)'),undefined); assert.equal(safeUrl('file:///secret'),undefined);
  assert.equal(safeUrl('https://example.test/source'),'https://example.test/source');
});
// Lightweight hook harness, consistent with the existing auth tests. No browser E2E is implied.
function harness(file, overrides = {}) {
  const slots = []; let cursor = 0; const effects = []; const redirects = [];
  const jsx = (type,props) => ({type,props});
  const exports = {};
  const react = {
    useState(initial) { const i = cursor++; if (!(i in slots)) slots[i] = initial; return [slots[i],value => {slots[i] = typeof value === 'function' ? value(slots[i]) : value;}]; },
    useEffect(fn) {effects.push(fn);}, useCallback:fn => fn,
  };
  vm.runInNewContext(ts.transpileModule(fs.readFileSync(file,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX,target:ts.ScriptTarget.ES2020}}).outputText, {exports,require:name => {
    if (overrides[name]) return overrides[name];
    if(name === 'react') return react;
    if(name === 'react/jsx-runtime') return {jsx,jsxs:jsx};
    if(name === 'next/link') return 'a';
    if(name === 'next/navigation') return {useRouter:() => ({replace:url => redirects.push(url)}),usePathname:() => '/dashboard'};
    if(name === '@/lib/auth') return auth;
    if(name === '@/components/student/access') return {StudentGate: 'StudentGate'};
    if(name === '@/lib/student-api') return {studentApi,errorMessage,safeUrl};
    if(name === 'lucide-react') return {};
    if(name === '@/lib/plain-language') return {plainSentences:items => items,plainTitle:title => title,friendlyMentorMessage:text => text};
    throw new Error(name);
  }});
  return {exports,effects,redirects,render(fn = exports.default,props = {}) {cursor=0;return fn(props);}};
}
test('dashboard shell shows account navigation only while authenticated', async () => {
  const h = harness('src/app/dashboard/layout.tsx');
  assert.doesNotMatch(JSON.stringify(h.render(h.exports.DashboardShell,{children:'PRIVATE'})),/student-workspace/);
  const cleanup = h.effects[0](); await tick();
  assert.match(JSON.stringify(h.render(h.exports.DashboardShell,{children:'PRIVATE'})),/student-workspace/);
  auth.clearSession(); await tick();
  assert.doesNotMatch(JSON.stringify(h.render(h.exports.DashboardShell,{children:'PRIVATE'})),/student-workspace/);
  assert.deepEqual(h.redirects,['/login']); cleanup();
});
test('query hook exposes loading, success, errors and ignores late results after cleanup', async () => {
  const h = harness('src/components/student/ui.tsx');
  let finish; const load = () => new Promise(resolve => {finish=resolve;});
  const render = () => h.render(() => h.exports.useQuery(load));
  assert.equal(render().loading,true); const cleanup = h.effects[0](); await tick();
  finish({status:'ready'}); await tick(); assert.equal(render().data.status,'ready'); cleanup();
  const bad = harness('src/components/student/ui.tsx'); const fail = () => Promise.reject(new Error('offline'));
  bad.render(() => bad.exports.useQuery(fail)); bad.effects[0](); await tick();
  assert.match(bad.render(() => bad.exports.useQuery(fail)).error.message,/offline/);
  const late = harness('src/components/student/ui.tsx'); let resolve;
  const pending = () => new Promise(r => {resolve=r;});
  late.render(() => late.exports.useQuery(pending)); const stop = late.effects[0](); await tick(); stop(); resolve('stale'); await tick();
  assert.equal(late.render(() => late.exports.useQuery(pending)).data,undefined);
});

for (const entry of [0, 1]) test(`dashboard logout entry ${entry + 1} clears credentials, redirects home and blocks remount`, async () => {
  const h = harness('src/app/dashboard/layout.tsx');
  const render = () => h.render(h.exports.DashboardShell, {children:'PRIVATE'});
  render(); const stop = h.effects[0](); await tick();
  const buttons = [];
  function visit(node) {
    if (!node || typeof node !== 'object') return;
    if (Array.isArray(node)) { node.forEach(visit); return; }
    if (node.type === 'button' && JSON.stringify(node.props.children).includes('Log out')) buttons.push(node);
    visit(node.props?.children);
  }
  visit(render()); assert.equal(buttons.length, 2);
  let calls = 0;
  global.fetch = async (url, options) => {
    assert.match(url, /\/auth\/logout$/);
    assert.equal(JSON.parse(options.body).refresh_token, 'refresh');
    calls++; return response({message:'ok'});
  };
  await buttons[entry].props.onClick(); await tick();
  assert.equal(calls, 1);
  assert.equal(auth.getSession(), null);
  assert.equal(window.localStorage.values.size, 0);
  assert.equal(window.sessionStorage.values.size, 0);
  assert.ok(h.redirects.length > 0);
  assert.ok(h.redirects.every(path => path === '/'));
  assert.doesNotMatch(JSON.stringify(render()), /student-workspace/);
  stop();
  const revisit = harness('src/app/dashboard/layout.tsx');
  revisit.render(revisit.exports.DashboardShell, {children:'PRIVATE'});
  const stopRevisit = revisit.effects[0](); await tick();
  assert.doesNotMatch(JSON.stringify(revisit.render(revisit.exports.DashboardShell, {children:'PRIVATE'})), /student-workspace/);
  assert.deepEqual(revisit.redirects, ['/']); stopRevisit();
});
