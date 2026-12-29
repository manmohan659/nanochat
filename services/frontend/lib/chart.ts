/** Charts and fact cards in a reply. The formats are described in docs/answer-formats.md.
 *  Model output is untrusted, so every field is checked and capped, and a block
 *  that does not fit returns null. */

export interface ChartSpec {
  type: 'bar' | 'line' | 'pie';
  title: string;
  labels: string[];
  series: { name: string; values: (number | null)[] }[];
  prefix: string;
  suffix: string;
}

export interface CardSpec {
  title: string;
  facts: { label: string; value: string }[];
}

const MAX_SERIES = 6;
const MAX_POINTS = 60;
const MAX_FACTS = 12;

const splitRow = (line: string) => line.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());

/** Rows of a chart block, without its header lines. Used when it cannot be drawn. */
export function chartRows(raw: string): string[][] {
  return raw.split('\n').filter((l) => l.includes('|') && !/^[\s|:-]+$/.test(l)).map(splitRow);
}

/** A ```chart block: "type:", "title:" and "unit:" lines, then a row of column names,
 *  then one row per label, with cells split by "|". */
export function parseChart(raw: string): ChartSpec | null {
  const header: Record<string, string> = {};
  for (const line of raw.split('\n')) {
    if (line.includes('|')) break;
    const m = /^\s*(type|title|unit)\s*:\s*(.*?)\s*$/i.exec(line);
    if (m) header[m[1].toLowerCase()] = m[2];
  }
  const [columns, ...body] = chartRows(raw);
  if (!columns || columns.length < 2) return null;

  // A row without a single number is dropped, so one bad row does not spoil the chart.
  const rows = body
    .map((cells) => ({ label: cells[0], values: columns.slice(1).map((_, i) => parseNumber(cells[i + 1] ?? '')) }))
    .filter((r) => r.values.some((v) => v !== null))
    .slice(0, MAX_POINTS);
  const series = columns.slice(1, 1 + MAX_SERIES)
    .map((name, i) => ({ name: name || 'Value', values: rows.map((r) => r.values[i]?.value ?? null) }))
    .filter((s) => s.values.some((v) => v !== null));
  if (rows.length < 2 || series.length === 0) return null;

  const wanted = header.type?.toLowerCase();
  const values = series[0].values;
  const shares = series.length === 1 && values.every((v) => v === null || v >= 0) && values.some((v) => v);
  const unit = (header.unit ?? '').slice(0, 16);
  const currency = /^[$€£₹]$/.test(unit);
  return {
    type: wanted === 'line' ? 'line' : wanted === 'pie' && shares ? 'pie' : 'bar',
    title: (header.title ?? '').slice(0, 120),
    labels: rows.map((r) => r.label),
    series,
    prefix: currency ? unit : '',
    suffix: currency ? '' : unit,
  };
}

/** A ```card block: a "title:" line, then lines of "Label: value". */
export function parseCard(raw: string): CardSpec | null {
  const pairs = raw.split('\n').flatMap((line) => {
    const at = line.indexOf(':');
    const label = line.slice(0, at).trim();
    const value = line.slice(at + 1).trim();
    return at > 0 && label && value ? [{ label, value }] : [];
  });
  const title = pairs[0]?.label.toLowerCase() === 'title' ? pairs.shift()!.value : '';
  return pairs.length ? { title, facts: pairs.slice(0, MAX_FACTS) } : null;
}

/** Slices of a pie, largest first. Past the number of colours, the smallest are put together. */
export function pieSlices(spec: ChartSpec): { label: string; value: number; share: number }[] {
  const all = spec.labels
    .map((label, i) => ({ label, value: spec.series[0].values[i] ?? 0 }))
    .filter((s) => s.value > 0)
    .sort((a, b) => b.value - a.value);
  const total = all.reduce((sum, s) => sum + s.value, 0);
  const rest = all.length > MAX_SERIES ? all.splice(MAX_SERIES - 1) : [];
  if (rest.length) all.push({ label: `Other (${rest.length})`, value: rest.reduce((sum, s) => sum + s.value, 0) });
  return all.map((s) => ({ ...s, share: s.value / total }));
}

/* ------------------------------ charts from tables ------------------------------ */

