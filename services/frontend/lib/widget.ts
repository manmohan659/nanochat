/** Interactive widgets that a reply can include. The model only names one and gives
 *  numbers; the drawing and all the maths are ours, and no model text is ever run.
 *
 *  ```widget
 *  type: projectile
 *  speed: 20
 *  angle: 45
 *  ```
 *  Every field is optional. A missing or unreadable value uses the default, and a
 *  value outside the range is moved to the nearest end. */

export interface Field {
  key: string;
  label: string;
  unit: string;
  min: number;
  max: number;
  step: number;
  value: number;
}

const field = (key: string, label: string, unit: string, min: number, max: number, step: number, value: number): Field =>
  ({ key, label, unit, min, max, step, value });

export const WIDGETS = {
  projectile: {
    title: 'Throw a ball',
    fields: [
      field('speed', 'Speed', 'm/s', 1, 100, 1, 20),
      field('angle', 'Angle', '°', 5, 90, 1, 45),
      field('gravity', 'Gravity', 'm/s²', 1, 25, 0.1, 9.8),
    ],
  },
  toss: {
    title: 'Toss a ball on a moving train',
    fields: [
      field('train_speed', 'Train speed', 'm/s', 0, 60, 1, 15),
      field('throw_speed', 'Throw speed', 'm/s', 1, 15, 0.5, 5),
    ],
  },
  line: {
    title: 'y = ax + b',
    fields: [field('a', 'a', '', -10, 10, 0.1, 1), field('b', 'b', '', -20, 20, 0.5, 0)],
  },
  quadratic: {
    title: 'y = ax² + bx + c',
    fields: [
      field('a', 'a', '', -5, 5, 0.1, 1),
      field('b', 'b', '', -10, 10, 0.1, 0),
      field('c', 'c', '', -20, 20, 0.5, 0),
    ],
  },
  interest: {
    title: 'Compound interest',
    fields: [
      field('amount', 'Starting amount', '', 100, 1_000_000, 100, 10_000),
      field('rate', 'Yearly rate', '%', 0, 30, 0.1, 8),
      field('years', 'Years', '', 1, 50, 1, 10),
    ],
  },
} satisfies Record<string, { title: string; fields: Field[] }>;

export type WidgetType = keyof typeof WIDGETS;
export type Values = Record<string, number>;

export interface WidgetSpec {
  type: WidgetType;
  title: string;
  values: Values;
}

export function parseWidget(raw: string): WidgetSpec | null {
  const given = new Map<string, string>();
  for (const line of raw.split('\n')) {
    const m = /^\s*([a-z_ ]+?)\s*:\s*(.+?)\s*$/i.exec(line);
    if (m) given.set(m[1].toLowerCase().replace(/ /g, '_'), m[2]);
  }
  const type = given.get('type')?.toLowerCase() ?? '';
  if (!Object.hasOwn(WIDGETS, type)) return null;
  const { title, fields } = WIDGETS[type as WidgetType];
  const values = Object.fromEntries(
    fields.map((f) => {
      const number = /[-−]?\d[\d,]*(?:\.\d+)?|[-−]?\.\d+/.exec(given.get(f.key) ?? '')?.[0];
      const value = number === undefined ? f.value : Number(number.replace(/,/g, '').replace('−', '-'));
      return [f.key, Math.min(f.max, Math.max(f.min, value))];
    }),
  );
  return { type: type as WidgetType, title: (given.get('title') ?? title).slice(0, 120), values };
}

export const G = 9.8;

export function projectile({ speed, angle, gravity }: Values) {
  const radians = (angle * Math.PI) / 180;
  const vx = angle === 90 ? 0 : speed * Math.cos(radians);
  const vy = speed * Math.sin(radians);
  const time = (2 * vy) / gravity;
  return {
    time,
    range: vx * time,
    height: (vy * vy) / (2 * gravity),
    at: (t: number) => ({ x: vx * t, y: Math.max(0, vy * t - (gravity * t * t) / 2) }),
  };
}

/** Balance at the end of each year, with interest added once a year. */
export function interest({ amount, rate, years }: Values): number[] {
  return Array.from({ length: years + 1 }, (_, year) => amount * (1 + rate / 100) ** year);
}
