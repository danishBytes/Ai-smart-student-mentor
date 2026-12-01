/* eslint-disable @typescript-eslint/no-require-imports -- Node CommonJS harness loads TypeScript through a compiler hook. */
const { test, beforeEach } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');
// Use the installed compiler; no test framework or emitted application files needed.
require.extensions['.ts'] = (module, filename) => {
  module._compile(ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText, filename);
};
process.env.NEXT_PUBLIC_API_URL = 'https://api.example.test';
class Storage {
  values = new Map();
  getItem(key) { return this.values.get(key) ?? null; }
  setItem(key, value) { this.values.set(key, String(value)); }
  removeItem(key) { this.values.delete(key); }
}
const auth = require('../src/lib/auth.ts');
const { apiRequest, ApiError } = require('../src/lib/api.ts');
const token = (exp = Date.now() / 1000 + 3600) => `header.${Buffer.from(JSON.stringify({exp})).toString('base64url')}.signature`;
const login = (name = 'Alice') => ({ access_token: token(), refresh_token: `refresh-${name}`, user: {id: name, full_name: name, email: `${name}@test.example`} });
const response = (body, status = 200) => new Response(JSON.stringify(body), {status});
const tick = () => new Promise(resolve => setImmediate(resolve));
beforeEach(() => {
  global.window = Object.assign(new EventTarget(), {localStorage: new Storage(), sessionStorage: new Storage()});
  global.fetch = async () => { throw new Error('Unexpected request'); };
});
test('normal login and Google default save both tokens in sessionStorage', () => {
  const data = login(); auth.saveSession(data);
  assert.equal(auth.getSession().refresh_token, data.refresh_token);
  assert.equal(auth.getSession().access_token, data.access_token);
  assert.equal(window.localStorage.values.size, 0);
  assert.equal(window.sessionStorage.values.size, 1);
});
test('remember me and switching accounts remove all old credentials', () => {
  auth.saveSession(login(), true);
  assert.equal(window.localStorage.values.size, 1);
  window.sessionStorage.setItem('user', 'old');
  auth.saveSession(login('Bob'));
  assert.equal(auth.getSession().user.full_name, 'Bob');
  assert.equal(window.localStorage.values.size, 0);
  assert.equal(window.sessionStorage.values.size, 1);
});
test('legacy and conflicting sessions fail closed', () => {
  window.localStorage.setItem('access_token', 'old');
  assert.equal(auth.getSession(), null);
  auth.saveSession(login(), true);
  window.sessionStorage.setItem('trialshopy.session', window.localStorage.getItem('trialshopy.session'));
  assert.equal(auth.getSession(), null);
  assert.equal(window.localStorage.values.size, 0);
});
test('expired session rotates both tokens preserving user and storage mode', async () => {
  auth.saveSession({...login(), access_token: token(1)}, true);
  global.fetch = async (url, options) => {
    assert.ok(url.endsWith('/auth/refresh'));
    assert.deepEqual(JSON.parse(options.body), {refresh_token: 'refresh-Alice'});
    return response({access_token: token(), refresh_token: 'rotated'});
  };
  const session = await auth.validateSession();
  assert.equal(session.refresh_token, 'rotated');
  assert.equal(session.user.full_name, 'Alice');
  assert.equal(session.persistent, true);
});
test('concurrent and late 401 responses share one refresh and retry once', async () => {
  const original = auth.saveSession(login()); let refreshes = 0; let requests = 0;
  const next = token(Date.now()/1000 + 7200);
  global.fetch = async (url, options) => {
    if (url.endsWith('/auth/refresh')) { refreshes++; await tick(); return response({access_token: next, refresh_token: 'rotated'}); }
    requests++;
    if (options.headers.get('Authorization') === `Bearer ${original.access_token}`) {
      if (requests === 2) { await tick(); await tick(); }
      return response({detail:'expired'}, 401);
    }
    assert.equal(options.headers.get('Authorization'), `Bearer ${next}`);
    return response({ok:true});
  };
  assert.deepEqual(await Promise.all([apiRequest('/private'), apiRequest('/private')]), [{ok:true},{ok:true}]);
  assert.equal(refreshes, 1); assert.equal(requests, 4);
});
test('invalid refresh clears session and preserves original HTTP status', async () => {
  auth.saveSession(login()); let calls = 0;
  global.fetch = async () => { calls++; return response({detail:'invalid'}, 401); };
  await assert.rejects(apiRequest('/private'), e => e instanceof ApiError && e.status === 401);
  assert.equal(calls, 2); assert.equal(auth.getSession(), null);
});
test('403 and public login 401 never refresh or clear an existing account', async () => {
  auth.saveSession(login()); let calls = 0;
  global.fetch = async url => { calls++; return response({detail:'denied'}, url.endsWith('/login') ? 401 : 403); };
  await assert.rejects(apiRequest('/private'), e => e.status === 403);
  await assert.rejects(apiRequest('/api/v1/auth/login'), e => e.status === 401);
  assert.equal(calls, 2); assert.ok(auth.getSession());
});
test('second 401 clears the session without recursive refresh', async () => {
  auth.saveSession(login()); let calls = 0;
  global.fetch = async url => { calls++; return url.endsWith('/refresh') ? response({access_token:token(), refresh_token:'new'}) : response({},401); };
  await assert.rejects(apiRequest('/private'), e => e.status === 401);
  assert.equal(calls, 3); assert.equal(auth.getSession(), null);
});
test('logout revokes before clearing and tolerates backend failure', async () => {
  for (const fail of [false, true]) {
    auth.saveSession(login());
    global.fetch = async (url, options) => {
      assert.ok(auth.getSession()); assert.ok(url.endsWith('/logout'));
      assert.deepEqual(JSON.parse(options.body), {refresh_token:'refresh-Alice'});
      if (fail) throw new Error('offline');
      return response({message:'ok'});
    };
    await auth.logout(); assert.equal(auth.getSession(), null);
  }
});
test('in-flight refresh cannot overwrite a switched account', async () => {
  auth.saveSession(login()); let finish;
  global.fetch = () => new Promise(resolve => {finish = resolve;});
  const pending = auth.refreshSession(); auth.saveSession(login('Bob'));
  finish(response({access_token:token(), refresh_token:'old-account'}));
  assert.equal(await pending, null); assert.equal(auth.getSession().user.id, 'Bob');
});
test('navbar and dashboard subscriptions receive matching user and logout state', async () => {
  const navbar = []; const dashboard = [];
  const stop1 = auth.watchSession(s => navbar.push(s?.user.id ?? null));
  const stop2 = auth.watchSession(s => dashboard.push(s?.user.id ?? null));
  await tick(); auth.saveSession(login()); await tick(); auth.clearSession(); await tick();
  stop1(); stop2();
  assert.deepEqual(navbar, [null, 'Alice', null]); assert.deepEqual(dashboard, navbar);
});
test('logout waits for rotation and revokes the rotated refresh token', async () => {
  auth.saveSession(login()); let finish; const revoked = [];
  global.fetch = async (url, options) => {
    if(url.endsWith('/refresh')) return new Promise(resolve => {finish = resolve;});
    revoked.push(JSON.parse(options.body).refresh_token); return response({});
  };
  const pending = auth.refreshSession(); const leaving = auth.logout();
  finish(response({access_token: token(), refresh_token:'rotated'}));
  await pending; await leaving;
  assert.deepEqual(revoked, ['rotated']); assert.equal(auth.getSession(), null);
});

