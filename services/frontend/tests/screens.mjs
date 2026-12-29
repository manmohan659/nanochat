/* Opens the built chat in a real browser with a stand-in for the API, in every theme, by day and by night,
 * on phone, tablet and desktop sizes, and checks what a reader would trip over.
 *
 *   npm run build && npm run test:screens            every theme, every size
 *   npm run test:screens -- --only thar --shots /tmp/shots   one theme, keeping pictures
 */
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { availableParallelism } from 'node:os';
import { existsSync, mkdirSync, readFileSync } from 'node:fs';
import { chromium } from 'playwright-core';

const arg = (name) => { const i = process.argv.indexOf(`--${name}`); return i < 0 ? null : process.argv[i + 1]; };
const shots = arg('shots');
if (shots) mkdirSync(shots, { recursive: true });
const all = [...readFileSync('themes/index.ts', 'utf8').matchAll(/slug: '([a-z]+)'/g)].map((m) => m[1]);
const themes = arg('only') ? arg('only').split(',') : all; // "landing" is the front page
const SIZES = { phone: [390, 844], small: [360, 640], tablet: [820, 1180], desktop: [1440, 900], sideways: [844, 390] };
const API = 4611, WEB = 4612, ORIGIN = `http://localhost:${WEB}`;
const CHAT = '11111111-1111-4111-8111-111111111111';

const REPLY = [
  '<think>Six cups means about a litre. ', 'Crush the ginger first.</think>', 'Six cups needs **a litre** of liquid. ',
  '<|python_start|>{"tool":"calculator","arguments":{"expression":"6*160"}}<|python_end|>',
  '<|output_start|>{"tool":"calculator","success":true,"output":{"expression":"6*160","value":960},"error":null}<|output_end|>',
  '\n\n## What you need\n\n| Item | Amount |\n|---|---|\n| Water | 600 ml |\n| Milk | 360 ml |\n\n',
  '```chart\ntype: bar\ntitle: Litres\nItem | Litres\nWater | 0.6\nMilk | 0.36\n```\n\n',
  '1. Boil the ginger.\n2. Add the tea.\n', ...Array.from({ length: 14 }, (_, i) => `\nStep ${i + 3} keeps the pot moving so that nothing sticks to the bottom.\n`),
];

function api() {
  const json = (res, body) => { res.writeHead(200, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(body)); };
  return createServer(async (req, res) => {
    if (req.url.endsWith('/messages')) {
      res.writeHead(200, { 'Content-Type': 'text/event-stream' });
      const who = JSON.parse(Buffer.from(req.headers.authorization.split('.')[1], 'base64url')).sub;
      for (const [i, token] of REPLY.entries()) {
        res.write(`data: ${JSON.stringify({ token })}\n\n`);
        await new Promise((r) => setTimeout(r, 60));
        // A machine without a graphics card can draw late, so wait until this page has shown the phase.
        const phase = { 0: 'think', 2: 'write', 3: 'tool', 5: 'write' }[i];
        for (let n = 0; phase && now.get(who) !== phase && n < 200; n++) await new Promise((r) => setTimeout(r, 50));
      }
      return res.end('data: {"done":true}\n\n');
    }
    if (req.method === 'POST') return json(res, { id: CHAT, title: 'New chat' });
    json(res, { items: ['Monsoon in two cities', 'Count words in Python', 'A very long title about train journeys across the whole country'].map((title, i) => ({ id: CHAT.replace(/^1/, i + 2), title, updated_at: new Date().toISOString() })), messages: [] });
  }).listen(API);
}

const problems = [];
let eye; // a blank page that reads the pixels of screenshots
const now = new Map(); // which phase each open page shows
const jwt = (sub) => ['{}', JSON.stringify({ sub, name: 'Asha Rao', email: 'asha@example.com', exp: 4e9 }), 'x'].map((s) => Buffer.from(s).toString('base64url')).join('.');

