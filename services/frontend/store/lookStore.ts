import { create } from 'zustand';
import calendar from '@/seasons/calendar.json';
import { DEFAULT_THEME, findTheme } from '@/themes';
import type { ChatState, Mode, ThemeArt } from '@/themes/types';
import type { SeasonArt } from '@/seasons';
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
  /** The look of the landing page they came from. It sets "look-first", and never overrides a pick. */
  first: string | null;
  mode: Mode;
  festivals: boolean;
  /** Today's festival or month, whether or not the reader wants to see it. */
  today: Moment | null;
  /** Art of the theme on screen. Null while it loads, and for the plain look. */
  art: ThemeArt | null;
  /** Art of today's festival. Null while it loads, and when there is none. */
  seasonArt: SeasonArt | null;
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
  first: null,
  mode: 'night',
  festivals: true,
  today: null,
  art: null,
  seasonArt: null,
  view: 'home',
  phase: 'idle',

  start: () => {
    set({
      started: true,
      picked: findTheme(stored('look'))?.slug ?? null,
      first: findTheme(stored('look-first'))?.slug ?? null,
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
  return findTheme(s.picked) ?? findTheme(selectMoment(s)?.theme) ?? findTheme(s.first) ?? findTheme(DEFAULT_THEME)!;
}
