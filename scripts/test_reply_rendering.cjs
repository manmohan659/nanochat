const { test } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { parseReply, advanceReveal, splitMarkdown, settlePartial, safeHttpUrl } = require(path.join(process.argv[2], 'reply.js'));
const { parseChart, parseCard, chartsFromTable, parseNumber, pieSlices, axisTicks, formatValue } = require(path.join(process.argv[2], 'chart.js'));
const { parseWidget, projectile, interest } = require(path.join(process.argv[2], 'widget.js'));

const call = (tool, args) => `<|python_start|>${JSON.stringify({ tool, arguments: args })}<|python_end|>`;
const result = (value) => `<|output_start|>${typeof value === 'string' ? value : JSON.stringify(value)}<|output_end|>`;
const kinds = (blocks) => blocks.map((b) => b.kind);

test('a reply splits into thinking, a tool step and the answer', () => {
  const raw = `<think>add them</think>Let me see. ${call('calculator', { expression: '2+3' })}${result({ tool: 'calculator', success: true, output: { expression: '2+3', value: 5 }, error: null })}\nThe result is 5.`;
  const blocks = parseReply(raw);
  assert.deepEqual(kinds(blocks), ['think', 'text', 'tool', 'text']);
  assert.equal(blocks[2].input, '2+3'); assert.equal(blocks[2].answer, '5'); assert.equal(blocks[2].status, 'done');
});

test('search results: direct answer is separate, and only http links are kept', () => {
  const [step] = parseReply(call('web_search', { query: 'q' }) + result({ tool: 'web_search', success: true, output: { results: [
    { url: 'https://tavily.com/answer', title: 'Tavily direct answer', snippet: 'Short.' },
    { url: 'https://www.example.com/a', title: 'A', snippet: 's' },
    { url: 'javascript:alert(1)', title: 'bad' },
  ] } }));
  assert.equal(step.answer, 'Short.');
  assert.deepEqual(step.sources.map((s) => [s.host, s.title]), [['example.com', 'A']]);
  assert.equal(safeHttpUrl('data:text/html,x'), null);
});

test('an opened page is named by its title and shown as one source', () => {
  const c = call('open_page', { url: 'https://www.example.com/a', find: 'price' });
  const [step] = parseReply(c + result({ tool: 'open_page', success: true, output: { url: 'https://www.example.com/a', title: 'Prices', passages: ['It costs 5.', 'More.'] } }));
  assert.equal(step.input, 'Prices');
  assert.deepEqual(step.sources, [{ url: 'https://www.example.com/a', host: 'example.com', title: 'Prices', snippet: 'It costs 5.' }]);
  assert.equal(parseReply(c, true)[0].input, 'https://www.example.com/a');
  const [failed] = parseReply(c + result({ tool: 'open_page', success: false, error: 'the page could not be opened' }));
  assert.equal(failed.status, 'failed'); assert.deepEqual(failed.sources, []);
});

test('a result cut in the middle keeps its whole sources', () => {
  const [step] = parseReply(call('web_search', { query: 'q' }) + result('{"output":{"results":[{"url":"https://a.com","title":"A"},{"url":"https://b.com","ti'));
  assert.deepEqual(step.sources.map((s) => s.host), ['a.com']);
});

test('tool states: running, failed, interrupted; repeated results collapse', () => {
  const c = call('calculator', { expression: '1/0' });
  assert.equal(parseReply(c, true)[0].status, 'running');
  assert.equal(parseReply(c)[0].status, 'interrupted');
  const bad = result({ tool: 'calculator', success: false, error: 'division by zero' });
  const blocks = parseReply(c + bad + bad);
  assert.equal(blocks.length, 1); assert.equal(blocks[0].status, 'failed');
});

