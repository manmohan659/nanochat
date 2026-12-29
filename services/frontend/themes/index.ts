import type { Theme } from './types';

/** To add a theme, see README.md in this folder. The first one is the default. */
export const THEMES: Theme[] = [
  {
    slug: 'thar', name: 'Thar', greeting: 'Where to from here?',
    line: 'Dunes dyed like turban cloth, and a caravan that walks while it thinks.',
    load: () => import('./thar'),
  },
  {
    slug: 'kanchi', name: 'Kanchi', greeting: 'Come in. What’s on your mind?',
    line: 'One rice-flour line, drawn at the doorstep on Kanchipuram silk.',
    load: () => import('./kanchi'),
  },
  {
    slug: 'bengal', name: 'Bengal', greeting: 'The rain is nearly here.',
    line: 'The monsoon leans over a wide river, and one red sail goes out to meet it.',
    load: () => import('./bengal'),
  },
  {
    slug: 'kashmir', name: 'Kashmir', greeting: 'Come, sit by the water',
    line: 'Snow peaks doubled in a still lake, under one burning chinar bough.',
    load: () => import('./kashmir'),
  },
  {
    slug: 'kutch', name: 'Kutch', greeting: 'Come, sit. What are we making?',
    line: 'A flamingo of the salt desert, sewn in thread and small mirrors.',
    load: () => import('./kutch'),
  },
  {
    slug: 'dhaar', name: 'Dhaar', greeting: 'Pour it out. I’m listening.',
    line: 'One pour of tea, thrown from hand to hand across the whole screen.',
    load: () => import('./dhaar'),
  },
  {
    slug: 'safar', name: 'Safar', greeting: 'Where shall we go next?',
    line: 'One long train ride, from desert to backwater to rain to snow.',
    load: () => import('./safar'),
  },
  { slug: 'plain', name: 'Plain', greeting: 'What shall we cook up?', line: 'No pictures. The lightest on data and battery.' },
];

export const DEFAULT_THEME = THEMES[0].slug;
export const findTheme = (slug: string | null | undefined) => THEMES.find((t) => t.slug === slug);
