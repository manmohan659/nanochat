// Checks services/frontend/seasons/calendar.json, which the frontend and chat-api both read.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const file = path.join(__dirname, '../services/frontend/seasons/calendar.json');
const { version, moments } = JSON.parse(fs.readFileSync(file, 'utf8'));
const DAY = 24 * 60 * 60 * 1000;

const realDate = (text) => {
  const time = Date.parse(`${text}T00:00:00Z`);
  return !Number.isNaN(time) && new Date(time).toISOString().slice(0, 10) === text;
};
const https = (url) => new URL(url).protocol === 'https:';

test('every moment has the fields the app and the chat need', () => {
  assert.equal(version, 1);
  assert.equal(new Set(moments.map((m) => m.id)).size, moments.length, 'ids are unique');
  for (const m of moments) {
    assert.match(m.id, /^[a-z0-9]+(-[a-z0-9]+)*$/, m.id);
    assert.ok(['festival', 'month'].includes(m.kind), m.id);
    for (const key of ['name', 'region', 'greeting', 'ask']) assert.ok(m[key]?.trim(), `${m.id} ${key}`);
    assert.ok(m.greeting.length < 40 && !/[.!?,]$/.test(m.greeting), `${m.id} greeting is read before ", Name"`);
    assert.ok(m.ask.endsWith('?'), `${m.id} ask`);
    assert.ok(Number.isInteger(m.priority) && m.priority >= 0 && m.priority <= 100, `${m.id} priority`);
    assert.ok(m.names.length > 0 && m.names.every((name) => name.length >= (/^[\x00-\x7f]+$/.test(name) ? 3 : 2)), `${m.id} names`);
    assert.ok(m.dates || m.yearly, `${m.id} has dates`);
  }
});

test('facts are short plain sentences with a source', () => {
  for (const m of moments) {
    assert.ok(m.facts.length >= 2 && m.facts.length <= 3, m.id);
    for (const { text, source } of m.facts) {
      assert.ok(text.length <= 180 && text.endsWith('.') && !text.includes('\n'), `${m.id}: ${text}`);
      assert.ok(https(source), m.id);
    }
  }
});

test('dates are real, in order and inside their year', () => {
  for (const m of moments) {
    for (const [year, d] of Object.entries(m.dates ?? {})) {
      const label = `${m.id} ${year}`;
      const main = d.main ?? d.start;
      for (const day of [d.start, main, d.end]) assert.ok(realDate(day) && day.startsWith(year), label);
      assert.ok(d.start <= main && main <= d.end, label);
      assert.ok((Date.parse(d.end) - Date.parse(d.start)) / DAY < 16, `${label} is not too long`);
      assert.ok(https(d.source), label);
    }
    if (m.yearly) {
      const { start, end, main = start } = m.yearly;
      for (const day of [start, main, end]) assert.ok(realDate(`2028-${day}`), m.id);
      assert.ok(start <= main && main <= end, m.id);
      if (m.kind === 'festival') assert.ok(https(m.yearly.source), m.id);
    }
  }
});

test('each day of the year belongs to exactly one month entry', () => {
  const months = moments.filter((m) => m.kind === 'month');
  assert.equal(months.length, 12);
  for (let time = Date.UTC(2028, 0, 1); time < Date.UTC(2029, 0, 1); time += DAY) {
    const day = new Date(time).toISOString().slice(5, 10);
    assert.equal(months.filter((m) => m.yearly.start <= day && day <= m.yearly.end).length, 1, day);
  }
});

test('a festival always wins over the month', () => {
  const priority = (kind) => moments.filter((m) => m.kind === kind).map((m) => m.priority);
  assert.ok(Math.min(...priority('festival')) > Math.max(...priority('month')));
});
