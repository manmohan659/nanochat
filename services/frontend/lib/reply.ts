import { fenceBareCode } from './code';

/** Turns the raw text of a reply into blocks the chat can draw.
 *
 *  The model writes its thinking and tool use inline, between markers. All of it
 *  is untrusted: nothing here returns HTML, and only http(s) links are kept. */

export interface Source {
  url: string;
  host: string;
  title: string;
  snippet: string;
}

export interface ToolStep {
  kind: 'tool';
  name: string;
  /** The search query or the calculator expression. */
  input: string;
  status: 'running' | 'done' | 'failed' | 'interrupted';
  /** Calculator value, or the search service's own short answer. */
  answer: string;
  sources: Source[];
  error: string;
  rawCall: string;
  rawResult: string;
}

export type ReplyBlock =
  | { kind: 'text'; content: string }
  | { kind: 'think'; content: string; closed: boolean }
  | ToolStep;

const THINK_START = '<think>';
const THINK_END = '</think>';
const CALL_START = '<|python_start|>';
const CALL_END = '<|python_end|>';
const RESULT_START = '<|output_start|>';
const RESULT_END = '<|output_end|>';
const MARKERS = [THINK_START, THINK_END, CALL_START, CALL_END, RESULT_START, RESULT_END];
const MARKER_SPLIT = /(<think>|<\/think>|<\|(?:python|output)_(?:start|end)\|>)/;

/** `finished` means the model ended the reply itself: not still writing, stopped or failed. */
export function parseReply(raw: string, streaming = false, finished = !streaming): ReplyBlock[] {
  const blocks: ReplyBlock[] = [];
  let thinking = false;
  let collecting: 'call' | 'result' | null = null;
  let buffer = '';
  let lastResult = '';

  const addText = (content: string) => {
    if (!content) return;
    const kind = thinking ? 'think' : 'text';
    const last = blocks[blocks.length - 1];
    if (last && last.kind === kind && !(last.kind === 'think' && last.closed)) last.content += content;
    else if (kind === 'think') blocks.push({ kind, content, closed: false });
    else blocks.push({ kind, content });
  };
  const closeThink = () => {
    const last = blocks[blocks.length - 1];
    if (last?.kind === 'think') last.closed = true;
  };
  const addResult = (content: string) => {
    const key = content.replace(/\s+/g, ' ').trim();
    const waiting = [...blocks].reverse().find((b): b is ToolStep => b.kind === 'tool' && b.status === 'running');
    // The model sometimes repeats a result word for word, with no new call. Show it once.
    if (!waiting && key && key === lastResult) return;
    lastResult = key;
    if (waiting) Object.assign(waiting, describeTool(waiting.rawCall, content));
    else blocks.push(describeTool('', content));
  };

  for (const part of (streaming ? dropPartialMarker(raw) : raw).split(MARKER_SPLIT)) {
    if (part === CALL_START || part === RESULT_START) {
      closeThink();
      collecting = part === CALL_START ? 'call' : 'result';
      buffer = '';
    } else if (part === CALL_END) {
      if (collecting === 'call') blocks.push(describeTool(buffer, null));
      collecting = null;
    } else if (part === RESULT_END) {
      if (collecting === 'result') addResult(buffer);
      collecting = null;
    } else if (collecting) {
      buffer += part;
    } else if (part === THINK_START) {
      thinking = true;
    } else if (part === THINK_END) {
      closeThink();
      thinking = false;
    } else {
      addText(part);
    }
  }

  if (collecting === 'call') blocks.push(describeTool(buffer, null));
  if (collecting === 'result' && !streaming) addResult(buffer);

  // The model sometimes writes its whole answer as thinking and ends there. Show that as the answer.
  const last = blocks[blocks.length - 1];
  if (finished && last?.kind === 'think' && !blocks.some((b) => b.kind === 'text' && b.content.trim())) {
    blocks[blocks.length - 1] = { kind: 'text', content: last.content };
  }

  return blocks
    .map((block): ReplyBlock => {
      if (block.kind === 'text') return { ...block, content: cleanText(fenceBareCode(block.content, streaming)) };
      if (block.kind === 'think') return { ...block, content: block.content.trim(), closed: block.closed || !streaming };
      if (block.status === 'running' && !streaming) return { ...block, status: 'interrupted' };
      return block;
    })
    .filter((block) => block.kind === 'tool' || block.content.trim() !== '' || (block.kind === 'think' && !block.closed));
}

