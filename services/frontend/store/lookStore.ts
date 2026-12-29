import { create } from 'zustand';
import calendar from '@/seasons/calendar.json';
import { SEASON_ART } from '@/seasons';
import { DEFAULT_THEME, findTheme } from '@/themes';
import type { ChatState, Mode, ThemeArt } from '@/themes/types';
import { currentMoment, type Moment } from '@/lib/season';

const MOMENTS = calendar.moments as Moment[];

function stored(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}
function store(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* private window: the choice lasts until the page closes */
  }
}

interface LookState {
  started: boolean;
  /** The reader's own pick, or null while they have not picked. */
  picked: string | null;
  mode: Mode;
  festivals: boolean;
  /** Today's festival or month, whether or not the reader wants to see it. */
  today: Moment | null;
  /** Art of the theme on screen. Null while it loads, and for the plain look. */
  art: ThemeArt | null;
  view: ChatState['view'];
  phase: ChatState['phase'];

  start: () => void;
  refreshDay: () => void;
  pick: (slug: string) => void;
  setMode: (mode: Mode) => void;
  setFestivals: (on: boolean) => void;
}

export const useLookStore = create<LookState>()((set) => ({
  started: false,
  picked: null,
  mode: 'night',
  festivals: true,
  today: null,
  art: null,
  view: 'home',
  phase: 'idle',

  start: () => {
    set({
      started: true,
      picked: findTheme(stored('look'))?.slug ?? null,
      mode: stored('theme') === 'light' ? 'day' : 'night',
      festivals: stored('festivals') !== 'off',
      today: currentMoment(MOMENTS, new Date(), window.location.search),
    });
  },
  refreshDay: () => {
    const today = currentMoment(MOMENTS, new Date(), window.location.search);
    set((s) => (s.today?.id === today?.id ? s : { today }));
  },
  pick: (slug) => {
    if (!findTheme(slug)) return;
    store('look', slug);
    set((s) => selectTheme(s).slug === slug ? { picked: slug } : { picked: slug, art: null });
  },
  setMode: (mode) => {
    store('theme', mode === 'day' ? 'light' : 'dark');
    set({ mode });
  },
  setFestivals: (on) => {
    store('festivals', on ? 'on' : 'off');
    set({ festivals: on });
  },
}));

/** Today's moment, or null when the reader has turned festivals off. */
export const selectMoment = (s: LookState) => (s.festivals ? s.today : null);

export function selectTheme(s: LookState) {
  return findTheme(s.picked) ?? findTheme(selectMoment(s)?.theme) ?? findTheme(DEFAULT_THEME)!;
}

export const selectSeasonArt = (s: LookState) => {
  const moment = selectMoment(s);
  return moment ? SEASON_ART[moment.id] ?? null : null;
};
