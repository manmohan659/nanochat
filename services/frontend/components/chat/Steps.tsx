'use client';

import { useMemo, useState } from 'react';
import { BookOpen, Brain, Calculator, ChevronDown, Globe, Wrench } from 'lucide-react';
import clsx from 'clsx';
import { Drawing } from './Art';
import { useLookStore } from '@/store/lookStore';
import type { Source, ToolStep } from '@/lib/reply';

function StepRow({ icon: Icon, tool, label, running, open, onToggle, children }: {
  icon: typeof Brain;
  /** Name of the tool, or nothing for thinking. Picks the theme's drawing. */
  tool?: string;
  label: string;
  running: boolean;
  open: boolean;
  onToggle: () => void;
  children: React.ReactNode;
}) {
  const art = useLookStore((s) => s.art);
  const drawing = useMemo(() => {
    if (!art) return null;
    if (!tool) return art.think();
    if (tool === 'web_search') return art.tool('search');
    return tool === 'calculator' ? art.tool(tool) : null;
  }, [art, tool]);
  return (
    <div className={clsx('step my-3 text-sm', running && 'run')}>
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="group flex min-h-11 max-w-full items-center gap-2 py-1 text-left text-muted transition-colors hover:text-fg"
      >
        {drawing ? <Drawing svg={drawing} className="g" /> : <Icon size={16} className="shrink-0" />}
        <span className={clsx('min-w-0 truncate', running && 'shimmer')}>{label}</span>
        <ChevronDown size={14} className={clsx('shrink-0 transition-transform', !open && '-rotate-90')} />
      </button>
      {open && <div className="ml-2 mt-1 border-l border-line pl-4">{children}</div>}
    </div>
  );
}

export function ThinkStep({ content, running, ms }: { content: string; running: boolean; ms?: number }) {
  // Open while the model thinks, folded away once it answers, unless the reader chose.
  const [choice, setChoice] = useState<boolean | null>(null);
  const open = choice ?? running;
  const seconds = ms ? Math.max(1, Math.round(ms / 1000)) : 0;
  const label = running ? 'Thinking' : seconds ? `Thought for ${seconds} second${seconds === 1 ? '' : 's'}` : 'Thinking steps';
  return (
    <StepRow icon={Brain} label={label} running={running} open={open} onToggle={() => setChoice(!open)}>
      <div className="whitespace-pre-wrap leading-6 text-muted [overflow-wrap:anywhere]">{content}</div>
    </StepRow>
  );
}

function SourceCard({ source }: { source: Source }) {
  return (
    <a
      href={source.url}
      target="_blank"
      rel="noopener noreferrer nofollow"
      className="flex w-56 shrink-0 flex-col gap-1 rounded-xl border border-line bg-panel p-3 text-sm no-underline transition-colors hover:bg-raised"
    >
      <span className="truncate text-xs text-muted">{source.host}</span>
      <span className="line-clamp-2 font-medium leading-5">{source.title}</span>
      {source.snippet && <span className="line-clamp-2 text-xs leading-5 text-muted">{source.snippet}</span>}
    </a>
  );
}

function Raw({ title, text }: { title: string; text: string }) {
  if (!text.trim()) return null;
  let pretty = text;
  try {
    pretty = JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    /* not JSON: show it as it came */
  }
  return (
    <div className="mb-3">
      <div className="mb-1 text-xs text-muted">{title}</div>
      <pre className="nice-scrollbar max-h-64 overflow-auto whitespace-pre-wrap rounded-lg bg-panel p-3 font-mono text-xs leading-5">{pretty}</pre>
    </div>
  );
}

const TOOL_WORDS: Record<string, { icon: typeof Brain; running: string; done: string; failed: string }> = {
  web_search: { icon: Globe, running: 'Searching the web', done: 'Searched the web', failed: 'Web search failed' },
  open_page: { icon: BookOpen, running: 'Reading a page', done: 'Read a page', failed: "Couldn't open a page" },
  calculator: { icon: Calculator, running: 'Calculating', done: 'Calculated', failed: 'Calculation failed' },
};

/** `reply` is the text after the step: a summary that it repeats is not shown twice. */
export function ToolRow({ step, reply }: { step: ToolStep; reply: string }) {
  const [open, setOpen] = useState(false);
  const words = TOOL_WORDS[step.name] ?? {
    icon: Wrench, running: `Using ${step.name}`, done: `Used ${step.name}`, failed: `${step.name} failed`,
  };
  const verb = step.status === 'interrupted' ? `${words.running} (not finished)` : words[step.status];
  const isCalculation = step.name === 'calculator' && step.status === 'done' && step.answer !== '';
  const label = isCalculation || !step.input ? verb : `${verb}: ${step.input}`;

  return (
    <>
      <StepRow icon={words.icon} tool={step.name} label={label} running={step.status === 'running'} open={open} onToggle={() => setOpen(!open)}>
        <Raw title="What the model asked for" text={step.rawCall} />
        <Raw title="What came back" text={step.rawResult} />
      </StepRow>
      {step.status === 'failed' && step.error && <p className="!mt-0 text-sm text-muted">{step.error}</p>}
      {isCalculation && (
        <div className="calc my-3 inline-flex max-w-full flex-wrap items-baseline gap-x-3 rounded-xl border border-line bg-panel px-4 py-3">
          <span className="font-mono text-sm text-muted">{step.input} =</span>
          <b className="text-xl font-semibold tabular-nums [font-family:var(--display)]">{step.answer}</b>
        </div>
      )}
      {step.name === 'web_search' && step.answer && !reply.includes(step.answer.trim().slice(0, 60)) && (
        <div className="my-3 rounded-xl border border-line bg-panel px-4 py-3 text-sm leading-6">
          <div className="mb-1 text-xs text-muted">Search summary</div>
          {step.answer}
        </div>
      )}
      {step.sources.length > 0 && (
        <div className="nice-scrollbar my-3 flex gap-3 overflow-x-auto pb-1">
          {step.sources.map((s, i) => <SourceCard key={i} source={s} />)}
        </div>
      )}
    </>
  );
}
