// Production Next proxy against a local, deliberately slow SSE server.
// Usage after a frontend build: CHROME_PATH=... node scripts/test_chat_proxy.cjs
const { chromium } = require('../services/frontend/node_modules/playwright-core');
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const http = require('node:http');
const path = require('node:path');
const root = path.join(__dirname,'../services/frontend');
const sleep = ms => new Promise(resolve=>setTimeout(resolve,ms));

async function test(){
  let finish;
  const gate = new Promise(resolve=>{finish=resolve;});
  const requests=[];
  const api=http.createServer(async (req,res)=>{
    const parts=[];
    for await (const part of req) parts.push(part);
    if(req.method==='GET'){
      res.writeHead(200,{'Content-Type':'application/json'});
      res.end('{"items":[]}');
      return;
    }
    requests.push({path:req.url,auth:req.headers.authorization,body:JSON.parse(Buffer.concat(parts))});
    res.writeHead(200,{'Content-Type':'text/event-stream'});
    const chunk=Buffer.from('data: {"token":"First ☕"}\r\n\r\n');
    const split=chunk.indexOf('☕')+1;
    res.write(chunk.subarray(0,split));
    await sleep(40);
    res.write(chunk.subarray(split));
    await gate;
    res.end('data: {"token":" and last."}\n\ndata: {"done":true}\n\n');
  });
  await new Promise(resolve=>api.listen(0,'127.0.0.1',resolve));
  const port=Number(process.env.PROXY_PORT || 3721);
  const proxy=spawn(process.execPath,[require.resolve('../services/frontend/node_modules/next/dist/bin/next'),'start','-H','127.0.0.1','-p',String(port)],{
    cwd:root,env:{...process.env,CHAT_API_URL:'http://127.0.0.1:'+api.address().port},stdio:'inherit'
  });
  let browser;
  try{
    const origin='http://127.0.0.1:'+port;
    for(let i=0;i<100;i++){
      if(proxy.exitCode!==null) throw Error('Proxy failed to start');
      try { if((await fetch(origin+'/chat')).ok) break; } catch {}
      await sleep(150);
    }
    browser=await chromium.launch({executablePath:process.env.CHROME_PATH});
    const page=await browser.newPage({viewport:{width:360,height:670},isMobile:true,hasTouch:true,
      timezoneId:'America/Los_Angeles',locale:'en-US'});
    let refresh=0;
    await page.route('**/api/auth/refresh',route=>{
      if(++refresh===1)return route.fulfill({status:503,json:{}});
      return route.fulfill({json:{access_token:'test-only'}});
    });
    await page.goto(origin+'/chat');
    await page.getByRole('button',{name:'Try again'}).click();
    await page.locator('textarea').fill('How is the tea?');
    const response=page.waitForResponse(r=>r.url().endsWith('/messages'));
    await page.locator('[aria-label="Send message"]').click();
    await page.locator('.markdown-body').filter({hasText:'First ☕'}).waitFor({timeout:12000});
    assert.equal((await response).headers()['x-accel-buffering'],'no');
    assert.equal(requests.length,1);
    assert.equal(requests[0].body.time_zone,'America/Los_Angeles');
    assert.equal(requests[0].body.locale,'en-US');
    assert.equal(requests[0].auth,'Bearer test-only');
    assert.equal(requests[0].body.create_if_missing,true);
    finish();
    await page.locator('.markdown-body').filter({hasText:'First ☕ and last.'}).waitFor();
    await page.getByText('Regenerate').waitFor();
    console.log('Session retry and one authenticated POST passed. Split UTF-8 token was visible before the server sent done.');
  } finally {
    finish();
    await browser?.close();
    proxy.kill('SIGTERM');
    api.closeAllConnections();
    api.close();
  }
}
test().catch(e=>{console.error(e);process.exitCode=1});
