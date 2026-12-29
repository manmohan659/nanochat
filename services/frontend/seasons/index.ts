import type { Mode } from '@/themes/types';

/** What a festival or month brings to the screen. Its dates and facts are in calendar.json, under the same id. */
export interface SeasonArt {
  /** A small drawing, 72 by 72, whose bottom edge is the ground it stands on. */
  guest: string;
  /** Takes the place of the theme's accent. Checked against every theme by scripts/test_looks.cjs. */
  colours?: Partial<Record<Mode, { accent: string; onAccent: string }>>;
}

/** One file each, so only today's drawing is downloaded. */
const ART: Record<string, () => Promise<{ default: SeasonArt }>> = {
  'makar-sankranti': () => import('./art/makar-sankranti'),
  pongal: () => import('./art/pongal'),
  'magh-bihu': () => import('./art/magh-bihu'),
  losar: () => import('./art/losar'),
  nyokum: () => import('./art/nyokum'),
  'eid-al-fitr': () => import('./art/eid-al-fitr'),
  holi: () => import('./art/holi'),
  gangaur: () => import('./art/gangaur'),
  'rongali-bihu': () => import('./art/rongali-bihu'),
  onam: () => import('./art/onam'),
  'durga-puja': () => import('./art/durga-puja'),
  diwali: () => import('./art/diwali'),
  hornbill: () => import('./art/hornbill'),
  christmas: () => import('./art/christmas'),
  'kashmir-shawl': () => import('./art/kashmir-shawl'),
  'kutch-embroidery': () => import('./art/kutch-embroidery'),
  phulkari: () => import('./art/phulkari'),
  'muga-silk': () => import('./art/muga-silk'),
  madhubani: () => import('./art/madhubani'),
  warli: () => import('./art/warli'),
  leheriya: () => import('./art/leheriya'),
  'kanchipuram-silk': () => import('./art/kanchipuram-silk'),
  'aranmula-mirror': () => import('./art/aranmula-mirror'),
  kantha: () => import('./art/kantha'),
  pattachitra: () => import('./art/pattachitra'),
  'naga-shawl': () => import('./art/naga-shawl'),
};

export async function loadSeasonArt(id: string): Promise<SeasonArt | null> {
  return (await ART[id]?.())?.default ?? null;
}
