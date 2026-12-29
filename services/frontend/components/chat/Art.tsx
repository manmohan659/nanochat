'use client';

import { memo, useEffect, useRef } from 'react';
import { useLookStore } from '@/store/lookStore';
import type { ChatState } from '@/themes/types';

/** Draws markup from a theme or festival pack. It comes from this repo, never from a user or the model. */
export const Drawing = memo(function Drawing({ svg, className }: { svg: string; className?: string }) {
  return <span aria-hidden="true" className={className} dangerouslySetInnerHTML={{ __html: svg }} />;
});

/** The picture behind the chat. */
export function Stage({ chat }: { chat: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const { art, view, phase, mode } = useLookStore();
  const live = useRef<ReturnType<NonNullable<NonNullable<typeof art>['mount']>> | null>(null);
  const before = useRef<ChatState>({ view, phase, mode, chat });

  useEffect(() => {
    const stage = ref.current;
    if (!stage || !art) return;
    // Each newly loaded scene starts on its home frame, including when the
    // reader switches packs after opening a conversation.
    before.current = { view: 'home', phase: 'idle', mode: useLookStore.getState().mode, chat: '' };
    const still = window.matchMedia('(prefers-reduced-motion: reduce)');
    try {
      stage.innerHTML = art.stage();
      live.current = art.mount?.({ app: document.documentElement, stage, reduced: () => still.matches }) ?? null;
    } catch (error) {
      console.error('[look] theme art stopped:', error);
    }
    return () => {
      live.current?.destroy?.();
      live.current = null;
      stage.innerHTML = '';
    };
  }, [art]);

  useEffect(() => {
    const now = { view, phase, mode, chat };
    live.current?.change?.(now, before.current);
    before.current = now;
  }, [art, view, phase, mode, chat]);

  return <div ref={ref} className="stage" aria-hidden="true" />;
}
