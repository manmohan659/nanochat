'use client';

import { useLayoutEffect, useRef } from 'react';
import mount, { STILL } from './walk.js';

/** Starts the picture, and starts it again when a phone is turned. It renders nothing people see. */
export default function Walk() {
  const here = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    const host = here.current!.closest<HTMLElement>('.karavan')!;
    const still = matchMedia(STILL);
    let stop = () => {};
    const start = () => {
      stop();
      // Arriving from another page in the app, the inline script has not run.
      host.classList.add('js');
      host.classList.toggle('move', !still.matches);
      host.querySelectorAll<HTMLElement>('.world, .sun, .sky, .noon, .canopy, .head, .far, .near, .moon, .stars, .veil, .note, .night').forEach((e) => e.removeAttribute('style'));
      host.querySelectorAll('.gone').forEach((e) => e.classList.remove('gone'));
      stop = mount(host);
    };
    start();
    still.addEventListener('change', start);
    return () => { still.removeEventListener('change', start); stop(); };
  }, []);
  return <span ref={here} hidden />;
}