test('dashboard layout preserves the guarded page segment and redirects a missing session to /login', async () => {
  const vm = require('node:vm');
  const source = ts.transpileModule(fs.readFileSync('src/app/dashboard/layout.tsx', 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2020 },
  }).outputText;
  auth.saveSession(login()); auth.clearSession();
  const effects = []; const redirects = []; const states = [];
  const exports = {};
  const jsx = (type, props) => ({type, props});
  vm.runInNewContext(source, {
    exports,
    require: name => {
      if(name === 'react/jsx-runtime') return {jsx, jsxs:jsx};
      if(name === 'react') return {
        useEffect: fn => effects.push(fn), useMemo: fn => fn(),
        useState: initial => [initial, value => states.push(value)],
      };
      if(name === 'next/navigation') return {useRouter: () => ({replace: url => redirects.push(url)}), usePathname: () => '/dashboard'};
      if(name === 'next/link') return 'a';
      if(name === '@/lib/auth') return auth;
      if(name === '@/components/student/access') return {StudentGate: 'StudentGate'};
      if(name === '@/lib/student-api') return {studentApi: {profile: async () => null}};
      if(name === 'lucide-react') return {};
      throw new Error(name);
    },
  });
  const rendered = exports.DashboardShell({children: 'Protected content'});
  assert.match(JSON.stringify(rendered), /Loading your dashboard/);
  assert.match(JSON.stringify(rendered), /Protected content/);
  const stop = effects[0](); await tick(); stop();
  assert.deepEqual(redirects, ['/login']);
  assert.deepEqual(states, [null, false]);
});