/** While streaming, hide a marker that has only half arrived, such as "<|pyth". */
function dropPartialMarker(raw: string): string {
  const start = raw.lastIndexOf('<');
  if (start === -1) return raw;
  const tail = raw.slice(start);
  return MARKERS.some((m) => m !== tail && m.startsWith(tail)) ? raw.slice(0, start) : raw;
}

/** How far the reveal may move: text is typed out, but a tool block appears whole. */
export function advanceReveal(text: string, shown: number, step: number): number {
  const next = Math.min(text.length, shown + step);
  for (const [open, close] of [[CALL_START, CALL_END], [RESULT_START, RESULT_END]]) {
    const start = text.lastIndexOf(open, next);
    if (start === -1) continue;
    const end = text.indexOf(close, start);
    if (end === -1) return text.length;
    if (end + close.length > next) return end + close.length;
  }
  return next;
}

/* ---------------------------------- tools --------------------------------- */

type Json = Record<string, unknown>;

function parseObject(raw: string): Json | null {
  try {
    const value: unknown = JSON.parse(raw);
    return value && typeof value === 'object' && !Array.isArray(value) ? (value as Json) : null;
  } catch {
    return null;
  }
}

const asObject = (value: unknown): Json =>
  value && typeof value === 'object' && !Array.isArray(value) ? (value as Json) : {};
const asText = (value: unknown): string =>
  typeof value === 'string' ? value : typeof value === 'number' ? String(value) : '';

function describeTool(rawCall: string, rawResult: string | null): ToolStep {
  const call = parseObject(rawCall);
  const result = rawResult === null ? null : parseObject(rawResult);
  const args = asObject(call?.arguments ?? call?.args);
  const output = asObject(result?.output);
  const error = asText(result?.error);
  // The server runs a payload that is not JSON as a calculator expression.
  const partialJson = !call && rawCall.trim().startsWith('{');
  const name = asText(call?.tool ?? call?.name ?? result?.tool)
    || (partialJson ? /"tool"\s*:\s*"(\w+)"/.exec(rawCall)?.[1] ?? 'tool' : rawCall.trim() ? 'calculator' : 'tool');

  const results = Array.isArray(output.results) ? output.results.map(asObject) : salvageResults(rawResult ?? '');
  // An opened page is its own source: its best passage stands in for the search snippet.
  const passages = Array.isArray(output.passages) ? output.passages : [];
  if (passages.length) results.splice(0, results.length, { url: output.url, title: output.title, snippet: passages[0] });
  const isDirectAnswer = (r: Json) => /^https:\/\/tavily\.com\/answer$/.test(asText(r.url));

  return {
    kind: 'tool',
    name,
    input: asText(args.query) || asText(args.expression) || asText(output.expression) || asText(output.title) || asText(args.url) || (call || partialJson ? '' : rawCall.trim()),
    status: rawResult === null ? 'running' : error || result?.success === false ? 'failed' : 'done',
    answer: asText(output.value) || asText(output.answer) || asText(results.find(isDirectAnswer)?.snippet),
    sources: results.filter((r) => !isDirectAnswer(r)).flatMap(toSource),
    error,
    rawCall,
    rawResult: rawResult ?? '',
  };
}

/** Results are cut at 4096 characters, which can leave invalid JSON. Keep the whole entries. */
function salvageResults(raw: string): Json[] {
  return (raw.match(/\{[^{}]*"url"[^{}]*\}/g) ?? []).map(parseObject).filter((r): r is Json => r !== null);
}

