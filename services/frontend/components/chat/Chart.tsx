'use client';

import { useEffect, useRef, useState } from 'react';
import { axisTicks, formatValue, pieSlices, type ChartSpec } from '@/lib/chart';

const PLOT_HEIGHT = 220;
const TOP = 12;
const AXIS_HEIGHT = 28;
const MAX_BAR = 24;
const CHAR_WIDTH = 6.6;

const color = (i: number) => `var(--series-${i + 1})`;
const clip = (label: string, max: number) => (label.length > max ? `${label.slice(0, Math.max(1, max - 1))}…` : label);

/** A bar that is rounded only at the end away from the baseline. */
function barPath(x: number, y: number, w: number, h: number, end: 'top' | 'bottom' | 'left' | 'right'): string {
  const r = Math.min(4, w / 2, h / 2);
  const [tl, tr, br, bl] = {
    top: [r, r, 0, 0], right: [0, r, r, 0], bottom: [0, 0, r, r], left: [r, 0, 0, r],
  }[end];
  return `M${x + tl},${y}h${w - tl - tr}q${tr},0 ${tr},${tr}v${h - tr - br}q0,${br} ${-br},${br}h${-(w - bl - br)}q${-bl},0 ${-bl},${-bl}v${-(h - tl - bl)}q0,${-tl} ${tl},${-tl}z`;
}

function Pie({ spec }: { spec: ChartSpec }) {
  const [active, setActive] = useState<number | null>(null);
  const slices = pieSlices(spec);
  const radius = 62;
  const around = 2 * Math.PI * radius;
  const gap = slices.length > 1 ? 2 : 0;
  let before = 0;
  return (
    <figure className="m-0 flex flex-wrap items-center gap-x-8 gap-y-4" onPointerLeave={() => setActive(null)}>
      <svg width={160} height={160} viewBox="0 0 160 160" role="img" aria-label={`Pie chart: ${spec.title || spec.series[0].name}`} className="-rotate-90">
        {slices.map((s, i) => {
          const start = before;
          before += s.share;
          return (
            <circle
              key={i} cx={80} cy={80} r={radius} fill="none" stroke={color(i)} strokeWidth={28}
              strokeDasharray={`${Math.max(1, s.share * around - gap)} ${around}`} strokeDashoffset={-start * around}
              opacity={active === null || active === i ? 1 : 0.45}
              onPointerEnter={() => setActive(i)}
            />
          );
        })}
      </svg>
      <ul className="!m-0 min-w-[200px] flex-1 !list-none !space-y-0 !p-0 text-sm">
        {slices.map((s, i) => (
          <li key={i} onPointerEnter={() => setActive(i)} className="flex items-center gap-2.5 py-1" style={{ opacity: active === null || active === i ? 1 : 0.55 }}>
            <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: color(i) }} />
            <span className="min-w-0 flex-1">{s.label}</span>
            <span className="tabular-nums text-muted">{formatValue(s.value, spec)}</span>
            {spec.suffix !== '%' && <span className="w-12 text-right font-medium tabular-nums">{(s.share * 100).toFixed(s.share < 0.1 ? 1 : 0)}%</span>}
          </li>
        ))}
      </ul>
    </figure>
  );
}

export default function Chart({ spec }: { spec: ChartSpec }) {
  return spec.type === 'pie' ? <Pie spec={spec} /> : <AxisChart spec={spec} />;
}

