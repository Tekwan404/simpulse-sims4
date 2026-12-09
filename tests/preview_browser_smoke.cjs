'use strict';
// Optional real-browser smoke: install playwright + a compatible Chromium separately.
// SIMPULSE_CHROMIUM_MODULE can point to an existing @sparticuz/chromium installation;
// alternatively use Playwright's own browser or set SIMPULSE_CHROMIUM_EXECUTABLE.
const assert=require('node:assert/strict'), {spawn}=require('node:child_process'),path=require('node:path');
const root=path.join(__dirname,'..');
(async()=>{
  const playwright=require('playwright');
  const packaged=process.env.SIMPULSE_CHROMIUM_MODULE && require(process.env.SIMPULSE_CHROMIUM_MODULE);
  const srv=spawn(process.execPath,['tools/preview_server.js'],{cwd:root,env:{...process.env,SIMPULSE_PREVIEW_PORT:'0'},stdio:['ignore','pipe','inherit']});
  let browser;
  try {
    const origin=await new Promise((ok,fail)=>{
      const timer=setTimeout(()=>fail(Error('Preview did not start')),10000);let log='';
      srv.on('error',fail);srv.stdout.on('data',s=>{log+=s;const found=log.match(/http:\/\/127\.0\.0\.1:\d+/);
        if(found){clearTimeout(timer);ok(found[0]);}});
    });
    browser=await playwright.chromium.launch({headless:true,
      executablePath:packaged ? await packaged.executablePath() : process.env.SIMPULSE_CHROMIUM_EXECUTABLE,
      args:packaged ? packaged.args : []});
    const page=await browser.newPage({viewport:{width:1366,height:768}});
    page.setDefaultTimeout(5000);
    const errors=[], captured=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.route('**/*',route=>{
      const u=new URL(route.request().url());if (u.origin!==origin) return route.abort();
      if(u.pathname==='/api/photos/capture') captured.push(1);
      return route.continue();
    });
    await page.goto(origin+'/qa');
    await page.waitForFunction(()=>window.__SimPulseApp?.ui.bridgeMode==='preview');
    await page.click('#qa-open-slow-dm');
    const chat=page.locator('#chat-input');await chat.waitFor();
    assert.ok(await page.locator('[data-sheet=attach] svg').isVisible());
    assert.equal(await page.locator('.chat-quick-bar').evaluate(e=>getComputedStyle(e).flexWrap),'wrap');
    await chat.fill('Черновик для Елены');await page.click('#phone-home-bar');
    assert.deepEqual(await page.locator('.phone-launcher button').evaluateAll(nodes=>nodes.map(b=>b.dataset.app)),['messages','contacts','feed','camera','settings']);
    assert.ok(await page.locator('.phone-launcher .app-label').evaluateAll(nodes=>nodes.every(el=>el.clientWidth>=el.scrollWidth)), 'app labels must fit without ellipsis');
    if(process.env.SIMPULSE_PREVIEW_PNG) await page.locator('#phone-shell').screenshot({path:process.env.SIMPULSE_PREVIEW_PNG,animations:'disabled'});
    await page.click('.phone-launcher [data-app=messages]');
    await page.locator('.inbox-row').filter({hasText:'Черновик'}).first().click();assert.equal(await chat.inputValue(),'Черновик для Елены');
    await page.click('#phone-home-bar');
    await page.click('.phone-launcher [data-app=settings]');
    await page.click('[data-act=stream-toggle]');assert.equal(await page.locator('[data-act=stream-toggle]').getAttribute('aria-pressed'),'true');
    await page.click('#phone-home-bar');
    await page.click('.phone-launcher [data-app=camera]');
    await page.click('[data-act=cam-shutter]');await page.waitForFunction(()=>!window.__SimPulseApp.ui.cameraCapturing);
    assert.deepEqual(captured,[]);assert.ok((await page.locator('#top-toast-layer').innerText()).includes('не сохранено'));
    assert.deepEqual(errors,[]);
    console.log('Chromium '+browser.version()+': QA toolbar, five home apps, DM draft, real SVG control, wrapping quick phrases, opt-in and rejected camera capture OK; zero uncaught page errors.');
  }finally{if(browser) await browser.close();srv.kill();}
})().catch(e=>{console.error(e);process.exitCode=1;});
