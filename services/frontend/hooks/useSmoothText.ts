'use client';

import { useEffect, useRef, useState } from 'react';
import { advanceReveal } from '@/lib/reply';

const FRAME_MS = 32;
const MIN_CHARS_PER_SECOND = 90;

/** Types text out at a steady pace, whatever size the network chunks are. It
 *  speeds up when it falls behind, so it stays within about half a second. */
export function useSmoothText(text: string, live: boolean): { shown: string; typing: boolean } {
  const [length, setLength] = useState(() => (live ? 0 : text.length));
  const [reducedMotion] = useState(
    () => typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  );
  const target = useRef(text);
  useEffect(() => {
    target.current = text;
  }, [text]);
  const typing = !reducedMotion && (live || length < text.length);

  useEffect(() => {
    if (!typing) return;
    let frame = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const elapsed = now - last;
      if (elapsed >= FRAME_MS) {
        last = now;
        setLength((current) => {
          const behind = target.current.length - current;
          if (behind <= 0) return current;
          const speed = Math.max(MIN_CHARS_PER_SECOND, behind * 3);
          return advanceReveal(target.current, current, Math.ceil((speed * elapsed) / 1000));
        });
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [typing]);

  return typing ? { shown: text.slice(0, length), typing } : { shown: text, typing: live };
}