async function check(browser, theme, mode, size) {
  const [width, height] = SIZES[size];
  const festival = arg('festival') ?? 'gangaur';
  const at = `${theme} ${mode} ${size}`;
  const fail = (what) => problems.push(`${at}: ${what}`);
  const context = await browser.newContext({ viewport: { width, height }, hasTouch: width < 900, isMobile: width < 900, reducedMotion: size === 'small' ? 'reduce' : 'no-preference' });
  const page = await context.newPage();
  page.on('console', (m) => m.type() === 'error' && fail(`console: ${m.text().slice(0, 200)}`));
  page.on('pageerror', (e) => fail(`error: ${e.message}`));
  page.on('response', (r) => r.status() >= 400 && fail(`${r.status()} ${r.url()}`));
  const outside = [], art = new Set();
  page.on('request', (r) => {
    if (r.url().startsWith('http') && !r.url().startsWith(ORIGIN)) outside.push(r.url());
    const from = r.url().match(/\/themes\/([a-z]+)\//); if (from) art.add(from[1]);
  });
  await page.route('**/api/auth/refresh', (r) => r.fulfill({ json: { access_token: jwt(at) } }));
  await page.exposeFunction('shown', (phase) => { now.set(at, phase); });
  await page.addInitScript(([look, light]) => { localStorage.setItem('look', look); localStorage.setItem('theme', light);
    window.phases = [];
    new MutationObserver(() => { const p = document.documentElement.dataset.phase; if (p && p !== window.phases.at(-1)) { window.phases.push(p); window.shown(p); if (p === 'think') window.askable = !document.querySelector('.season-ask')?.disabled; } }).observe(document, { attributes: true, subtree: true, attributeFilter: ['data-phase'] });
  }, [theme, mode === 'day' ? 'light' : 'dark']);

  const settle = () => page.waitForTimeout(size === 'small' ? 200 : 2300);
  const shoot = (name) => shots && page.screenshot({ path: `${shots}/${theme}-${mode}-${size}-${name}.png` });
  /** Things that must hold on every screen. */
  const sound = async (screen) => {
    const found = await page.evaluate(() => {
      const out = [], w = document.documentElement.clientWidth;
      if (document.documentElement.scrollWidth > w) out.push(`page scrolls sideways (${document.documentElement.scrollWidth} > ${w})`);
      const ids = [...document.querySelectorAll('[id]')].map((e) => e.id);
      const twice = ids.filter((id, i) => ids.indexOf(id) !== i);
      if (twice.length) out.push(`ids used twice: ${[...new Set(twice)]}`);
      for (const el of document.querySelectorAll('.main button, .main textarea')) {
        const r = el.getBoundingClientRect(), name = el.getAttribute('aria-label') || el.textContent.trim().slice(0, 30);
        if (!r.width || el.closest('.scroll-y') && !el.closest('.home')) continue;
        if (r.left < -1 || r.right > w + 1) out.push(`"${name}" leaves the screen`);
        if (matchMedia('(pointer: coarse)').matches && Math.min(r.width, r.height) < 40) out.push(`"${name}" is too small to tap (${Math.round(r.width)} by ${Math.round(r.height)})`);
      }
      return out;
    });
    found.forEach((f) => fail(`${screen}: ${f}`));
  };

  /** Hides the words and looks at what is left behind them: art that would swallow the text fails here. */
  const readable = async (screen, words, over) => {
    const r = await words.evaluate((el) => {
      const words = document.createRange();
      words.selectNodeContents(el);
      if (el.lastChild.nodeType === 3) words.selectNode(el.lastChild);
      const b = words.getBoundingClientRect();
      const top = document.querySelector('.top').getBoundingClientRect().bottom, dock = document.querySelector('.dock')?.getBoundingClientRect().top ?? innerHeight;
      return { x: b.x, y: Math.max(b.y, top + 8), right: b.right, bottom: Math.min(b.bottom, dock, innerHeight), colour: getComputedStyle(el).color.match(/[\d.]+/g).slice(0, 3).map(Number) };
    });
    if (r.bottom - r.y < 8) return;
    const hide = await page.addStyleTag({ content: over });
    const png = await page.screenshot({ clip: { x: r.x, y: r.y, width: r.right - r.x, height: r.bottom - r.y } });
    await hide.evaluate((e) => e.remove());
    const lost = await eye.evaluate(async ([data, colour]) => {
      const img = new Image(); img.src = `data:image/png;base64,${data}`; await img.decode();
      const c = new OffscreenCanvas(img.width, img.height).getContext('2d'); c.drawImage(img, 0, 0);
      const light = (r, g, b) => [r, g, b].map((v) => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4).reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0);
      const text = light(...colour), px = c.getImageData(0, 0, img.width, img.height).data;
      let low = 0;
      for (let i = 0; i < px.length; i += 4) { const l = light(px[i], px[i + 1], px[i + 2]); if ((Math.max(l, text) + 0.05) / (Math.min(l, text) + 0.05) < 4.5) low++; }
      return low / (px.length / 4);
    }, [png.toString('base64'), r.colour]);
    if (lost > 0.005) fail(`${screen}: ${(lost * 100).toFixed(1)}% of the art behind the words is too close to their colour`);
  };

  await page.goto(`${ORIGIN}/chat?festival=${festival}`);
  await page.waitForSelector('.composer');
  if (theme !== 'plain') await page.waitForSelector('.stage > *', { state: 'attached' });
  await settle();
  await sound('new chat');
  await shoot('1home');
  for (const s of await page.locator('.sug').all()) await readable('suggestions', s, '.sug{color:transparent!important}');
  const box = await page.locator('.composer').boundingBox();
  if (!box || box.y + box.height > height - 40) fail('the message box is not in view on a new chat');

  // The day is fixed to a festival, so there is always a guest and a card to look at.
  await page.waitForSelector('.season-guest svg');
  await page.locator('.season-open').click();
  await page.waitForTimeout(400);
  const card = await page.locator('.season-card').boundingBox();
  if (card.y < 0 || card.y + card.height > height || card.x < 0 || card.x + card.width > width) fail('the festival card does not fit');
  await shoot('1season');
  await page.keyboard.press('Escape');

  await page.locator('.sug').first().click();
  await page.waitForFunction(() => window.phases.includes('think'));
  if (await page.evaluate(() => window.askable)) fail('the festival question can be asked while a reply is being written');
  await shoot('2think');
  await page.waitForFunction(() => window.phases.at(-1) === 'idle' && window.phases.includes('write'));
  const phases = await page.evaluate(() => window.phases.join(' '));
  if (!phases.endsWith('think write tool write idle')) fail(`the art was told: ${phases}`);
  await page.waitForSelector('.reply table');
  await page.waitForSelector('.reply figure svg');
  await settle();
  await sound('chat');
  await shoot('3chat');
  await readable('reply', page.locator('.reply').last(), '.scroll-y *{visibility:hidden!important}');
  if ((await page.locator('.dock .composer').boundingBox()).y > height - 60) fail('the message box is cut off in a chat');

  if (width < 768) {
    await page.locator('.top').getByLabel('Open sidebar').click();
    await page.waitForTimeout(300);
    await sound('sidebar');
    await shoot('4side');
    await page.locator('.side').getByLabel('Close sidebar').click();
  }
  if (outside.length) fail(`asked another site for ${outside[0]}`);
  const others = [...art].filter((t) => t !== theme);
  if (others.length) fail(`downloaded art of ${others}`);
  await context.close();
}

