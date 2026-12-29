/** Send clock preferences only. The server owns the instant. */
export function clientClock() {
  const { timeZone, locale } = Intl.DateTimeFormat().resolvedOptions();
  return { time_zone: timeZone || 'UTC', locale };
}

export function calendarBounds(now: Date) {
  const start = (days: number) => new Date(now.getFullYear(), now.getMonth(), now.getDate() - days).getTime();
  return { today: start(0), yesterday: start(1), week: start(6), tomorrow: start(-1) };
}

// Legacy DB results without an offset are UTC, including SQLite test fixtures.
export function instant(value: string): number {
  return Date.parse(/T.*(?:Z|[+-]\d\d:\d\d)$/i.test(value) ? value : value + 'Z');
}
