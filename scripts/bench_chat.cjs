// Local production build only. API fixtures isolate browser/network time from GPU time.
const { chromium } = require('../services/frontend/node_modules/playwright-core');
const assert = require('node:assert/strict');
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const url = 'http://127.0.0.1:' + Number(process.env.PORT || 3711);
const token = 'mock.' + Buffer.from(JSON.stringify({name:'Mira',exp:Date.now()/1000+600})).toString('base64url') + '.mock';
async function mobile(browser, width=360, latency=220) {
  const page = await browser.newPage({ viewport:{width,height:640}, isMobile:true, hasTouch:true,
    timezoneId:'Asia/Kolkata',locale:'en-IN' });
  const session = await page.context().newCDPSession(page);
  await session.send('Network.enable');
  await session.send('Network.emulateNetworkConditions',{offline:false,latency,downloadThroughput:latency ? 200000 : -1,uploadThroughput:latency ? 250000 : -1});
  await session.send('Emulation.setCPUThrottlingRate',{ rate:latency ? 3 : 1 });
  const errors=[], posts=[];
  page.on('pageerror',err=>errors.push(err.message));
  await page.route('**/api/**',async route=>{
    const req=route.request(), path=new URL(req.url()).pathname;
    await delay(latency);
    if(path.startsWith('/api/auth/')) return route.fulfill({json:{access_token:token}});
    if(req.method()==='GET') return route.fulfill({json:{items:[]}});
    posts.push([path,req.postDataJSON()]);
    if(path==='/api/conversations') return route.fulfill({json:{id:'local'}});
    return route.fulfill({contentType:'text/event-stream',body:'data: {"token":"Ready from the fixture."}\n\ndata: {"done":true}\n\n'});
  });
  return {page,errors,posts};
}
async function measure(browser,port){
  const {page,errors,posts}=await mobile(browser);
  await page.addInitScript(() => {
    document.addEventListener('keydown',event=>{
      if(event.key==='Enter') window.sentAt=performance.now();
    },true);
    const observer = new MutationObserver(()=>{
      if(!window.inputAt && document.querySelector('textarea')) window.inputAt=performance.now();
      if(window.sentAt && document.querySelector('article .markdown-body')?.innerText.includes('Ready')){
        window.answerAt=performance.now();
        observer.disconnect();
      }
    });
    observer.observe(document,{childList:true,characterData:true,subtree:true});
  });
  await page.goto('http://127.0.0.1:'+port+'/chat',{waitUntil:'commit'});
  const input=page.locator('textarea');
  await input.waitFor({timeout:20000});
  const ready=await page.evaluate(()=>Math.round(window.inputAt));
  const js=await page.evaluate(()=>performance.getEntriesByType('resource').filter(x=>x.name.includes('.js')).reduce((s,x)=>s+x.encodedBodySize,0));
  await input.fill('Hello');
  await input.press('Enter');
  await page.waitForFunction(()=>document.querySelector('article .markdown-body')?.innerText.includes('Ready'));
  const reply=await page.evaluate(()=>Math.round(window.answerAt-window.sentAt));
  console.log(JSON.stringify({port,ready,js,reply,posts:posts.length,errors}));
  assert.deepEqual(errors,[]);
  await page.context().close();
}
if(require.main===module) (async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH});
  const ports=(process.env.PORTS || process.env.PORT || '3711').split(',').map(Number);
  try {
    for(let i=0;i<Number(process.env.REPEATS || 3);i++){
      for(const port of ports) await measure(browser,port);
      ports.reverse();
    }
  } finally {await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1});
module.exports={mobile,url};
