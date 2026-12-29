'use client';

import { memo, useMemo } from 'react';
import ReactMarkdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeHighlight from 'rehype-highlight';
import type { Element, ElementContent, Root, RootContent } from 'hast';
import 'highlight.js/styles/github-dark.css';
import CopyButton from './CopyButton';
import DataView from './DataView';
import Widget from './Widget';
import { chartRows, chartsFromTable, parseCard, parseChart, type ChartSpec } from '@/lib/chart';
import { parseWidget } from '@/lib/widget';
import { safeHttpUrl, settlePartial, splitMarkdown } from '@/lib/reply';

type HastNode = Root | RootContent | ElementContent;

function textOf(node: HastNode | undefined): string {
  if (!node) return '';
  if (node.type === 'text') return node.value;
  return 'children' in node ? node.children.map(textOf).join('') : '';
}

function elements(node: HastNode | undefined, tag: string): Element[] {
  if (!node || !('children' in node)) return [];
  return node.children.flatMap((c) =>
    c.type !== 'element' ? [] : c.tagName === tag ? [c] : elements(c, tag),
  );
}

/** Wrap each word in a span. React keeps the spans already on screen, so only new words fade in. */
function rehypeWords() {
  const visit = (node: Root | Element) => {
    node.children = node.children.flatMap((child): ElementContent[] => {
      if (child.type === 'element') {
        if (child.tagName !== 'pre' && child.tagName !== 'code') visit(child);
        return [child];
      }
      if (child.type !== 'text' || !child.value.trim()) return [child as ElementContent];
      return child.value.split(/(\s+)/).filter(Boolean).map((value): ElementContent =>
        /^\s/.test(value)
          ? { type: 'text', value }
          : { type: 'element', tagName: 'span', properties: { className: ['word'] }, children: [{ type: 'text', value }] },
      );
    }) as typeof node.children;
  };
  return visit;
}

const waiting = (label: string) => (
  <div className="my-5 flex h-32 items-center justify-center rounded-xl border border-line text-sm">
    <span className="shimmer">{label}</span>
  </div>
);

function CodeBlock({ code, language, children }: { code: string; language: string; children: React.ReactNode }) {
  return (
    <div className="my-5 overflow-hidden rounded-xl border border-line bg-[#0d0d0d] text-[#ececec]">
      <div className="flex items-center justify-between py-1 pl-4 pr-1 text-xs text-[#9e9e9e] [&_button:hover]:bg-white/10 [&_button:hover]:text-white [&_button]:text-[#9e9e9e]">
        <span>{language || 'code'}</span>
        <CopyButton text={code} label="Copy code" />
      </div>
      <pre className="nice-scrollbar overflow-x-auto px-4 pb-4 pt-1 font-mono text-sm leading-6 [overflow-wrap:normal]">{children}</pre>
    </div>
  );
}

function PlainTable({ all, charts, title }: { all: string[][]; charts: ChartSpec[]; title?: string }) {
  const [headers, ...rows] = all;
  return (
    <DataView headers={headers} rows={rows} charts={charts} title={title} startWithChart={charts.length > 0}>
      <thead><tr>{headers.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
    </DataView>
  );
}

function ChartBlock({ code }: { code: string }) {
  const chart = parseChart(code);
  const rows = chartRows(code);
  if (!chart && rows.length < 2) return <CodeBlock code={code} language="chart">{code}</CodeBlock>;
  return <PlainTable all={rows} charts={chart ? [chart] : []} title={chart?.title} />;
}

function CardBlock({ code }: { code: string }) {
  const card = parseCard(code);
  if (!card) return <CodeBlock code={code} language="card">{code}</CodeBlock>;
  return (
    <section className="my-5 rounded-xl border border-line bg-panel px-5 py-4">
      {card.title && <h3 className="!mb-3 !mt-0 text-lg font-semibold">{card.title}</h3>}
      <dl className="grid gap-x-8 gap-y-3 sm:grid-cols-2">
        {card.facts.map((fact, i) => (
          <div key={i}>
            <dt className="text-sm leading-5 text-muted">{fact.label}</dt>
            <dd className="leading-6">{fact.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

const components = (live: boolean): Components => ({
  a: ({ href, children }) => {
    const url = safeHttpUrl(href ?? '');
    return url ? <a href={url} target="_blank" rel="noopener noreferrer nofollow">{children}</a> : <>{children}</>;
  },
  // Loading an image address the model wrote would let a web page it read send chat
  // text to another server. Show a link, which only loads when someone clicks it.
  img: ({ src, alt }) => {
    const url = typeof src === 'string' ? safeHttpUrl(src) : null;
    return url ? <a href={url} target="_blank" rel="noopener noreferrer nofollow">{alt || 'Image'}</a> : <>{alt}</>;
  },
  pre: ({ node, children }) => {
    const code = elements(node, 'code')[0];
    const classes = Array.isArray(code?.properties.className) ? code.properties.className.map(String) : [];
    const language = classes.find((c) => c.startsWith('language-'))?.slice(9) ?? '';
    const text = textOf(code).replace(/\n$/, '');
    if (language === 'chart') return live ? waiting('Drawing the chart') : <ChartBlock code={text} />;
    if (language === 'card') return live ? waiting('Laying out the card') : <CardBlock code={text} />;
    if (language === 'widget') {
      if (live) return waiting('Setting up');
      const widget = parseWidget(text);
      if (widget) return <Widget spec={widget} />;
    }
    return <CodeBlock code={text} language={language}>{children}</CodeBlock>;
  },
  table: ({ node, children }) => {
    const headers = elements(node, 'th').map((c) => textOf(c).trim());
    const rows = elements(elements(node, 'tbody')[0], 'tr').map((r) => elements(r, 'td').map((c) => textOf(c).trim()));
    return <DataView headers={headers} rows={rows} charts={live ? [] : chartsFromTable(headers, rows)}>{children}</DataView>;
  },
});

const LIVE = components(true);
const FINISHED = components(false);
const highlight: [typeof rehypeHighlight, { plainText: string[] }] = [rehypeHighlight, { plainText: ['chart', 'card', 'widget'] }];

const Piece = memo(function Piece({ text, typing, live }: { text: string; typing: boolean; live: boolean }) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      rehypePlugins={typing ? [highlight, rehypeWords] : [highlight]}
      components={live ? LIVE : FINISHED}
    >
      {text}
    </ReactMarkdown>
  );
});

export default function Markdown({ text, typing }: { text: string; typing: boolean }) {
  const pieces = useMemo(() => splitMarkdown(text), [text]);
  return (
    <>
      {pieces.map((piece, i) => {
        const live = typing && i === pieces.length - 1;
        return <Piece key={i} text={live ? settlePartial(piece) : piece} typing={typing} live={live} />;
      })}
    </>
  );
}
