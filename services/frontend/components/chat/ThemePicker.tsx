'use client';

import { useEffect, useRef } from 'react';
import { Check, X } from 'lucide-react';
import clsx from 'clsx';
import { THEMES } from '@/themes';
import { selectTheme, useLookStore } from '@/store/lookStore';

export default function ThemePicker({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const current = useLookStore(selectTheme);
  const { pick, festivals, setFestivals } = useLookStore();

  useEffect(() => {
    // The browser keeps the focus inside, closes on Escape and gives the focus back.
    if (!ref.current?.open) ref.current?.showModal();
  }, []);

  return (
    <dialog
      ref={ref}
      aria-labelledby="themes-title"
      onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && ref.current?.close()}
      className="m-auto max-h-[88dvh] w-[min(680px,calc(100vw-24px))] overflow-hidden rounded-2xl border border-line bg-page p-0 text-fg backdrop:bg-black/50"
    >
      <div className="flex max-h-[88dvh] flex-col">
        <div className="flex shrink-0 items-center justify-between pl-5 pr-2 pt-2">
          <h2 id="themes-title" className="text-xl [font-family:var(--display)]">Themes</h2>
          <button type="button" aria-label="Close" onClick={() => ref.current?.close()} className="flex h-11 w-11 items-center justify-center rounded-lg text-muted hover:text-fg">
            <X size={20} />
          </button>
        </div>
        <div className="nice-scrollbar grid min-h-0 grid-cols-2 gap-x-3 gap-y-4 overflow-y-auto px-5 pb-5 pt-2 sm:grid-cols-3">
          {THEMES.map((t) => {
            const on = t.slug === current.slug;
            return (
              <button key={t.slug} type="button" aria-pressed={on} title={t.line} onClick={() => pick(t.slug)} className="group text-left">
                <span className={clsx('relative block aspect-[4/3] overflow-hidden rounded-xl bg-raised outline outline-2 outline-offset-2', on ? 'outline-accent' : 'outline-transparent group-hover:outline-line')}>
                  {t.load && (
                    // eslint-disable-next-line @next/next/no-img-element -- already small, and the same for every screen
                    <img src={`/themes/${t.slug}/picture.webp`} alt="" loading="lazy" className="h-full w-full object-cover" />
                  )}
                  {on && <span className="absolute right-2 top-2 flex h-6 w-6 items-center justify-center rounded-full bg-page text-fg"><Check size={15} /></span>}
                </span>
                <span className="mt-2 block font-medium leading-6">{t.name}</span>
              </button>
            );
          })}
        </div>
        <label className="flex min-h-14 shrink-0 cursor-pointer items-center gap-3 border-t border-line px-5 py-3">
          <input type="checkbox" checked={festivals} onChange={(e) => setFestivals(e.target.checked)} className="h-5 w-5 shrink-0 accent-[rgb(var(--accent))]" />
          <span>
            Celebrate festivals and crafts
            <span className="block text-sm text-muted">See facts and sources for Indian festivals and each month’s featured craft.</span>
          </span>
        </label>
      </div>
    </dialog>
  );
}
