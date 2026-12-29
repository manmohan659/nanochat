/** Which festival or month the chat celebrates on a given day. Pure functions, so every rule can be tested. */

export interface Fact { text: string; source: string }
interface Span { start: string; end: string; source?: string; provisional?: boolean }

export interface Moment {
  id: string;
  kind: 'festival' | 'month';
  name: string;
  region: string;
  /** When two moments share a day, the higher one is shown. */
  priority: number;
  greeting: string;
  /** The question a tap sends to samosaChaat. */
  ask: string;
  names?: string[];
  facts: Fact[];
  /** Festivals that move: YYYY-MM-DD in India, end day included, one entry for each year. */
  dates?: Record<string, Span>;
  /** Fixed days: MM-DD, end day included. May run over the new year. */
  yearly?: { start: string; end: string };
  /** A theme to wear for the festival, for readers who have not picked one themselves. */
  theme?: string;
}

/** Today's date in India as YYYY-MM-DD, wherever the reader is. */
export function indiaDate(now: Date): string {
  // India has had one offset, +5:30, and no summer time since 1945.
  return new Date(now.getTime() + 5.5 * 3600_000).toISOString().slice(0, 10);
}

export function isOn(moment: Moment, day: string): boolean {
  const span = moment.dates?.[day.slice(0, 4)];
  if (span && span.start <= day && day <= span.end) return true;
  if (!moment.yearly) return false;
  const { start, end } = moment.yearly;
  const md = day.slice(5);
  return start <= end ? start <= md && md <= end : md >= start || md <= end;
}

export function momentOn(moments: Moment[], day: string): Moment | null {
  return moments
    .filter((m) => isOn(m, day))
    .sort((a, b) => b.priority - a.priority || a.id.localeCompare(b.id))[0] ?? null;
}

/** What to show now. ?festival=gangaur or ?day=2027-04-10 in the address previews another one. */
export function currentMoment(moments: Moment[], now: Date, query = ''): Moment | null {
  const params = new URLSearchParams(query);
  const named = moments.find((m) => m.id === params.get('festival'));
  if (named) return named;
  const day = params.get('day');
  return momentOn(moments, day && /^\d{4}-\d{2}-\d{2}$/.test(day) ? day : indiaDate(now));
}
