'use client';

import { CloudRain, Code2, CookingPot } from 'lucide-react';
import { Drawing } from './Art';
import { useLookStore } from '@/store/lookStore';
import type { ReplyOptions } from '@/hooks/useReply';

/** Themes draw one picture for each of these, in this order: a recipe, a comparison, code. */
const SUGGESTIONS: { icon: typeof Code2; prompt: string; options?: Partial<ReplyOptions> }[] = [
  { icon: CookingPot, prompt: 'Make masala chai for six people' },
  { icon: CloudRain, prompt: 'Compare the monsoon in Delhi and Mumbai in a table', options: { search: true } },
  { icon: Code2, prompt: 'Write Python that counts the words in a file' },
];

export default function Suggestions({ onPick }: { onPick: (prompt: string, options?: Partial<ReplyOptions>) => void }) {
  const art = useLookStore((s) => s.art);
  return (
    <div className="sugs">
      {SUGGESTIONS.map(({ icon: Icon, prompt, options }, i) => (
        // The text comes last: Thar measures it to keep its near dune clear of the words.
        <button key={prompt} type="button" onClick={() => onPick(prompt, options)} className="sug rise" style={{ animationDelay: `${120 + i * 70}ms` }}>
          {art ? <Drawing svg={art.icons[i]} /> : <span><Icon className="text-accent" /></span>}
          {prompt}
        </button>
      ))}
    </div>
  );
}