test('a reply that is only thinking shows it as the answer, once the model has ended', () => {
  const raw = '<think>Rinse the rice.\n\n1. **Boil** it.';
  assert.deepEqual(parseReply(raw), [{ kind: 'text', content: 'Rinse the rice.\n\n1. **Boil** it.' }]);
  assert.deepEqual(kinds(parseReply(raw + '</think>')), ['text']);
  assert.deepEqual(kinds(parseReply(raw, true)), ['think']); // still writing
  assert.deepEqual(kinds(parseReply(raw, false, false)), ['think']); // stopped by the user, or failed
  assert.deepEqual(kinds(parseReply('Let me see. <think>hm')), ['text', 'think']);
});

test('several steps: calls that return the same result each finish, and thinking resumes', () => {
  const refused = result({ success: false, error: 'No tool calls left.' });
  const blocks = parseReply(`<think>first ${call('calculator', { expression: '1+1' })}${refused} then ${call('calculator', { expression: '2+2' })}${refused} so</think>Done.`);
  assert.deepEqual(kinds(blocks), ['think', 'tool', 'think', 'tool', 'think', 'text']);
  assert.deepEqual(blocks.filter((b) => b.kind === 'tool').map((b) => b.status), ['failed', 'failed']);
});

test('orphan and half-arrived markers are never shown', () => {
  assert.deepEqual(parseReply('a</think> b<|output_end|>').map((b) => b.content), ['a b']);
  assert.equal(parseReply('Hello <|pyth', true)[0].content, 'Hello');
  assert.equal(parseReply('1 < 2')[0].content, '1 < 2');
});

test('cleaning leaves code and its indentation alone', () => {
  const code = '```html\n<b>x</b>\n    Answer: 4\n```';
  assert.equal(parseReply(`<b>Hi</b>\n\n${code}`)[0].content, `Hi\n\n${code}`);
  assert.equal(parseReply('- a\n    - b\n        - c')[0].content, '- a\n    - b\n        - c');
  assert.equal(parseReply('    indented code')[0].content, '    indented code');
});

test('text is revealed in steps, tool blocks at once', () => {
  const text = `ab${call('calculator', { expression: '1' })}cd`;
  assert.equal(advanceReveal(text, 0, 1), 1);
  assert.equal(advanceReveal(text, 1, 5), text.length - 2);
  assert.equal(advanceReveal(text, text.length - 2, 1), text.length - 1);
});

test('markdown splits only where rendering is unchanged', () => {
  assert.deepEqual(splitMarkdown('a\n\nb').length, 2);
  assert.equal(splitMarkdown('1. a\n\n   more\n\n2. b').length, 1);
  assert.equal(splitMarkdown('```\na\n\nb\n```').length, 1);
  const text = '# T\n\n- a\n    - b\n\n```py\nx\n\n\ny\n```\n\nend';
  assert.equal(splitMarkdown(text).join('\n'), text);
});

test('half-written markdown is settled', () => {
  assert.equal(settlePartial('a **bo'), 'a **bo**');
  assert.equal(settlePartial('see [docs](https://ex'), 'see docs');
  assert.equal(settlePartial('| a | b'), '');
  assert.equal(settlePartial('| a | b |\n| - | - |\n| 1 | 2 |\n| 3'), '| a | b |\n| - | - |\n| 1 | 2 |');
});

test('chart block: line, unit, bad rows, pie', () => {
  const chart = parseChart('type: line\ntitle: Rain: monthly\nunit: mm\nMonth | Delhi | Mumbai\nJan | 20 | 1\noops\nFeb | x | y\nMar | 1,024 | -2');
  assert.equal(chart.type, 'line'); assert.equal(chart.title, 'Rain: monthly');
  assert.deepEqual(chart.labels, ['Jan', 'Mar']);
  assert.deepEqual(chart.series, [{ name: 'Delhi', values: [20, 1024] }, { name: 'Mumbai', values: [1, -2] }]);
  assert.equal(formatValue(-2, chart), '−2 mm');
  const pie = parseChart('type: pie\nPart | Share\n' + 'abcdefgh'.split('').map((l, i) => `${l} | ${i + 1}`).join('\n'));
  assert.equal(pie.type, 'pie');
  const slices = pieSlices(pie);
  assert.equal(slices.length, 6); assert.equal(slices[5].label, 'Other (3)');
  assert.ok(Math.abs(slices.reduce((s, x) => s + x.share, 0) - 1) < 1e-9);
  assert.equal(parseChart('type: pie\nA | B\nx | -1\ny | 2').type, 'bar');
  assert.equal(parseChart('type: bar\ntitle: nothing'), null);
});