/** The landing page: every place on the road at each size, then into sign-in and back again. */
async function landing(browser, size) {
  const [width, height] = SIZES[size], still = size === 'small' || size === 'sideways';
  const fail = (what) => problems.push(`landing ${size}: ${what}`);
  const context = await browser.newContext({ viewport: { width, height }, hasTouch: width < 900, isMobile: width < 900, reducedMotion: size === 'small' ? 'reduce' : 'no-preference' });
  const page = await context.newPage();
  page.on('console', (m) => m.type() === 'error' && !/401/.test(m.text()) && fail(`console: ${m.text().slice(0, 200)}`));
  page.on('pageerror', (e) => fail(`error: ${e.message}`));
  page.on('request', (r) => r.url().startsWith('http') && !r.url().startsWith(ORIGIN) && fail(`asked another site for ${r.url()}`));
  page.on('response', (r) => r.status() >= 400 && r.status() !== 401 && fail(`${r.status()} ${r.url()}`));
  await page.route('**/api/auth/refresh', (r) => r.fulfill({ status: 401, json: {} }));
  await page.goto(ORIGIN);
  const drawn = () => page.waitForFunction(() => { const c = document.querySelectorAll('.dawn canvas')[1]; return c.width && c.getContext('2d').getImageData(0, 0, c.width, c.height).data.some(Boolean); });
  const at = async (part) => { await page.evaluate((p) => scrollTo({ top: (document.documentElement.scrollHeight - innerHeight) * p, behavior: 'instant' }), part); await page.waitForTimeout(still ? 200 : 900); };
  await drawn();
  for (let i = 0; i <= 8; i++) {
    await at(i / 8);
    if (await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) fail('page scrolls sideways');
    if (shots) await page.screenshot({ path: `${shots}/landing-${size}-${i}.png` });
  }
  const seen = (text) => page.getByText(text).first().evaluate((el) => { for (let e = el; e; e = e.parentElement) if (+getComputedStyle(e).opacity < 0.99) return false; const r = el.getBoundingClientRect(); return r.width > 0 && r.left >= -1 && r.right <= innerWidth + 1; });
  if (still) for (const words of ['It shows its working', 'Round three', 'Not a public benchmark', 'There is only so much', 'Where to from here?']) { if (!await seen(words)) fail(`"${words}" cannot be read`); }
  if (await page.locator('.far').evaluate((e) => { const r = e.getBoundingClientRect(); return r.left > 0 || r.right < innerWidth; })) fail('the night ridge does not reach the edge');
  if (size === 'phone') {
    await page.setViewportSize({ width: height, height: width });
    await page.locator('.karavan:not(.move)').waitFor();
    if (!await seen('There is only so much')) fail('turning the phone hides the words');
    await page.setViewportSize({ width, height });
    await page.locator('.karavan.move').waitFor();
    await at(1);
  }
  if (still && !await page.evaluate(() => {
    const [talk, gate] = ['.talk', '.gate'].map((s) => document.querySelector(s).getBoundingClientRect());
    return talk.top > gate.top + gate.height * 0.15 && talk.bottom < gate.bottom && talk.left > gate.left && talk.right < gate.right;
  })) fail('the example does not fit in the gate');
  // The last button is a real one: it leads to sign-in, and the picture starts again on the way back.
  await page.locator('.bar').click();
  await page.waitForURL('**/login');
  await page.getByRole('heading', { name: 'Login to your account' }).waitFor();
  await page.getByRole('link', { name: 'samosaChaat' }).click();
  await page.waitForURL(`${ORIGIN}/`);
  await drawn();
  await at(0);
  await page.locator('.go').click();
  await page.waitForURL('**/login');
  await context.close();
}

