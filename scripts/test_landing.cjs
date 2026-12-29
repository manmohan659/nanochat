// Run with Playwright against a local production build: PORT=3000 node scripts/test_landing.cjs
const { chromium } = require('../services/frontend/node_modules/playwright-core');
const assert = require('node:assert/strict');

async function check(browser, width, javascript, signedIn) {
  const page = await browser.newPage({
    viewport: { width, height: 844 },
    isMobile: width < 768,
    hasTouch: width < 768,
    reducedMotion: 'reduce',
    javaScriptEnabled: javascript,
  });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  const payload = Buffer.from(JSON.stringify({ name: 'Test', exp: Date.now() / 1000 + 600 })).toString('base64url');
  await page.route('**/api/auth/**', route => route.fulfill(signedIn
    ? { json: { access_token: `fixture.${payload}.test` } }
    : { status: 401, json: {} }));
  await page.goto('http://127.0.0.1:' + Number(process.env.PORT || 3000));
  const href = signedIn ? '/chat' : '/login';
  await page.locator(`nav a[href="${href}"]`).waitFor();
  await page.locator(`section a[href="${href}"]`).waitFor();
  await page.evaluate(() => document.fonts.ready);
  const issues = await page.evaluate(() => {
    const problems = [];
    // Playwright's visibility check alone accepts fully transparent elements.
    for (const el of document.querySelectorAll('h1, article, nav a, section a')) {
      if (!el.getClientRects().length && el.matches('nav a')) continue;
      const box = el.getBoundingClientRect();
      if (!box.width || box.left < 0 || box.right > innerWidth) problems.push('clipped: ' + el.tagName);
      for (let node = el; node; node = node.parentElement) {
        if (Number(getComputedStyle(node).opacity) === 0) problems.push('transparent: ' + el.tagName);
      }
      if (el.hash && !document.getElementById(el.hash.slice(1))) problems.push('missing: ' + el.hash);
    }
    return problems;
  });
  assert.deepEqual({ width, issues, errors }, { width, issues: [], errors: [] });
  await page.close();
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
  try {
    for (const width of [320, 375, 768, 1366]) await check(browser, width, false, false);
    for (const signedIn of [false, true]) await check(browser, 360, true, signedIn);
    console.log('Landing layout and chat links passed with and without JavaScript.');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