const NUMBER = /^[~≈]?\s*([-−]?)\s*([$€£₹]?)\s*([-−]?)(\d[\d,]*(?:\.\d+)?|\.\d+)\s*(%|[a-zA-Z°/]{1,8})?$/;
const EMPTY = /^(?:|-|–|—|n\/?a)$/i;
const NOT_A_MEASURE = /^(?:#|no\.?|s\.?\s?no\.?|id|rank|year|date|month|day|step)$/i;

interface Cell { value: number; prefix: string; suffix: string }

export function parseNumber(raw: string): Cell | null {
  const m = NUMBER.exec(raw.trim());
  if (!m) return null;
  const value = Number(m[4].replace(/,/g, '')) * (m[1] || m[3] ? -1 : 1);
  return Number.isFinite(value) ? { value, prefix: m[2], suffix: m[5] ?? '' } : null;
}

/** Charts that a table can be drawn as. Columns share a chart only when they use
 *  the same unit and a similar scale, because a chart has one axis. */
export function chartsFromTable(headers: string[], rows: string[][]): ChartSpec[] {
  if (rows.length < 2 || rows.length > MAX_POINTS || headers.length < 2) return [];
  const columns = headers.map((name, c) => {
    const cells = rows.map((r) => (r[c] ?? '').trim());
    const parsed = cells.map(parseNumber);
    const filled = parsed.filter((p): p is Cell => p !== null);
    const uniform = filled.every((p) => p.prefix === filled[0].prefix && p.suffix === filled[0].suffix);
    const numeric = filled.length >= 2 && uniform && cells.every((cell, i) => parsed[i] !== null || EMPTY.test(cell));
    return { name, cells, parsed, numeric, unit: filled[0] };
  });

  const labelColumn = columns.find((c) => !c.numeric) ?? columns[0];
  const measures = columns.filter((c) => c !== labelColumn && c.numeric && !NOT_A_MEASURE.test(c.name.trim()));
  const size = (c: (typeof columns)[number]) => Math.max(...c.parsed.map((p) => Math.abs(p?.value ?? 0)));

  const groups: (typeof columns)[] = [];
  for (const m of measures) {
    const home = groups.find(
      ([first, ...rest]) =>
        rest.length + 1 < MAX_SERIES &&
        first.unit.prefix === m.unit.prefix &&
        first.unit.suffix === m.unit.suffix &&
        Math.max(size(first), size(m)) <= 20 * Math.min(size(first), size(m)),
    );
    if (home) home.push(m);
    else groups.push([m]);
  }

  const overTime = rows.length >= 3 && labelColumn.cells.every((l) => /^(?:1[5-9]|20)\d\d(?:[-/]\d\d?)?$/.test(l));
  return groups.map((group) => ({
    type: overTime ? 'line' : 'bar',
    title: group.map((c) => c.name).join(', '),
    labels: labelColumn.cells,
    series: group.map((c) => ({ name: c.name, values: c.parsed.map((p) => p?.value ?? null) })),
    prefix: group[0].unit.prefix,
    suffix: group[0].unit.suffix,
  }));
}

/** Round axis steps that cover the data and always include zero for bars. */
export function axisTicks(min: number, max: number, count = 4): number[] {
  if (min === max) { min = Math.min(0, min); max = Math.max(0, max) || 1; }
  const rough = (max - min) / count;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = ([1, 2, 2.5, 5, 10].find((s) => s * power >= rough) ?? 10) * power;
  const first = Math.floor(min / step + 1e-9);
  const last = Math.ceil(max / step - 1e-9);
  return Array.from({ length: last - first + 1 }, (_, i) => Number(((first + i) * step).toPrecision(12)));
}

export function formatValue(value: number, spec: Pick<ChartSpec, 'prefix' | 'suffix'>, compact = false): string {
  const digits = new Intl.NumberFormat('en-US', compact
    ? { notation: 'compact', maximumFractionDigits: 1 }
    : { maximumFractionDigits: 4 }).format(Math.abs(value));
  const gap = spec.suffix && spec.suffix !== '%' ? ' ' : '';
  return `${value < 0 ? '−' : ''}${spec.prefix}${digits}${gap}${spec.suffix}`;
}