if (!existsSync('.next/BUILD_ID')) throw new Error('Run "npm run build" first.');
const server = api();
const web = spawn('node_modules/.bin/next', ['start', '-p', String(WEB)], { env: { ...process.env, CHAT_API_URL: `http://localhost:${API}`, LOG_LEVEL: 'silent' }, stdio: ['ignore', 'ignore', 'inherit'] });
try {
  for (let i = 0; ; i++) {
    if (await fetch(ORIGIN).then((r) => r.ok, () => false)) break;
    if (i > 60) throw new Error('The app did not start.');
    await new Promise((r) => setTimeout(r, 250));
  }
  const local = '/opt/pw-browsers/chromium';
  const browser = await chromium.launch(existsSync(local) ? { executablePath: local } : { channel: 'chrome' });
  eye = await browser.newPage();
  const jobs = themes.filter((t) => t !== 'landing').flatMap((t) => ['night', 'day'].flatMap((m) => Object.keys(SIZES).map((s) => [t, m, s])));
  if (!arg('only') || themes.includes('landing')) jobs.unshift(...Object.keys(SIZES).map((s) => ['landing', s]));
  const count = jobs.length;
  await Promise.all(Array.from({ length: Math.min(8, availableParallelism()) }, async () => {
    for (let job; (job = jobs.shift());) await (job[0] === 'landing' ? landing(browser, job[1]) : check(browser, ...job)).catch((e) => problems.push(`${job.join(' ')}: ${e.message.split('\n')[0]}`));
  }));
  await browser.close();
  console.log(problems.length ? problems.join('\n') : `${count} screens checked, nothing wrong.`);
} finally {
  web.kill();
  server.close();
  server.closeAllConnections();
}
process.exit(problems.length ? 1 : 0);
