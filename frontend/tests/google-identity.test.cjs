/* eslint-disable @typescript-eslint/no-require-imports */
const {test,beforeEach}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const ts=require('typescript');
require.extensions['.ts']=(module,filename)=>module._compile(ts.transpileModule(fs.readFileSync(filename,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText,filename);
const {subscribeGoogleIdentity}=require('../src/lib/google-identity.ts');
beforeEach(()=>{global.window={};});
test('GIS initializes once across Strict Mode replay and login/register remounts; only active callbacks receive credentials',()=>{
 let initialized=0,callback;const calls=[];
 const sdk={initialize(config){initialized++;callback=config.callback;}};
 const stop=subscribeGoogleIdentity(sdk,'client',r=>calls.push(['login',r.credential]));
 stop(); const replay=subscribeGoogleIdentity(sdk,'client',r=>calls.push(['replay',r.credential]));
 callback({credential:'one'}); replay();
 callback({credential:'unmounted'});
 const register=subscribeGoogleIdentity(sdk,'client',r=>calls.push(['register',r.credential]));
 callback({credential:'two'});register();
 assert.equal(initialized,1);assert.deepEqual(calls,[['replay','one'],['register','two']]);
});
test('GIS retries failed initialization and refuses missing or changed client IDs',()=>{
 let attempts=0;const sdk={initialize(){if(++attempts===1)throw Error('not ready');}};
 assert.throws(()=>subscribeGoogleIdentity(sdk,'',()=>{}),/not configured/);
 assert.throws(()=>subscribeGoogleIdentity(sdk,'client',()=>{}),/not ready/);
 subscribeGoogleIdentity(sdk,'client',()=>{})();
 assert.throws(()=>subscribeGoogleIdentity(sdk,'other',()=>{}),/Reload/);
 assert.equal(attempts,2);
});
test('GIS state survives module reload and overlapping button cleanup',()=>{
 let count=0,callback;const sdk={initialize(c){count++;callback=c.callback;}};const calls=[];
 const stop=subscribeGoogleIdentity(sdk,'client',()=>calls.push('old'));
 delete require.cache[require.resolve('../src/lib/google-identity.ts')];
 const fresh=require('../src/lib/google-identity.ts');
 const stopNew=fresh.subscribeGoogleIdentity(sdk,'client',()=>calls.push('new'));
 stop();callback({credential:'token'});stopNew();callback({credential:'late'});
 assert.equal(count,1);assert.deepEqual(calls,['new']);
});
