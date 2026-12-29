'use client';

import { useEffect, useLayoutEffect } from 'react';
import { loadSeasonArt } from '@/seasons';
import { selectMoment, selectTheme, useLookStore } from '@/store/lookStore';

/** Keeps <html> in step with the chosen theme, day or night, and today's festival. Used once, by the chat page. */
export function useLook() {
  const theme = useLookStore(selectTheme);
  const moment = useLookStore(selectMoment)?.id;
  const season = useLookStore((s) => s.seasonArt);
  const { started, mode, view, phase, start, refreshDay } = useLookStore();

  useLayoutEffect(() => {
    const themeColor = document.querySelector('meta[name="theme-color"]');
    const previousColor = themeColor?.getAttribute('content');
    start();
    // A tab left open overnight should wake up to the new day.
    const wake = () => document.visibilityState === 'visible' && refreshDay();
    const timer = window.setInterval(wake, 60_000);
    document.addEventListener('visibilitychange', wake);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', wake);
      // Other pages have their own colours.
      if (themeColor && previousColor) themeColor.setAttribute('content', previousColor);
      const root = document.documentElement;
      for (const key of ['dir', 'mode', 'view', 'phase']) delete root.dataset[key];
      for (const name of ['--accent', '--on-accent']) root.style.removeProperty(name);
    };
  }, [start, refreshDay]);

  useLayoutEffect(() => {
    if (!started) return;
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
  }, [started, theme.slug, mode, view, phase, season]);

  useEffect(() => {
    // Wait for the reader's saved choice. Plain should never request a pack.
    if (!started) return;
    let current = true;
    useLookStore.setState({ art: null });
    theme.load?.().then(
      (pack) => { if (current) useLookStore.setState({ art: pack.default }); },
      // Without the art the chat still works, in the theme's colours.
      (error) => console.error('[look] theme art did not load:', error),
    );
    return () => { current = false; };
  }, [started, theme]);

  useEffect(() => {
    let current = true;
    useLookStore.setState({ seasonArt: null });
    if (moment) {
      loadSeasonArt(moment).then(
        (seasonArt) => { if (current) useLookStore.setState({ seasonArt }); },
        (error) => console.error('[look] festival art did not load:', error),
      );
    }
    return () => { current = false; };
  }, [moment]);
}
