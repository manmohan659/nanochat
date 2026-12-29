// Checks every theme and every festival drawing, and the rules that pick today's festival.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const app = path.join(__dirname, '../services/frontend');
const read = (file) => fs.readFileSync(path.join(app, file), 'utf8');
const { currentMoment, indiaDate, isOn, momentOn } = require(path.join(process.argv[2], 'season.js'));
const { replyPhase } = require(path.join(process.argv[2], 'reply.js'));
const { moments } = JSON.parse(read('seasons/calendar.json'));

const slugs = [...read('themes/index.ts').matchAll(/slug: '([a-z]+)'/g)].map((m) => m[1]);
const drawn = slugs.filter((s) => s !== 'plain');

/* ---- which festival is today ---- */

const on = (day) => momentOn(moments, day)?.id;

test('the day changes at midnight in India, wherever the server or reader is', () => {
  assert.equal(indiaDate(new Date('2027-04-08T18:29:59Z')), '2027-04-08');
  assert.equal(indiaDate(new Date('2027-04-08T18:30:00Z')), '2027-04-09');
  assert.equal(currentMoment(moments, new Date('2027-04-08T18:30:00Z')).id, 'gangaur');
});

test('a festival is on from its first day to its last', () => {
  assert.deepEqual(['2027-04-08', '2027-04-09', '2027-04-11', '2027-04-12'].map(on), ['muga-silk', 'gangaur', 'gangaur', 'muga-silk']);
  assert.deepEqual(['2026-12-10', '2026-12-11', '2026-12-25', '2026-12-29'].map(on), ['hornbill', 'naga-shawl', 'christmas', 'naga-shawl']);
});

test('every day of three years has something, and every festival gets its turn', () => {
  const seen = new Set();
  for (let t = Date.UTC(2026, 0, 1); t < Date.UTC(2029, 0, 1); t += 86400000) {
    const id = on(new Date(t).toISOString().slice(0, 10));
    assert.ok(id, new Date(t).toISOString());
    seen.add(id);
  }
  assert.deepEqual(moments.filter((m) => !seen.has(m.id)).map((m) => m.id), []);
  assert.equal(on('2027-02-28'), 'kutch-embroidery');
  assert.equal(on('2028-02-29'), 'kutch-embroidery');
});

test('festivals that share days take turns, and do not change within a day', () => {
  assert.deepEqual(new Set(['2027-01-15', '2027-01-16'].map(on)), new Set(['pongal', 'magh-bihu']));
  assert.equal(currentMoment(moments, new Date('2027-01-15T00:00:00Z')).id, currentMoment(moments, new Date('2027-01-15T18:00:00Z')).id);
});

test('a year with no date yet leaves the festival out, and nothing breaks', () => {
  const gangaur = moments.find((m) => m.id === 'gangaur');
  assert.equal(isOn(gangaur, '2031-04-10'), false);
  assert.equal(momentOn([], '2027-01-01'), null);
  assert.equal(isOn({ yearly: { start: '12-30', end: '01-02' } }, '2027-01-01'), true);
});

test('the address can preview a festival or a day, and ignores nonsense', () => {
  const now = new Date('2026-12-29T06:00:00Z');
  assert.equal(currentMoment(moments, now, '?festival=onam').id, 'onam');
  assert.equal(currentMoment(moments, now, '?day=2027-10-29').id, 'diwali');
  assert.equal(currentMoment(moments, now, '?festival=nothing&day=tomorrow').id, 'naga-shawl');
});

test('the art knows if the model is thinking, using a tool or writing', () => {
  const call = '<|python_start|>{}<|python_end|>', result = '<|output_start|>{}<|output_end|>';
  assert.deepEqual(['', '<think>a', '<think>a</think>', '<think>a</think>b', call, call + result, `${call}${result}c`, `${call}${result}${call}`].map(replyPhase),
    ['think', 'think', 'write', 'write', 'tool', 'write', 'write', 'tool']);
});

/* ---- colours ---- */

const triple = (v) => (v.startsWith('#') ? v.slice(1).match(/../g).map((h) => parseInt(h, 16)) : v.trim().split(/\s+/).map(Number));
const linear = (c) => ((c /= 255) <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const light = (v) => { const [r, g, b] = triple(v).map(linear); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
const contrast = (a, b) => { const [hi, lo] = [light(a), light(b)].sort((x, y) => y - x); return (hi + 0.05) / (lo + 0.05); };
const lab = (v) => {
  const [r, g, b] = triple(v).map(linear);
  const [l, m, s] = [0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b, 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b, 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b].map(Math.cbrt);
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s];
};
const apart = (a, b) => 100 * Math.hypot(...lab(a).map((x, i) => x - lab(b)[i]));

const variables = (css, selector) => {
  const at = css.indexOf(`${selector}{`) >= 0 ? css.indexOf(`${selector}{`) + selector.length : css.indexOf(`${selector} {`) + selector.length + 1;
  assert.ok(at > selector.length, `${selector} is missing`);
  return Object.fromEntries([...css.slice(at, css.indexOf('}', at)).matchAll(/--([a-z0-9-]+):\s*([^;}]+)/g)].map((m) => [m[1], m[2].trim()]));
};
const tokens = read('themes/tokens.css').replaceAll('"', '');
const globals = read('app/globals.css');
const looks = slugs.flatMap((slug) => ['day', 'night'].map((mode) => {
  const base = { ...variables(globals, ':root'), ...variables(tokens, '[data-dir]') };
  const night = mode === 'night' ? { ...variables(globals, '.dark'), ...variables(tokens, '[data-dir][data-mode=night]') } : {};
  const own = slug === 'plain' ? {} : { ...variables(tokens, `[data-dir=${slug}]`), ...(mode === 'night' ? variables(tokens, `[data-dir=${slug}][data-mode=night]`) : {}) };
  return { at: `${slug} ${mode}`, mode, c: { ...base, ...night, ...own } };
}));

