'use client';

import { CloudRain, Code2, CookingPot } from 'lucide-react';
import { Drawing } from './Art';
import { useLookStore } from '@/store/lookStore';
import type { ReplyOptions } from '@/hooks/useReply';

/** Themes draw one picture for each of these, in this order: a recipe, the weather, code.
 *  Only suggest what the model gets right every time: try it with modal/code_requests.json first. */
const SUGGESTIONS: { icon: typeof Code2; prompt: string; options?: Partial<ReplyOptions> }[] = [
  { icon: CookingPot, prompt: 'How do I make masala chai for six?', options: { search: true } },
  { icon: CloudRain, prompt: 'What is the weather in Mumbai today?' },
  { icon: Code2, prompt: 'Write Python that turns Celsius into Fahrenheit' },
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
