// Against a local production build. No account, external endpoints or GPU required.
const assert = require('node:assert/strict');
const { chromium } = require('../services/frontend/node_modules/playwright-core');
const { mobile, url } = require('./bench_chat.cjs');

async function check(browser) {
  const {page, errors, posts} = await mobile(browser, 320, 0);
  const capture = async name => {
    if (!process.env.CAPTURE) return;
    await page.evaluate(()=>document.fonts.ready);
    await page.waitForFunction(()=>Array.from(document.querySelectorAll('.stage img,dialog[open] img'))
      .filter(el=>el.getBoundingClientRect().top<innerHeight && el.getBoundingClientRect().width>0)
      .every(el=>el.complete && el.naturalWidth>0));
    await page.waitForTimeout(300);
    await page.screenshot({path:process.env.CAPTURE + '/' + name + '.png'});
  };
  page.on('console', msg => { if (msg.type()==='error' && msg.text().includes('[look]')) errors.push(msg.text()); });
  const click = async selector => page.locator(selector).click();
  const fits = async selector => {
    const box = await page.locator(selector).first().boundingBox();
    assert(box && box.width > 0 && box.x >= -1 && box.x + box.width <= page.viewportSize().width+1
        && box.y >= -1 && box.y+box.height <= page.viewportSize().height+1, selector+' '+JSON.stringify(box));
  };
  const openPicker = async () => {
    await click('header button[aria-label="Open sidebar"]');
    await click('button[aria-haspopup=menu]');
    await page.getByText('Themes and festivals').click();
    await page.locator('dialog[open] input').waitFor();
  };
  const closePicker = async () => {
    await click('dialog[open] [aria-label=Close]');
    await click('aside [aria-label="Close sidebar"]');
  };
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.goto(url + '/chat?festival=gangaur');
  await page.locator('[data-dir=thar] .stage canvas').first().waitFor();
  await fits('textarea');
  await fits('.season-open');
  await capture('thar-home');
  await click('.season-open');
  await fits('.season-card');
  assert.equal(await page.locator('.season-card h2').innerText(), 'Gangaur');
  assert.ok(await page.locator('.season-card a[href^="https://"]').count()>=2);
  await capture('thar-festival');
  await click('.season-ask');
  await page.getByText('Regenerate').waitFor();
  assert.equal(posts.length,1);
  assert.match(posts[0][0], /\/messages$/);
  const body=posts[0][1];
  assert.equal(body.content,'What is Gangaur?');
  assert.match(body.time_zone,/^Asia\/(Calcutta|Kolkata)$/);
  assert.equal(body.locale,'en-IN');
  assert.equal(body.create_if_missing,true);
  assert.ok(body.message_id);
  await fits('.dock .composer');
  assert.equal(await page.locator('time').count(),2);
  await capture('thar-reply');
  await openPicker();
  await fits('dialog[open] label');
  await capture('thar-picker');
  for (const [name,slug] of Object.entries({Kanchi:'kanchi',Bengal:'bengal',Kashmir:'kashmir',Kutch:'kutch',
    Dhaar:'dhaar',Safar:'safar',Thar:'thar',Plain:'plain'})) {
    const item = page.getByRole('button',{name,exact:true});
    await item.click();
    await page.waitForFunction(slug => document.documentElement.dataset.dir===slug &&
      document.documentElement.dataset.view==='chat' && !!document.querySelector('.stage').childElementCount===(slug!=='plain'),slug);
    assert.equal(await item.getAttribute('aria-pressed'),'true');
    assert.equal(await page.evaluate(()=>localStorage.look),slug);
    await fits('.dock .composer');
    assert.equal(await page.locator('.reply').evaluate(node=>getComputedStyle(node).opacity),'1');
    console.log('Switched in conversation:', name);
  }
  await page.locator('dialog[open] input').uncheck();
  await closePicker();
  await click('[aria-label="Switch to day"]');
  const packs=[];
  page.on('request',r=>{if (r.url().includes('/themes/')) packs.push(r.url());});
  await page.reload();
  await page.locator('[data-dir=plain][data-mode=day] textarea').waitFor();
  assert.equal(await page.locator('.season-open').count(),0);
  assert.deepEqual(packs,[]);
  await openPicker();
  await page.getByRole('button',{name:'Thar',exact:true}).click();
  await page.locator('dialog[open] input').check();
  await closePicker();
  await page.locator('[data-dir=thar] .stage canvas').first().waitFor();
  await page.setViewportSize({width:375,height:720});
  await capture('thar-day');
  await page.setViewportSize({width:320,height:430});
  const input=page.locator('textarea');
  await input.fill('a\nb\nc\nd\ne\nf\ng\nh');
  await input.scrollIntoViewIfNeeded();
  await fits('textarea');
  await input.press('Shift+Enter');
  assert.equal(posts.length,1);
  let tries=0;
  await page.route('**/api/conversations/*/messages', async route => {
    posts.push([route.request().url(),route.request().postDataJSON()]);
    const lines = ++tries===1 ? [{token:'partial'}] : [
      {token:'<think>check</think>\n\n**Ready**\n\n'+('Long text '.repeat(300))+'\n\n```js\nconst a = 1;\n```'},
      {done:true}];
    await route.fulfill({contentType:'text/event-stream',body:lines.map(x=>'data: '+JSON.stringify(x)+'\n\n').join('')});
  });
  await input.press('Enter');
  await page.getByText('Try again').click();
  await page.locator('article strong').waitFor();
  assert.equal(posts[1][1].message_id,posts[2][1].message_id);
  assert.equal(await page.locator('.user').count(),1);
  await page.locator('article pre').waitFor();
  const scroller = page.locator('.scroll-y');
  await scroller.evaluate(el=>{el.scrollTop=0;});
  await click('[aria-label="Jump to the latest message"]');
  assert.ok(await scroller.evaluate(el=>el.scrollHeight-el.clientHeight-el.scrollTop<2));
  await fits('.dock .composer');
  await page.setViewportSize({width:1280,height:800});
  await page.goto(url+'/chat?day=2027-04-10');
  await page.locator('textarea').waitFor();
  await fits('.composer');
  await capture('thar-desktop');
  assert.deepEqual(errors,[]);
  console.log('Calendar, saved choice, modes, first send, retry, markdown, scrolling and resize passed.');
  await page.context().close();
}

(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH});
  try {await check(browser);} finally {await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1});
