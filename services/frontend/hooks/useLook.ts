'use client';

import { useEffect, useLayoutEffect } from 'react';
import { selectSeasonArt, selectTheme, useLookStore } from '@/store/lookStore';

/** Keeps <html> in step with the chosen theme, day or night, and today's festival. Used once, by the chat page. */
export function useLook() {
  const theme = useLookStore(selectTheme);
  const season = useLookStore(selectSeasonArt);
  const { mode, view, phase, start, refreshDay } = useLookStore();

  useLayoutEffect(() => {
    start();
    // A tab left open overnight should wake up to the new day.
    const wake = () => document.visibilityState === 'visible' && refreshDay();
    document.addEventListener('visibilitychange', wake);
    return () => {
      document.removeEventListener('visibilitychange', wake);
      // Other pages have their own colours.
      const root = document.documentElement;
      for (const key of ['dir', 'mode', 'view', 'phase']) delete root.dataset[key];
      for (const name of ['--accent', '--on-accent']) root.style.removeProperty(name);
    };
  }, [start, refreshDay]);

  useLayoutEffect(() => {
    const root = document.documentElement;
    Object.assign(root.dataset, { dir: theme.slug, mode, view, phase });
    root.classList.toggle('dark', mode === 'night');
    const colours = season?.colours?.[mode];
    for (const [name, value] of [['--accent', colours?.accent], ['--on-accent', colours?.onAccent]] as const) {
      if (value) root.style.setProperty(name, value);
      else root.style.removeProperty(name);
    }
    // The bars of a phone's browser take the colour of the page.
    const page = getComputedStyle(root).getPropertyValue('--page').trim();
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', `rgb(${page.split(' ').join(',')})`);
  }, [theme.slug, mode, view, phase, season]);

  useEffect(() => {
    let current = true;
    useLookStore.setState({ art: null });
    theme.load?.().then(
      (pack) => { if (current) useLookStore.setState({ art: pack.default }); },
      // Without the art the chat still works, in the theme's colours.
      (error) => console.error('[look] theme art did not load:', error),
    );
    return () => { current = false; };
  }, [theme]);
}