function toSource(result: Json): Source[] {
  const url = safeHttpUrl(asText(result.url));
  if (!url) return [];
  const host = new URL(url).hostname.replace(/^www\./, '');
  return [{ url, host, title: asText(result.title) || host, snippet: asText(result.snippet) }];
}

export function safeHttpUrl(raw: string): string | null {
  try {
    const url = new URL(raw);
    return url.protocol === 'https:' || url.protocol === 'http:' ? url.href : null;
  } catch {
    return null;
  }
}

/* ----------------------------------- text --------------------------------- */

const FENCED = /(^ {0,3}```[\s\S]*?(?:^ {0,3}```[ \t]*$|$(?![\s\S])))/m;

/** Remove leftovers from training data that the model sometimes writes. Code is left alone. */
function cleanText(text: string): string {
  return text
    .split(FENCED)
    .map((part, i) =>
      i % 2 === 1
        ? part
        : part
            .replace(/<\/?(?:b|i|strong|em|u|small|big|code)\s*>/gi, '')
            .replace(/^\s*<\s*$/gm, '')
            .replace(/^[ \t]*(?:Answer|Response|Final answer|Reply)[ \t]*:[ \t]*/gim, '')
            .replace(/!\[[^\]]*?\](?!\()/g, ''),
    )
    .join('')
    .replace(/^\s*\n/, '')
    .trimEnd();
}

/** Split markdown at safe blank lines, so that only the last piece changes while
 *  streaming. Lists, indented text and fenced code are never split. */
export function splitMarkdown(text: string): string[] {
  if (/^ {0,3}\[[^\]]+\]:/m.test(text)) return [text]; // link definitions apply to the whole text
  const pieces: string[] = [];
  let current: string[] = [];
  let fence = '';
  let blank = false;
  for (const line of text.split('\n')) {
    const mark = /^ {0,3}(```+|~~~+)/.exec(line)?.[1];
    const continues = /^(?:\s|[-*+]\s|\d+[.)]\s)/.test(line);
    if (!fence && blank && line.trim() && !continues) {
      pieces.push(current.join('\n'));
      current = [];
    }
    if (mark) {
      if (!fence) fence = mark;
      else if (mark[0] === fence[0] && mark.length >= fence.length) fence = '';
    }
    current.push(line);
    blank = !fence && line.trim() === '';
  }
  if (current.join('').trim()) pieces.push(current.join('\n'));
  return pieces;
}

/** Make a half-written last piece render steadily: close open emphasis and code,
 *  and hold back links and tables until they can be drawn. */
export function settlePartial(piece: string): string {
  if (/^ {0,3}(?:```|~~~)/m.test(piece)) return piece;
  const lines = piece.split('\n');
  const tableStart = lines.findIndex((l) => l.trim().startsWith('|'));
  if (tableStart !== -1) {
    // Wait for the row under the header, then show only finished rows.
    const rule = lines[tableStart + 1] ?? '';
    const ruleDone = lines.length > tableStart + 2 && /^[\s|:-]+$/.test(rule) && rule.includes('-');
    return lines.slice(0, ruleDone ? -1 : tableStart).join('\n');
  }
  let out = piece.replace(/!?\[([^\]\n]*)(?:\]\([^)\n]*)?$/, '$1');
  out = out.replace(/(?<![*_`])[*_`]{1,2}$/, '');
  if ((out.match(/`/g) ?? []).length % 2) out += '`';
  else if ((out.match(/\*\*/g) ?? []).length % 2) out = out.trimEnd() + '**';
  return out;
}

/** What the model is doing at the end of a reply that is still being written. */
export function replyPhase(raw: string): 'think' | 'tool' | 'write' {
  if (!raw.trim()) return 'think';
  if (raw.lastIndexOf(CALL_START) > raw.lastIndexOf(RESULT_END)) return 'tool';
  return raw.lastIndexOf(THINK_START) > raw.lastIndexOf(THINK_END) ? 'think' : 'write';
}