test('card block', () => {
  assert.deepEqual(parseCard('title: Everest\nHeight: 8,849 m\nOpen: 9:30\nbroken'), {
    title: 'Everest', facts: [{ label: 'Height', value: '8,849 m' }, { label: 'Open', value: '9:30' }],
  });
  assert.equal(parseCard('nothing here'), null);
});

test('tables: which columns become charts', () => {
  assert.deepEqual(chartsFromTable(['Drink', 'Notes'], [['a', 'x'], ['b', 'y']]), []);
  const mixed = chartsFromTable(['#', 'City', 'People', 'Growth'], [['1', 'A', '1,000', '2%'], ['2', 'B', '3,000', '4%']]);
  assert.deepEqual(mixed.map((c) => c.title), ['People', 'Growth']);
  assert.deepEqual(mixed[0].labels, ['A', 'B']); assert.equal(mixed[1].suffix, '%');
  assert.equal(chartsFromTable(['Year', 'Sales'], [['2021', '1'], ['2022', '2'], ['2023', '4']])[0].type, 'line');
  assert.deepEqual(parseNumber('$1,200.50'), { value: 1200.5, prefix: '$', suffix: '' });
  assert.equal(parseNumber('about 5'), null);
});

test('axis steps are round and cover the data', () => {
  assert.deepEqual(axisTicks(0, 97), [0, 25, 50, 75, 100]);
  assert.deepEqual(axisTicks(0, 0), [0, 0.25, 0.5, 0.75, 1]);
  const ticks = axisTicks(-3, 8); assert.ok(ticks[0] <= -3 && ticks.at(-1) >= 8 && ticks.includes(0));
});

test('widget: defaults, limits, units and unknown types', () => {
  assert.deepEqual(parseWidget('type: projectile\nspeed: 30 m/s\nangle: 400').values, { speed: 30, angle: 90, gravity: 9.8 });
  assert.deepEqual(parseWidget('type: toss\ntrain speed: fast').values, { train_speed: 15, throw_speed: 5 });
  assert.equal(parseWidget('type: interest\namount: $5,000').values.amount, 5000);
  assert.equal(parseWidget('type: quadratic\na: -2').values.a, -2);
  assert.equal(parseWidget('type: constructor'), null);
  assert.equal(parseWidget('speed: 3'), null);
});

test('widget maths', () => {
  const flight = projectile({ speed: 20, angle: 45, gravity: 10 });
  assert.ok(Math.abs(flight.range - 40) < 1e-9); assert.ok(Math.abs(flight.height - 10) < 1e-9);
  assert.ok(Math.abs(flight.at(flight.time).y) < 1e-9);
  assert.equal(projectile({ speed: 10, angle: 90, gravity: 10 }).range, 0);
  assert.deepEqual(interest({ amount: 100, rate: 10, years: 2 }).map((v) => Math.round(v * 100) / 100), [100, 110, 121]);
});

/* The reply from the live site that showed as one paragraph and a heading. */
const COUNT_WORDS = `def count_words_in_file(file_path):
    try:
        with open(file_path, 'r') as file:
            words = file.read().split()
            return len(words)
    except FileNotFoundError:
        print(f"File {file_path} not found.")
        return None

# Example usage:
file_path = 'example.txt'
print(count_words_in_file(file_path))`;
const text = (raw, streaming) => parseReply(raw, streaming).map((b) => b.content).join('');
const fenced = (code, language = 'python') => '```' + language + '\n' + code + '\n```';

