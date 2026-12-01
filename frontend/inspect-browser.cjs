const { chromium } = require('@playwright/test');
(async () => {
 const b = await chromium.launch({channel:'msedge'}); const p=await b.newPage();
 await p.goto('http://localhost:3100/login'); await p.getByLabel('Email',{exact:true}).fill('student@browser.example.com'); await p.getByLabel('Password',{exact:true}).fill('Browser-Test-482!'); await p.getByRole('button',{name:'Login',exact:true}).click(); await p.getByRole('heading',{name:/Welcome back/}).waitFor();
 await p.getByRole('button',{name:'Open issues overlay'}).click();
 console.log(await p.locator('nextjs-portal').evaluateAll(els=>els.map(e=>e.shadowRoot?.textContent).join('\n')));
 await b.close();
})();