test('words can be read in every theme, by day and by night', () => {
  for (const { at, c } of looks) {
    for (const ground of ['page', 'panel', 'raised']) assert.ok(contrast(c.fg, c[ground]) >= 7, `${at}: text on ${ground}`);
    for (const ground of ['page', 'panel']) assert.ok(contrast(c.muted, c[ground]) >= 4.5, `${at}: quiet text on ${ground}`);
    assert.ok(contrast(c['on-accent'], c.accent) >= 4.5, `${at}: text on the accent`);
    assert.ok(contrast(c.accent, c.page) >= 3, `${at}: accent on the page`);
  }
});

test('neighbouring chart colours can be told apart and seen in every theme', () => {
  for (const { at, c } of looks) {
    for (let i = 1; i <= 6; i++) {
      assert.ok(contrast(c[`series-${i}`], c.page) >= 1.9, `${at}: series ${i} on the page`);
      if (i > 1) assert.ok(apart(c[`series-${i}`], c[`series-${i - 1}`]) >= 15, `${at}: series ${i - 1} and ${i}`);
    }
  }
});

/* ---- art ---- */

const isDrawing = (svg, at) => {
  assert.match(svg.trim(), /^<svg[\s\S]*<\/svg>$/, at);
  assert.doesNotMatch(svg, /<script|\son[a-z]+=|https?:\/\/(?!www\.w3\.org)/, at);
};

for (const slug of drawn) {
  test(`theme ${slug} is complete, stays inside its own scope and is light enough for a phone`, async () => {
    const { default: art } = await import(path.join(app, `themes/${slug}/art.js`));
    for (const svg of [art.mark(), art.think(), art.tool('web_search'), art.tool('calculator'), ...art.icons]) isDrawing(svg, slug);
    assert.equal(art.icons.length, 3);
    assert.equal(typeof art.stage, 'function');

    const css = read(`themes/${slug}/art.css`), js = read(`themes/${slug}/art.js`);
    assert.doesNotMatch(css + js, /https?:\/\/(?!www\.w3\.org)/, 'nothing comes from another site');
    for (const [, file] of (css + js).matchAll(/["'(](\/themes\/[^"')`$]+\.(?:webp|png|svg))/g)) assert.ok(fs.existsSync(path.join(app, 'public', file)), file);

    const rules = css.replace(/\/\*[\s\S]*?\*\//g, '').replace(/@keyframes [\w-]+\s*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}/g, '').replace(/@(?:media|container|supports|starting-style)[^{]*\{/g, '');
    for (const [, selector] of rules.matchAll(/([^{}]+)\{/g)) {
      assert.match(selector.replaceAll('"', ''), new RegExp(`\\[data-dir=${slug}\\]`), `"${selector.trim().slice(0, 80)}" would change other themes`);
    }

    assert.doesNotMatch(css, /\.(?:bg|text|border|flex|grid|rounded|shadow)-/, 'a class name that Tailwind also uses');

    const folder = path.join(app, 'public/themes', slug);
    const size = fs.readdirSync(folder).reduce((sum, f) => sum + fs.statSync(path.join(folder, f)).size, 0);
    assert.ok(size < 950_000, `${Math.round(size / 1000)} KB of pictures`);
    assert.ok(fs.statSync(path.join(folder, 'picture.webp')).size < 40_000, 'picture for the theme list');
  });
}

test('no two themes share the name of an animation', () => {
  const names = drawn.flatMap((s) => [...new Set([...read(`themes/${s}/art.css`).matchAll(/@keyframes ([\w-]+)/g)].map((m) => m[1]))]);
  assert.deepEqual(names.filter((n, i) => names.indexOf(n) !== i), []);
});

test('every festival and month has its drawing, small and with names of its own', async () => {
  const listed = [...read('seasons/index.ts').matchAll(/import\('\.\/art\/([a-z-]+)'\)/g)].map((m) => m[1]);
  assert.deepEqual([...listed].sort(), moments.map((m) => m.id).sort());
  for (const id of listed) {
    const { default: art } = await import(path.join(app, `seasons/art/${id}.js`));
    isDrawing(art.guest, id);
    assert.match(art.guest, /viewBox="0 0 72 72"/, id);
    assert.ok(art.guest.length < 8000, `${id} is ${art.guest.length} bytes`);
    assert.doesNotMatch(art.guest, /\sid=|<text/, id);
    for (const [, name] of art.guest.matchAll(/(?:class="|@keyframes )([^"{]+)/g)) for (const n of name.trim().split(/\s+/)) assert.ok(n.startsWith(`g-${id}`), `${id}: "${n}"`);
    for (const { at, mode, c } of looks) {
      const own = art.colours?.[mode];
      if (own) assert.ok(contrast(own.accent, c.page) >= 3 && contrast(own.onAccent, own.accent) >= 4.5, `${id} accent on ${at}`);
    }
  }
});
