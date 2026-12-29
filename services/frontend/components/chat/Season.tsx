'use client';

import { useRef } from 'react';
import { ExternalLink, X } from 'lucide-react';
import { Drawing } from './Art';
import { useGlide } from '@/hooks/useGlide';
import { selectMoment, useLookStore } from '@/store/lookStore';
import type { Moment } from '@/lib/season';

/** Today's festival: a name to tap beside a small drawing. It stands on the message box of a new chat,
 *  and moves to the top bar once the chat begins. */
export default function Season({ place, busy, onAsk }: { place: 'home' | 'bar'; busy: boolean; onAsk: (moment: Moment) => void }) {
  const moment = useLookStore(selectMoment);
  const art = useLookStore((s) => s.seasonArt);
  const box = useRef<HTMLDialogElement>(null);
  const guest = useGlide<HTMLSpanElement>(place);

  const home = place === 'home';
  // The bar has room for the drawing only: a name there would push out the chat's title.
  if (!moment || (!home && !art)) return null;
  return (
    <div className={home ? 'season season-home' : 'season season-bar'}>
      <button type="button" aria-haspopup="dialog" aria-label={`${moment.name}, ${moment.region}. About it`} onClick={() => box.current?.showModal()} className="season-open">
        {home && <span className="season-name"><b>{moment.name}</b> <span>{moment.region}</span></span>}
        {art && <span ref={guest} className="season-guest"><Drawing svg={art.guest} /></span>}
      </button>
      <dialog ref={box} aria-labelledby="occasion-title" className="season-card"
        onClick={(e) => { if (e.target === e.currentTarget) box.current?.close(); }}>
        <div className="p-5">
          <button type="button" className="float-right grid h-11 w-11 place-items-center" aria-label="Close" onClick={() => box.current?.close()}><X size={18} /></button>
          <h2 id="occasion-title">{moment.name}</h2>
          <p className="text-sm text-muted">{moment.region}</p>
          <ul>
            {moment.facts.map((f) => (
              <li key={f.text}>
                {f.text}{' '}
                <a href={f.source} target="_blank" rel="noopener noreferrer nofollow" aria-label={`Source: ${new URL(f.source).hostname}`}><ExternalLink size={13} /></a>
              </li>
            ))}
          </ul>
          <button type="button" className="season-ask" disabled={busy} onClick={() => { box.current?.close(); onAsk(moment); }}>{moment.ask}</button>
        </div>
      </dialog>
    </div>
  );
}
