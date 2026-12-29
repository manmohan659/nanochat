'use client';

import { useState } from 'react';
import clsx from 'clsx';
import Chart from './Chart';
import CopyButton from './CopyButton';
import type { ChartSpec } from '@/lib/chart';

interface Props {
  headers: string[];
  rows: string[][];
  charts: ChartSpec[];
  /** The table as rendered markdown, so links and emphasis in cells are kept. */
  children: React.ReactNode;
  title?: string;
  startWithChart?: boolean;
}

/** Tab-separated, so that it pastes into a spreadsheet as cells. A leading formula
 *  character is quoted, because the text comes from the model. */
function toTsv(headers: string[], rows: string[][]): string {
  const cell = (s: string) => {
    const flat = s.replace(/\s+/g, ' ').trim();
    return /^[=+@]|^-(?![\d.])/.test(flat) ? `'${flat}` : flat;
  };
  return [headers, ...rows].map((r) => r.map(cell).join('\t')).join('\n');
}

export default function DataView({ headers, rows, charts, children, title, startWithChart }: Props) {
  const [view, setView] = useState(startWithChart ? 0 : -1); // -1 is the table
  const chart = charts[view];
  const tab = (index: number, label: string) => (
    <button
      key={index}
      type="button"
      aria-pressed={view === index}
      onClick={() => setView(index)}
      className={clsx(
        'max-w-[180px] truncate rounded-md px-2.5 py-1 text-xs transition-colors',
        view === index ? 'bg-raised text-fg' : 'text-muted hover:text-fg',
      )}
    >
      {label}
    </button>
  );

  return (
    <div className="my-5 overflow-hidden rounded-xl border border-line">
      <div className="flex items-center gap-1 border-b border-line py-1 pl-2 pr-1">
        <div className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto">
          {charts.length > 0 && tab(-1, 'Table')}
          {charts.map((c, i) => tab(i, charts.length > 1 ? `Chart: ${c.title}` : 'Chart'))}
          {title && <span className="truncate pl-2 text-sm font-medium">{title}</span>}
          {!title && charts.length === 0 && <span className="pl-2 text-xs text-muted">Table</span>}
        </div>
        <CopyButton text={toTsv(headers, rows)} label="Copy table" />
      </div>
      {chart ? (
        <div className="p-4"><Chart key={view} spec={chart} /></div>
      ) : (
        <div className="nice-scrollbar overflow-x-auto">
          <table className="w-full border-collapse text-sm leading-6 [&_td]:min-w-[90px] [&_td]:border-t [&_td]:border-line [&_td]:px-4 [&_td]:py-2.5 [&_td]:align-top [&_td]:tabular-nums [&_th]:whitespace-nowrap [&_th]:px-4 [&_th]:py-2.5 [&_th]:font-medium [&_th]:text-muted [&_th:not([style])]:text-left [&_thead+tbody>tr:first-child>td]:border-line">
            {children}
          </table>
        </div>
      )}
    </div>
  );
}
