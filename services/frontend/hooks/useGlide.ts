'use client';

import { useLayoutEffect, useRef } from 'react';

/** Lets an element that is drawn in another place on the next screen travel there instead of jumping.
 *  Put the ref on the element; `where` names the place it is in now. */
export function useGlide<T extends HTMLElement>(where: string) {
  const ref = useRef<T>(null);
  const before = useRef<{ where: string; box: DOMRect } | null>(null);

  // Read while rendering: the old element is still on the page then, and is gone by the time effects run.
  if (before.current?.where !== where && ref.current) {
    before.current = { where, box: ref.current.getBoundingClientRect() };
  }

  useLayoutEffect(() => {
    const el = ref.current;
    const from = before.current?.box;
    before.current = { where, box: new DOMRect() };
    if (!el || !from?.width || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const to = el.getBoundingClientRect();
    if (!to.width) return;
    const move = el.animate(
      [
        { transform: `translate(${from.left - to.left}px, ${from.top - to.top}px)`, width: `${from.width}px` },
        { transform: 'none', width: `${to.width}px` },
      ],
      { duration: 700, easing: 'cubic-bezier(.22,.8,.2,1)' },
    );
    return () => move.cancel();
  }, [where]);

  return ref;
}