function AxisChart({ spec }: { spec: ChartSpec }) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [active, setActive] = useState<number | null>(null);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const { labels, series } = spec;
  const values = series.flatMap((s) => s.values.filter((v): v is number => v !== null));
  const low = Math.min(...values);
  const high = Math.max(...values);
  const isLine = spec.type === 'line';
  // Bars are read by length, so their axis always starts at zero.
  const ticks = axisTicks(isLine ? low : Math.min(0, low), isLine ? high : Math.max(0, high));
  const min = ticks[0];
  const max = ticks[ticks.length - 1];
  const compact = Math.max(Math.abs(min), Math.abs(max)) >= 10000;
  const tickText = ticks.map((t) => formatValue(t, spec, compact));
  const longest = Math.max(...labels.map((l) => l.length));

  const gutter = Math.max(...tickText.map((t) => t.length)) * CHAR_WIDTH + 12;
  const sideways = !isLine && longest * CHAR_WIDTH + 8 > (width - gutter) / labels.length;

  let body: React.ReactNode = null;
  let height = TOP + PLOT_HEIGHT + AXIS_HEIGHT;
  let anchor = { x: 0, y: 0 };

  const hit = (i: number, x: number, y: number, w: number, h: number) => (
    <rect
      key={i}
      x={x} y={y} width={Math.max(0, w)} height={Math.max(0, h)}
      fill="transparent"
      tabIndex={0}
      aria-label={`${labels[i]}: ${series.map((s) => `${s.name} ${s.values[i] === null ? 'no value' : formatValue(s.values[i]!, spec)}`).join(', ')}`}
      className="outline-none focus-visible:stroke-muted"
      onPointerEnter={() => setActive(i)}
      onPointerDown={() => setActive(i)}
      onFocus={() => setActive(i)}
      onBlur={() => setActive(null)}
    />
  );
  const dim = (i: number) => (active === null || active === i ? 1 : 0.45);

  if (width > 0 && sideways) {
    const names = Math.min(longest * CHAR_WIDTH + 12, width * 0.4);
    const bar = Math.min(MAX_BAR, Math.max(8, 36 / series.length));
    const band = series.length * (bar + 2) + 14;
    const room = 56; // for the value at the end of each bar
    const left = names + (min < 0 ? room : 0);
    const x = (v: number) => left + ((v - min) / (max - min)) * (width - left - room);
    height = labels.length * band + 4;
    body = labels.map((label, i) => (
      <g key={i} opacity={dim(i)}>
        <text x={names - 10} y={i * band + band / 2} textAnchor="end" dominantBaseline="central" className="fill-muted">
          {clip(label, Math.floor((names - 10) / CHAR_WIDTH))}
        </text>
        {series.map((s, j) => {
          const v = s.values[i];
          if (v === null) return null;
          const y = i * band + 7 + j * (bar + 2);
          const size = Math.max(1, Math.abs(x(v) - x(0)));
          return (
            <g key={j}>
              <path d={barPath(Math.min(x(v), x(0)), y, size, bar, v < 0 ? 'left' : 'right')} fill={color(j)} />
              {bar >= 12 && (
                <text
                  x={x(v) + (v < 0 ? -6 : 6)} y={y + bar / 2}
                  textAnchor={v < 0 ? 'end' : 'start'} dominantBaseline="central" className="fill-fg"
                >
                  {formatValue(v, spec, true)}
                </text>
              )}
            </g>
          );
        })}
      </g>
    ));
    body = <>{body}<line x1={x(0)} x2={x(0)} y1={0} y2={height} className="stroke-muted/60" />{labels.map((_, i) => hit(i, 0, i * band, width, band))}</>;
    if (active !== null) anchor = { x: width / 2, y: active * band };
  } else if (width > 0) {
    const plot = width - gutter;
    const y = (v: number) => TOP + (1 - (v - min) / (max - min)) * PLOT_HEIGHT;
    const band = plot / labels.length;
    const center = (i: number) => gutter + band * (i + 0.5);
    // Every bar keeps its name. A line can skip some, since its labels are in order.
    const every = isLine ? Math.ceil((longest * CHAR_WIDTH + 12) / band) : 1;
    const bar = Math.min(MAX_BAR, (band * 0.75) / series.length - 2);
    const group = series.length * (bar + 2) - 2;

    body = (
      <>
        {ticks.map((t, i) => (
          <g key={t}>
            <line x1={gutter} x2={width} y1={y(t)} y2={y(t)} className={t === 0 ? 'stroke-muted/60' : 'stroke-line'} />
            <text x={gutter - 8} y={y(t)} textAnchor="end" dominantBaseline="central" className="fill-muted">{tickText[i]}</text>
          </g>
        ))}
        {labels.map((label, i) =>
          i % every === 0 ? (
            <text key={i} x={center(i)} y={TOP + PLOT_HEIGHT + 18} textAnchor="middle" className="fill-muted">{label}</text>
          ) : null,
        )}
        {isLine && active !== null && (
          <line x1={center(active)} x2={center(active)} y1={TOP} y2={TOP + PLOT_HEIGHT} className="stroke-muted" />
        )}
        {series.map((s, j) =>
          isLine ? (
            <g key={j}>
              <path
                d={s.values.map((v, i) => (v === null ? '' : `${i === 0 || s.values[i - 1] === null ? 'M' : 'L'}${center(i)},${y(v)}`)).join('')}
                fill="none" stroke={color(j)} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round"
              />
              {s.values.map((v, i) =>
                v !== null && (i === active || labels.length <= 12) ? (
                  <circle key={i} cx={center(i)} cy={y(v)} r={4} fill={color(j)} strokeWidth={2} className="stroke-page" />
                ) : null,
              )}
            </g>
          ) : (
            s.values.map((v, i) => {
              if (v === null) return null;
              const size = Math.max(1, Math.abs(y(v) - y(0)));
              return (
                <path
                  key={`${j}-${i}`}
                  d={barPath(center(i) - group / 2 + j * (bar + 2), Math.min(y(v), y(0)), bar, size, v < 0 ? 'bottom' : 'top')}
                  fill={color(j)} opacity={dim(i)}
                />
              );
            })
          ),
        )}
        {labels.map((_, i) => hit(i, gutter + band * i, TOP, band, PLOT_HEIGHT + AXIS_HEIGHT))}
      </>
    );
    if (active !== null) {
      const tops = series.flatMap((s) => (s.values[active] === null ? [] : [y(s.values[active]!)]));
      anchor = { x: center(active), y: Math.min(...tops, TOP + PLOT_HEIGHT) };
    }
  }

  return (
    <figure className="m-0">
      {series.length > 1 && (
        <ul className="!m-0 !mb-3 flex !list-none flex-wrap gap-x-4 gap-y-1 !space-y-0 !p-0 text-xs text-muted">
          {series.map((s, i) => (
            <li key={i} className="flex items-center gap-1.5">
              <span className={isLine ? 'h-0.5 w-3.5 rounded' : 'h-2.5 w-2.5 rounded-sm'} style={{ background: color(i) }} />
              {s.name}
            </li>
          ))}
        </ul>
      )}
      <div ref={box} className="relative" style={{ minHeight: height }} onPointerLeave={() => setActive(null)}>
        {width > 0 && (
          <svg
            width={width} height={height} role="group"
            aria-label={`${isLine ? 'Line' : 'Bar'} chart: ${spec.title || series.map((s) => s.name).join(', ')}`}
            className="block text-xs [font-variant-numeric:tabular-nums]"
          >
            {body}
          </svg>
        )}
        {active !== null && width > 0 && (
          <div
            role="status"
            className="pointer-events-none absolute z-10 w-max max-w-[220px] rounded-lg border border-line bg-raised px-3 py-2 text-xs leading-5 shadow-lg"
            style={{
              left: Math.min(Math.max(anchor.x, 90), Math.max(90, width - 90)),
              top: anchor.y - 8,
              transform: 'translate(-50%, -100%)',
            }}
          >
            <div className="text-muted">{labels[active]}</div>
            {series.map((s, i) => (
              <div key={i} className="flex items-center gap-2">
                <span className="h-0.5 w-3 rounded" style={{ background: color(i) }} />
                <span className="font-semibold text-fg">{s.values[active] === null ? 'No value' : formatValue(s.values[active]!, spec)}</span>
                <span className="text-muted">{s.name}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </figure>
  );
}
