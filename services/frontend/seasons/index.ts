import type { Mode } from '@/themes/types';

/** What a festival brings to the screen. Its dates and facts are in calendar.json, under the same id. */
export interface SeasonArt {
  /** A small drawing, 72 by 72, whose bottom edge is the ground it stands on. */
  guest: string;
  /** Takes the place of the theme's accent. Checked against every theme by scripts/test_looks.cjs. */
  colours?: Partial<Record<Mode, { accent: string; onAccent: string }>>;
}

export const SEASON_ART: Record<string, SeasonArt> = {};
