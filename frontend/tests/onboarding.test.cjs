/* eslint-disable @typescript-eslint/no-require-imports -- Match the existing Node/TypeScript test harness. */
const {test, beforeEach} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const ts = require('typescript');
require.extensions['.ts'] = (module, filename) => module._compile(ts.transpileModule(fs.readFileSync(filename, 'utf8'), {compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText, filename);
process.env.NEXT_PUBLIC_API_URL = 'https://api.example.test';
const auth = require('../src/lib/auth.ts');
const routing = require('../src/lib/student-routing.ts');
const onboarding = require('../src/lib/onboarding.ts');
const {studentApi, errorMessage} = require('../src/lib/student-api.ts');
const tick = () => new Promise(resolve => setImmediate(resolve));
const response = (body, status = 200) => new Response(JSON.stringify(body), {status});
const credentials = () => ({access_token:`h.${Buffer.from(JSON.stringify({exp:Date.now()/1000+3600})).toString('base64url')}.s`,refresh_token:'r',user:{id:'student',full_name:'Student',email:'student@test.example'}});
class Storage { data = new Map(); getItem(k) {return this.data.get(k) ?? null;} setItem(k,v) {this.data.set(k,v);} removeItem(k) {this.data.delete(k);} }
beforeEach(() => {
  global.window = Object.assign(new EventTarget(), {localStorage:new Storage(),sessionStorage:new Storage()});
  global.fetch = async () => {throw new Error('Unexpected request');};
});
const valid = () => ({...onboarding.profileValues(null),education_level:'Undergraduate',experience_level:'Beginner',target_role:'Engineer',learning_goal:'Build applications',weekly_learning_hours:'5'});

function harness(file, overrides = {}) {
  const slots = []; let cursor = 0; const effects = []; const redirects = [];
  const jsx = (type, props) => ({type,props}); const exports = {};
  vm.runInNewContext(ts.transpileModule(fs.readFileSync(file,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX,target:ts.ScriptTarget.ES2020}}).outputText,{exports,require:name => {
    if (name in overrides) return overrides[name];
    if (name === 'react') return {useState:initial => {const i=cursor++; if (!(i in slots)) slots[i]=typeof initial==='function'?initial():initial; return [slots[i],v=>{slots[i]=typeof v==='function'?v(slots[i]):v;}];},useEffect:fn=>effects.push(fn),useRef:v=>({current:v})};
    if (name === 'react/jsx-runtime') return {jsx,jsxs:jsx};
    if (name === 'next/navigation') return {useRouter:()=>({replace:url=>redirects.push(url)}),useSearchParams:()=>new URLSearchParams()};
    if (name === 'next/link') return 'a';
    if (name === '@/lib/auth') return auth;
    if (name === '@/lib/student-routing') return routing;
    if (name === '@/lib/student-api') return {studentApi,errorMessage};
    if (name === '@/lib/onboarding') return onboarding;
    if (name === '@/components/student/LearnerOnboarding') return {LearnerOnboarding:'LearnerOnboarding'};
    if (name === '@/components/student/ui' || name === './ui') return {Card:'Card',Heading:'Heading',Failure:'Failure'};
    if (name === '@/components/student/access') return {StudentGate:'StudentGate'};
    if (name === '@/lib/api') return require('../src/lib/api.ts');
    if (name === '@/components/GoogleSignInButton') return {GoogleSignInButton:'GoogleLogin'};
    if (name === 'lucide-react') return new Proxy({}, {get: (_, icon) => String(icon)});
    if (name.endsWith('.css')) return {};
    throw new Error(name);
  }});
  return {exports,effects,redirects,render(fn,props={}) {cursor=0;return fn(props);}};
}
function nodes(tree) {return !tree || typeof tree !== 'object' ? [] : [tree,...[tree.props?.children].flat(Infinity).flatMap(nodes)];}

test('route guard sends missing/incomplete profiles to onboarding and completed profiles to dashboard', async () => {
  auth.saveSession(credentials());
  for (const profile of [null,{onboarding_status:'not_started'},{onboarding_status:'in_progress'},{onboarding_status:'completed'}]) {
    for (const destination of ['/dashboard','/onboarding']) {
      global.fetch=async()=>profile ? response(profile) : response({},404);
      const h=harness('src/components/student/access.tsx');
      const props={destination,children:()=> 'PROTECTED'};
      assert.notEqual(h.render(h.exports.StudentGate,props),'PROTECTED');
      const stop=h.effects[0](); await tick();
      const expected=profile?.onboarding_status==='completed'?'/dashboard':'/onboarding';
      assert.equal(h.render(h.exports.StudentGate,props)==='PROTECTED',destination===expected);
      assert.deepEqual(h.redirects,destination===expected?[]:[expected]); stop();
    }
  }
});
test('unauthenticated access goes to login; profile API failures offer retry and never admit children', async () => {
  for (const destination of ['/onboarding','/dashboard']) {
    const h=harness('src/components/student/access.tsx'); const props={destination,children:()=> 'PRIVATE'};
    h.render(h.exports.StudentGate,props); const stop=h.effects[0](); await tick();
    assert.deepEqual(h.redirects,['/login']); stop();
  }
  auth.saveSession(credentials());
  for (const status of [403,500]) {
    global.fetch=async()=>response({detail:'Unavailable'},status);
    const h=harness('src/components/student/access.tsx'); const props={destination:'/dashboard',children:()=> 'PRIVATE'};
    h.render(h.exports.StudentGate,props); const stop=h.effects[0](); await tick();
    const tree=h.render(h.exports.StudentGate,props); assert.equal(tree.type,'Failure'); assert.equal(typeof tree.props.retry,'function'); assert.deepEqual(h.redirects,[]); stop();
  }
});
test('late profile results after logout or unmount cannot restore access', async () => {
  auth.saveSession(credentials()); let finish; global.fetch=()=>new Promise(r=>{finish=r;});
  const states=[]; const stop=routing.watchStudentAccess(s=>states.push(s)); await tick();
  auth.clearSession(); await tick(); finish(response({onboarding_status:'completed'})); await tick();
  assert.equal(states.at(-1).session,null); stop();
  auth.saveSession(credentials()); const later=[]; const cleanup=routing.watchStudentAccess(s=>later.push(s)); await tick(); cleanup();
  finish(response({onboarding_status:'completed'})); await tick(); assert.equal(later.length,1);
});
test('draft roundtrip preserves optional values, normalizes blanks and resumes first incomplete step', async () => {
  auth.saveSession(credentials()); let saved;
  global.fetch=async(url,options)=> {if(options.method==='PUT') saved=JSON.parse(options.body); return response({...saved,onboarding_status:'in_progress'});};
  const values={...valid(),institution:' Example College ',bio:'About me',target_role:''};
  await onboarding.persistOnboarding(values,false);
  assert.equal(saved.institution,'Example College'); assert.equal(saved.qualification,null); assert.equal(saved.weekly_learning_hours,5);
  const restored=onboarding.profileValues(await studentApi.profile()); assert.equal(restored.bio,'About me'); assert.equal(onboarding.resumeStep(restored),2);
});
test('completion validates every required field and hours before any write, then saves before completing', async () => {
  auth.saveSession(credentials());
  for (const field of ['education_level','experience_level','target_role','learning_goal']) await assert.rejects(onboarding.persistOnboarding({...valid(),[field]:' '},true),/check your input/);
  for (const hours of ['0','169','1.5','abc']) assert.ok(onboarding.validateOnboarding({...valid(),weekly_learning_hours:hours},'all').weekly_learning_hours);
  const calls=[]; global.fetch=async(url,options)=>{calls.push({url,options}); return response({onboarding_status:'completed'});};
  await onboarding.persistOnboarding({...valid(), weekly_learning_hours:''},true);
  assert.equal(JSON.parse(calls[0].options.body).weekly_learning_hours, null);
  assert.match(calls[0].url,/profile\/draft$/); assert.equal(calls[0].options.method,'PUT');
  assert.match(calls[1].url,/profile\/complete$/); assert.equal(calls[1].options.method,'POST'); assert.equal(calls[1].options.body,undefined);
});
test('failed draft prevents completion; completion failures remain retryable; account changes stop completion', async () => {
  auth.saveSession(credentials()); const calls=[];
  global.fetch=async url=>{calls.push(url);return response({detail:'Rejected'},422);};
  await assert.rejects(onboarding.persistOnboarding(valid(),true)); assert.equal(calls.length,1);
  global.fetch=async url=>url.endsWith('/draft')?response({}):response({detail:'Try later'},500);
  await assert.rejects(onboarding.persistOnboarding(valid(),true),/Try later/);
  global.fetch=async()=>response({});
  await assert.rejects(onboarding.persistOnboarding(valid(),true,()=>false),/session changed/);
});
test('password and Google login both establish a session and enter the guarded dashboard', async () => {
  for (const google of [false,true]) {
    const calls=[]; global.fetch=async(url)=>{calls.push(url);return response(credentials());};
    const h=harness('src/app/login/page.tsx');
    const page=h.render(h.exports.default);
    const formComponent=nodes(page).find(n=>typeof n.type==='function');
    let form=h.render(formComponent.type);
    if (google) {
      nodes(form).find(n=>n.type==='GoogleLogin').props.onSuccess({credential:'google-token'}); await tick();
    } else {
      nodes(form).find(n=>n.props?.id==='email').props.onChange({target:{value:'student@test.example'}});
      nodes(form).find(n=>n.props?.id==='password').props.onChange({target:{value:'password'}});
      form=h.render(formComponent.type); await form.props.onSubmit({preventDefault(){}});
    }
    assert.match(calls[0],google?/auth\/google$/:/auth\/login$/); assert.ok(auth.getSession()); assert.deepEqual(h.redirects,['/dashboard']);
  }
});
test('form keeps values across Back/Next, retains failed drafts, and redirects only after completion', async () => {
  const session=auth.saveSession(credentials()); const calls=[];
  let fail=true;
  global.fetch=async(url,options)=> {calls.push({url,body:options.body}); if(fail) throw new Error('offline'); return response({onboarding_status:url.endsWith('/complete')?'completed':'in_progress'});};
  const h=harness('src/app/onboarding/page.tsx');
  const props={profile:null,sessionId:session.id};
  const render=()=>h.render(h.exports.OnboardingForm,props);
  const change=(id,value)=>nodes(render()).find(n=>n.props?.id===id).props.onChange({target:{value}});
  const click=async(text)=>{nodes(render()).find(n=>n.type==='button'&&n.props.children===text).props.onClick();await tick();};
  const submit=async()=>{nodes(render()).find(n=>n.type==='form').props.onSubmit({preventDefault(){}});await tick();};
  change('education_level','Undergraduate'); change('institution','My College');
  await submit(); assert.match(JSON.stringify(render()),/Could not reach the Trialshopy server/);
  assert.equal(nodes(render()).find(n=>n.props?.id==='institution').props.value,'My College');
  fail=false; await submit(); change('experience_level','Beginner');
  await click('Back'); assert.equal(nodes(render()).find(n=>n.props?.id==='institution').props.value,'My College');
  await submit(); assert.equal(nodes(render()).find(n=>n.props?.id==='experience_level').props.value,'Beginner');
  await submit(); change('target_role','Engineer'); change('learning_goal','Learn to build'); await submit();
  await submit(); assert.deepEqual(h.redirects,['/dashboard']);
  assert.equal(JSON.parse(calls.at(-2).body).weekly_learning_hours,null);
  assert.equal(JSON.parse(calls.at(-2).body).institution,'My College'); assert.match(calls.at(-1).url,/profile\/complete$/);
});

test('page-level dashboard wrapper defers content mounting until access is granted', async () => {
  auth.saveSession(credentials());
  global.fetch=async()=>response({onboarding_status:'completed'});
  const h=harness('src/components/student/access.tsx');
  let mounts=0;
  const Content=()=>{mounts++;return 'PRIVATE';};
  const Page=h.exports.withStudentAccess(Content);
  const page=h.render(Page);
  assert.equal(page.type,h.exports.StudentGate);
  assert.equal(page.props.destination,'/dashboard');
  const before=h.render(page.type,page.props);
  assert.notEqual(before.type,Content);assert.equal(mounts,0);
  const stop=h.effects[0]();await tick();
  const admitted=h.render(page.type,page.props);
  assert.equal(admitted.type,Content);
  assert.equal(admitted.type(),'PRIVATE');
  auth.clearSession();await tick();
  const after=h.render(page.type,page.props);
  assert.notEqual(after.type,Content);
  assert.deepEqual(h.redirects,['/login']);stop();
});