test('code without a fence gets one, and the words around it stay words', () => {
  const note = 'Note: This function counts words until it reaches a blank line. If you want more, use a dedicated word counter.';
  assert.equal(text(`${COUNT_WORDS}\n${note}`), `${fenced(COUNT_WORDS)}\n\n${note}`);
  assert.equal(text(`Here is the code:\n${COUNT_WORDS}\n\n${note}`), `Here is the code:\n\n${fenced(COUNT_WORDS)}\n\n${note}`);
  assert.equal(text(`python\n${COUNT_WORDS}`), fenced(COUNT_WORDS));
  assert.equal(text(`${COUNT_WORDS}\n\`\`\`\n\n${note}`), `${fenced(COUNT_WORDS)}\n\n${note}`); // closed, never opened
  // Lost indentation can't be brought back, but the lines stay lines.
  const flat = COUNT_WORDS.replace(/^ +/gm, '');
  assert.equal(text(flat), fenced(flat));
});

test('a comment after a call does not hide the code', () => {
  const calls = 'print(is_even(10))  # True\nprint(is_even(11))  # False';
  assert.equal(text(`You can use it like this:\n${calls}`), `You can use it like this:\n\n${fenced(calls)}`);
});

test('unfenced code in other languages', () => {
  for (const [language, code] of [
    ['javascript', 'const fs = require("fs");\n\nfunction count(path) {\n  return fs.readFileSync(path, "utf8").split(/\\s+/).length;\n}\n\nconsole.log(count("a.txt"));'],
    ['java', 'public class Main {\n  public static void main(String[] args) {\n    System.out.println("hi");\n  }\n}'],
    ['cpp', '#include <iostream>\nusing namespace std;\n\nint main() {\n  cout << "hi";\n  return 0;\n}'],
    ['sql', 'SELECT name, COUNT(*)\nFROM users\nWHERE age > 30\nGROUP BY name;'],
    ['html', '<!DOCTYPE html>\n<html>\n<body>\n  <b>Hi</b>\n</body>\n</html>'],
    ['bash', 'pip install requests'],
    ['python', 'import os\nimport numpy as np\n\nx = [\n    1,\n]\n"""\nPlain words in a string.\n"""\nfor i in range(3):\n    print(i)'],
  ]) assert.equal(text(`Try this.\n\n${code}\n\nThat is all.`), `Try this.\n\n${fenced(code, language)}\n\nThat is all.`);
});

test('prose, sums, lists and fenced code are not taken for code', () => {
  for (const raw of [
    '# Masala chai\n\n## You need\n- 2 cups of water\n- ginger (fresh)\n\n1. Boil the water.\n2. Add the tea; wait.',
    'x = 5\ny = 3\nx + y = 8',
    'Import taxes rose.\nimport duties are high in many places.\nfrom Delhi to Mumbai by train.',
    'Select the file you want, then print it.\nReturn to the menu (see above).',
    'For each city in this list:\n- Delhi\n- Mumbai',
    'class sizes are small: about ten.\nlet us begin.',
    '# Heading\n\nSome words.\n\n# Another heading\n\nMore words.',
    'def is a keyword in Python. print is a function.',
    '| a | b |\n|---|---|\n| 1 | 2 |',
    `Here:\n\n${fenced('def f():\n  return 1')}\n\nand\n\n\`\`\`chart\ntype: bar\nA | 1\n\`\`\``,
    '```python\nprint(1)',
  ]) {
    assert.equal(text(raw), raw);
    for (let n = 1; n <= raw.length; n++) if (!raw.includes('def f')) assert.ok(!text(raw.slice(0, n), true).startsWith('```python\n#'));
  }
  assert.equal(text(`${fenced('a = 1')}\n\n# Why it works\n\nIt just does.`), `${fenced('a = 1')}\n\n# Why it works\n\nIt just does.`);
});

test('while it is written, unfenced code never falls back into prose', () => {
  let inCode = false;
  for (let n = 1; n <= COUNT_WORDS.length; n++) {
    const now = text(COUNT_WORDS.slice(0, n), true);
    const code = now.startsWith('```python\n') && now.endsWith('\n```');
    if (inCode) assert.ok(code, `left the code block at ${JSON.stringify(COUNT_WORDS.slice(0, n).slice(-20))}`);
    inCode ||= code;
    if (n >= 4) assert.ok(code, String(n));
  }
});
