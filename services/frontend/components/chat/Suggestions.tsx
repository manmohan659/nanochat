'use client';

import { Brain, Calculator, Globe, Table2 } from 'lucide-react';
import type { ReplyOptions } from '@/hooks/useReply';

const SUGGESTIONS: { icon: typeof Brain; prompt: string; options?: Partial<ReplyOptions> }[] = [
  { icon: Globe, prompt: 'What are the latest space missions this month?', options: { search: true } },
  { icon: Table2, prompt: 'Compare chai, filter coffee and green tea in a table.' },
  { icon: Calculator, prompt: 'What is 2450 * 0.18?' },
  {
    icon: Brain,
    prompt: 'If a train covers 180 km in 2.5 hours, what is its average speed?',
    options: { thinking: true },
  },
];

export default function Suggestions({ onPick }: { onPick: (prompt: string, options?: Partial<ReplyOptions>) => void }) {
  return (
    <ul className="mt-5 flex flex-col">
      {SUGGESTIONS.map(({ icon: Icon, prompt, options }) => (
        <li key={prompt}>
          <button
            type="button"
            onClick={() => onPick(prompt, options)}
            className="flex w-full items-center gap-4 rounded-xl px-5 py-3 text-left text-muted transition-colors hover:bg-panel hover:text-fg"
          >
            <Icon size={18} className="shrink-0 text-accent" />
            {prompt}
          </button>
        </li>
      ))}
    </ul>
  );
}
