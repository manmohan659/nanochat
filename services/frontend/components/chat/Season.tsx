'use client';

import { useEffect, useRef, useState } from 'react';
import { ExternalLink } from 'lucide-react';
import { Drawing } from './Art';
import { useGlide } from '@/hooks/useGlide';
import { selectMoment, selectSeasonArt, useLookStore } from '@/store/lookStore';
import type { Moment } from '@/lib/season';

/** Today's festival: a name to tap beside a small drawing. It stands on the message box of a new chat,
 *  and moves to the top bar once the chat begins. */
export default function Season({ place, onAsk }: { place: 'home' | 'bar'; onAsk: (moment: Moment) => void }) {
  const moment = useLookStore(selectMoment);
  const art = useLookStore(selectSeasonArt);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const guest = useGlide<HTMLSpanElement>(place);

  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => {
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', away);
    document.addEventListener('keydown', away);
    return () => {
      document.removeEventListener('mousedown', away);
      document.removeEventListener('keydown', away);
    };
  }, [open]);

  if (!moment) return null;
  const home = place === 'home';
  return (
    <div ref={box} className={home ? 'season season-home' : 'season season-bar'}>
      <button type="button" aria-expanded={open} aria-label={`${moment.name}, ${moment.region}. About it`} onClick={() => setOpen(!open)} className="season-open">
        {home && <span className="season-name"><b>{moment.name}</b> <span>{moment.region}</span></span>}
        {art && <span ref={guest} className="season-guest"><Drawing svg={art.guest} /></span>}
        {!home && !art && <span className="season-name"><b>{moment.name}</b></span>}
      </button>
      {open && (
        <div className="season-card">
          <h2>{moment.name}</h2>
          <p className="text-sm text-muted">{moment.region}</p>
          <ul>
            {moment.facts.map((f) => (
              <li key={f.text}>
                {f.text}{' '}
                <a href={f.source} target="_blank" rel="noopener noreferrer nofollow" aria-label={`Source: ${new URL(f.source).hostname}`}><ExternalLink size={13} /></a>
              </li>
            ))}
          </ul>
          <button type="button" className="season-ask" onClick={() => { setOpen(false); onAsk(moment); }}>{moment.ask}</button>
        </div>
      )}
    </div>
  );
}
