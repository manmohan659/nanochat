'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { Pause, Play } from 'lucide-react';
import clsx from 'clsx';
import Chart from './Chart';
import { formatValue, type ChartSpec } from '@/lib/chart';
import { G, interest, projectile, WIDGETS, type Field, type Values, type WidgetSpec } from '@/lib/widget';

const W = 640;
const H = 260;
const num = (value: number, unit = '', digits = 1) =>
  `${value.toLocaleString('en-US', { maximumFractionDigits: digits })}${unit === '°' || unit === '%' ? unit : unit && ` ${unit}`}`;

function Slider({ field, value, onChange }: { field: Field; value: number; onChange: (v: number) => void }) {
  return (
    <label className="block min-w-[150px] flex-1 text-sm">
      <span className="flex justify-between gap-3">
        <span className="text-muted">{field.label}</span>
        <span className="tabular-nums">{num(value, field.unit, 2)}</span>
      </span>
      <input
        type="range" min={field.min} max={field.max} step={field.step} value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="mt-1 h-6 w-full cursor-pointer accent-[rgb(var(--accent))]"
      />
    </label>
  );
}

function Facts({ items }: { items: [string, string][] }) {
  return (
    <dl className="flex flex-wrap gap-x-8 gap-y-2">
      {items.map(([label, value]) => (
        <div key={label}>
          <dt className="text-xs text-muted">{label}</dt>
          <dd className="text-lg font-semibold leading-6 tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** A clock that plays from 0 to `duration` seconds and can be scrubbed. */
function useClock(duration: number) {
  const [share, setShare] = useState(0.5); // kept as a share, so it survives a change of duration
  const [playing, setPlaying] = useState(false);
  const length = useRef(duration);
  length.current = duration;

  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    let last = performance.now();
    const tick = (now: number) => {
      // Real time, except that very short and very long flights are kept watchable.
      const seconds = Math.min(5, Math.max(1, length.current));
      const step = (now - last) / 1000 / seconds;
      last = now;
      setShare((s) => {
        if (s + step >= 1) setPlaying(false);
        return Math.min(1, s + step);
      });
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing]);

  return {
    time: share * duration,
    playing,
    pause: () => setPlaying(false),
    play: () => { setShare(0); setPlaying(true); },
    scrub: (time: number) => { setPlaying(false); setShare(duration ? time / duration : 0); },
  };
}

function Timeline({ clock, duration, label }: { clock: ReturnType<typeof useClock>; duration: number; label: string }) {
  return (
    <div className="flex items-center gap-4">
      <button
        type="button"
        onClick={clock.playing ? clock.pause : clock.play}
        className="inline-flex h-10 shrink-0 items-center gap-2 rounded-full bg-fg px-4 text-sm font-medium text-page transition-opacity hover:opacity-85"
      >
        {clock.playing ? <Pause size={14} fill="currentColor" /> : <Play size={14} fill="currentColor" />}
        {clock.playing ? 'Pause' : label}
      </button>
      <label className="flex-1 text-sm">
        <span className="text-muted">Time </span>
        <span className="tabular-nums">{clock.time.toFixed(2)} s</span>
        <input
          type="range" min={0} max={duration} step="any" value={clock.time}
          onChange={(e) => clock.scrub(Number(e.target.value))}
          className="block h-6 w-full cursor-pointer accent-[rgb(var(--accent))]"
        />
      </label>
    </div>
  );
}

function curve(point: (share: number) => { x: number; y: number }): string {
  return Array.from({ length: 61 }, (_, i) => {
    const { x, y } = point(i / 60);
    return `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`;
  }).join('');
}

const scene = 'block w-full rounded-lg bg-panel';
const hills = 'M0,190 Q80,120 170,165 T350,150 T520,160 T640,130 V260 H0Z';

function Projectile({ values }: { values: Values }) {
  const flight = projectile(values);
  const clock = useClock(flight.time);
  const ground = H - 28;
  const scale = Math.min((W - 80) / Math.max(flight.range, 0.01), (ground - 28) / flight.height);
  const left = (W - flight.range * scale) / 2;
  const place = (t: number) => {
    const p = flight.at(t);
    return { x: left + p.x * scale, y: ground - p.y * scale };
  };
  const ball = place(clock.time);
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Path of the ball" className={scene}>
        <line x1={0} x2={W} y1={ground} y2={ground} className="stroke-muted/60" />
        <path d={curve((s) => place(s * flight.time))} fill="none" strokeWidth={2} strokeDasharray="2 7" strokeLinecap="round" className="stroke-muted" />
        <circle cx={ball.x} cy={ball.y} r={8} fill="var(--series-1)" />
      </svg>
      <Timeline clock={clock} duration={flight.time} label="Throw" />
      <Facts items={[['Distance', num(flight.range, 'm')], ['Highest point', num(flight.height, 'm')], ['Time in the air', num(flight.time, 's', 2)]]} />
    </>
  );
}

function Toss({ values }: { values: Values }) {
  const [onTrain, setOnTrain] = useState(false);
  const { train_speed: train, throw_speed: thrown } = values;
  const duration = (2 * thrown) / G;
  const clock = useClock(duration);
  const travel = train * duration;

  // Stretched to fit: the sideways and upward scales differ.
  const reach = Math.min(380, travel * 12);
  const rise = 40 + thrown * 6;
  const share = clock.time / duration;
  const height = (s: number) => 4 * s * (1 - s) * rise;
  const start = (W - reach) / 2;
  const carX = onTrain ? W / 2 : start + reach * share;
  const slide = onTrain ? -reach * share : 0;
  const hand = 164;
  const view = (train: boolean, label: string) => (
    <button
      type="button" aria-pressed={onTrain === train} onClick={() => setOnTrain(train)}
      className={clsx('h-9 rounded-full px-4 text-sm transition-colors', onTrain === train ? 'bg-accent/15 text-accent' : 'bg-raised text-muted hover:text-fg')}
    >
      {label}
    </button>
  );

  return (
    <>
      <div className="flex gap-2">{view(true, 'On the train')}{view(false, 'On the platform')}</div>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Ball seen from ${onTrain ? 'the train' : 'the platform'}`} className={scene}>
        <path d={hills} className="fill-raised" />
        <g transform={`translate(${slide} 0)`} className="stroke-line" strokeWidth={4}>
          {Array.from({ length: 11 }, (_, i) => <path key={i} d={`M${20 + i * 110},232 V120 h14`} fill="none" />)}
        </g>
        <line x1={0} x2={W} y1={232} y2={232} strokeWidth={2} className="stroke-muted/60" />
        <path
          d={curve((s) => ({ x: onTrain ? W / 2 + 14 : start + reach * s + 14, y: hand - height(s) }))}
          fill="none" strokeWidth={2} strokeDasharray="2 7" strokeLinecap="round" className="stroke-muted"
        />
        <g transform={`translate(${carX} 0)`}>
          <rect x={-90} y={202} width={180} height={18} rx={5} fill="var(--series-2)" />
          <circle cx={-58} cy={223} r={9} className="fill-muted" />
          <circle cx={58} cy={223} r={9} className="fill-muted" />
          <g className="stroke-fg" strokeWidth={5} strokeLinecap="round" fill="none">
            <path d="M0,200 V170 M0,176 L12,168" />
          </g>
          <circle cx={0} cy={158} r={8} className="fill-fg" />
          <circle cx={14} cy={hand - height(share)} r={7} fill="var(--series-1)" />
        </g>
      </svg>
      <Timeline clock={clock} duration={duration} label="Toss" />
      <p className="text-sm leading-6">
        {onTrain || train === 0
          ? 'The ball goes straight up and comes straight down into the same hand.'
          : `The ball moves forward with the train, so from here it follows a curve. It lands ${num(travel, 'm')} further along, still in the same hand.`}
        <span className="text-muted"> Drawn to fit, not to scale.</span>
      </p>
    </>
  );
}

function Graph({ values, quadratic }: { values: Values; quadratic: boolean }) {
  const { a, b } = values;
  const c = values.c ?? 0;
  const f = (x: number) => (quadratic ? a * x * x + b * x + c : a * x + b);
  // The window is set by the first values, so moving a slider visibly moves the curve.
  const [span] = useState(() => {
    const vertex = quadratic && a ? -b / (2 * a) : 0;
    const need = Math.max(Math.abs(f(0)), Math.abs(vertex) <= 10 ? Math.abs(f(vertex)) : 0) * 1.4;
    return [10, 20, 50, 100].find((s) => s >= need) ?? 200;
  });
  const [size, left, top] = [320, 160, 0];
  const x = (v: number) => left + ((v + 10) / 20) * size;
  const y = (v: number) => top + ((span - v) / (2 * span)) * size;

  const roots = quadratic && a
    ? [-1, 1].map((s) => (-b + s * Math.sqrt(b * b - 4 * a * c)) / (2 * a)).filter(Number.isFinite)
    : (quadratic ? b : a) ? [-(quadratic ? c : b) / (quadratic ? b : a)] : [];
  const crossings = [...new Set(roots.map((r) => num(r === 0 ? 0 : r, '', 2)))].join(' and ');
  const facts: [string, string][] = [['Crosses zero at x =', crossings || 'nowhere'], ['Crosses the y axis at', num(f(0), '', 2)]];
  if (quadratic && a) facts.push([a > 0 ? 'Lowest point' : 'Highest point', `(${num(-b / (2 * a), '', 2)}, ${num(f(-b / (2 * a)), '', 2)})`]);

  return (
    <>
      <svg viewBox={`0 0 ${W} ${size}`} role="img" aria-label="Graph of the function" className={clsx(scene, 'text-[11px]')}>
        {[-10, -5, 0, 5, 10].map((v) => (
          <g key={v}>
            <line x1={x(v)} x2={x(v)} y1={0} y2={size} className={v ? 'stroke-line' : 'stroke-muted'} />
            <line x1={left} x2={left + size} y1={y((v * span) / 10)} y2={y((v * span) / 10)} className={v ? 'stroke-line' : 'stroke-muted'} />
            {v !== 0 && Math.abs(v) < 10 && (
              <>
                <text x={x(v) + 4} y={y(0) + 13} className="fill-muted">{v}</text>
                <text x={x(0) + 4} y={y((v * span) / 10) - 4} className="fill-muted">{(v * span) / 10}</text>
              </>
            )}
          </g>
        ))}
        <svg x={left} y={0} width={size} height={size} viewBox={`${left} 0 ${size} ${size}`}>
          <path
            d={curve((s) => ({ x: x(-10 + 20 * s), y: Math.min(5000, Math.max(-5000, y(f(-10 + 20 * s)))) }))}
            fill="none" stroke="var(--series-1)" strokeWidth={2.5} strokeLinejoin="round"
          />
        </svg>
      </svg>
      <Facts items={facts} />
    </>
  );
}

function Interest({ values }: { values: Values }) {
  const balances = useMemo(() => interest(values), [values]);
  const last = balances[balances.length - 1];
  const spec: ChartSpec = {
    type: 'line', title: 'Balance by year', prefix: '', suffix: '',
    labels: balances.map((_, year) => String(year)),
    series: [{ name: 'Balance', values: balances.map((b) => Math.round(b)) }, { name: 'Starting amount', values: balances.map(() => values.amount) }],
  };
  return (
    <>
      <Chart spec={spec} />
      <Facts items={[
        [`After ${num(values.years)} ${values.years === 1 ? 'year' : 'years'}`, formatValue(Math.round(last), spec)],
        ['Interest earned', formatValue(Math.round(last - values.amount), spec)],
      ]} />
      <p className="text-sm text-muted">Interest is added once a year.</p>
    </>
  );
}

export default function Widget({ spec }: { spec: WidgetSpec }) {
  const [values, setValues] = useState(spec.values);
  return (
    <section aria-label={spec.title} className="my-5 space-y-4 rounded-xl border border-line p-4">
      <h3 className="!m-0 text-base font-medium">{spec.title}</h3>
      {spec.type === 'projectile' && <Projectile values={values} />}
      {spec.type === 'toss' && <Toss values={values} />}
      {(spec.type === 'line' || spec.type === 'quadratic') && <Graph values={values} quadratic={spec.type === 'quadratic'} />}
      {spec.type === 'interest' && <Interest values={values} />}
      <div className="flex flex-wrap gap-x-6 gap-y-3 border-t border-line pt-4">
        {WIDGETS[spec.type].fields.map((f) => (
          <Slider key={f.key} field={f} value={values[f.key]} onChange={(v) => setValues((old) => ({ ...old, [f.key]: v }))} />
        ))}
      </div>
    </section>
  );
}
