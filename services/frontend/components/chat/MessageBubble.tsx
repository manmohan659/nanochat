'use client';

import { lazy, memo, Suspense, useMemo } from 'react';
import { RotateCcw } from 'lucide-react';

import CopyButton from './CopyButton';
import { ThinkStep, ToolRow } from './Steps';
import { useSmoothText } from '@/hooks/useSmoothText';
import { parseReply } from '@/lib/reply';
import type { Message, ReplyStats } from '@/types/chat';

const Markdown = lazy(() => import('./Markdown').catch(() => ({
  default: function OfflineReply({ text }: { text: string; typing: boolean }) {
    return <p className="whitespace-pre-wrap [overflow-wrap:anywhere]">{text}</p>;
  },
})));

function Timestamp({ at }: { at: number }) {
  const date = new Date(at);
  if (!Number.isFinite(at)) return null;
  return <time className="text-xs text-muted" dateTime={date.toISOString()} title={date.toLocaleString()}>
    {date.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })}
  </time>;
}

interface Props {
  message: Message;
  /** Given only on the last reply: ask for it again. */
  onRetry?: () => void;
}

const CUT_SHORT: Record<string, string> = {
  length: 'This reply reached the length limit. Ask samosaChaat to continue for the rest.',
  context: 'This chat is now as long as the model can read. Start a new chat for a fresh answer.',
  tool_loop: 'The model started to repeat itself, so the reply was ended here.',
};

function describeStats({ tokens, ms, model }: ReplyStats): string {
  // A search answer comes in one piece, which says nothing about its length
  const parts = tokens > 1 ? [`${tokens.toLocaleString()} tokens`] : [];
  if (ms > 0) parts.push(`${(ms / 1000).toFixed(1)} s`);
  if (model && model !== 'default') parts.push(model);
  return parts.join(' · ');
}

const retryButton = 'inline-flex h-8 items-center gap-1.5 rounded-lg px-2 text-sm text-muted transition-colors hover:bg-raised hover:text-fg';

function Reply({ message, onRetry }: Props) {
  const { shown, typing } = useSmoothText(message.content, message.status === 'streaming');
  const incomplete = message.status === 'stopped' || message.status === 'failed';
  const blocks = useMemo(() => parseReply(shown, typing, !typing && !incomplete), [shown, typing, incomplete]);
  const answer = blocks.flatMap((b) => (b.kind === 'text' ? [b.content.trim()] : [])).join('\n\n');
  // All of it at once, also while `shown` is still catching up, so that nothing appears and goes away again.
  const written = message.content.split('<|output_end|>').pop() ?? '';
  const cutShort = message.finishReason ? CUT_SHORT[message.finishReason] : undefined;

  return (
    <article aria-label="samosaChaat's reply" aria-busy={typing} className="reply group mb-8">
      <div className="markdown-body">
        {blocks.length === 0 && typing && <p className="shimmer w-fit">Warming up</p>}
        {blocks.map((block, i) => {
          if (block.kind === 'think') {
            return <ThinkStep key={i} content={block.content} running={!block.closed} ms={message.thinkingMs} />;
          }
          if (block.kind === 'tool') return <ToolRow key={i} step={block} reply={written} />;
          const plain = <p className="whitespace-pre-wrap [overflow-wrap:anywhere]">{block.content}</p>;
          return <Suspense key={i} fallback={plain}><Markdown text={block.content} typing={typing} /></Suspense>;
        })}
      </div>

      {!typing && (
        <>
          {(cutShort || incomplete) && (
            <p role="status" className="mt-4 rounded-xl border border-line bg-panel px-4 py-3 text-sm text-muted">
              {cutShort ?? (message.status === 'stopped' ? 'You stopped this reply. It will not be kept.' : message.error)}
            </p>
          )}
          <div className="-ml-2 mt-2 flex flex-wrap items-center gap-1">
            <Timestamp at={message.createdAt} />
            {answer && <CopyButton text={answer} label="Copy reply" />}
            {onRetry && (
              <button type="button" onClick={onRetry} className={retryButton}>
                <RotateCcw size={15} />
                {incomplete ? 'Try again' : 'Regenerate'}
              </button>
            )}
            {message.stats && message.stats.tokens > 0 && (
              <span className="px-2 text-xs tabular-nums text-muted max-sm:hidden">{describeStats(message.stats)}</span>
            )}
          </div>
        </>
      )}
    </article>
  );
}

export default memo(function MessageBubble(props: Props) {
  if (props.message.role !== 'user') return <Reply {...props} />;
  return (
    <div className="user mb-8 flex flex-col items-end gap-1">
      <p className="max-w-[85%] whitespace-pre-wrap rounded-3xl bg-raised px-5 py-2.5 leading-7 text-fg [overflow-wrap:anywhere] md:max-w-[75%]">
        {props.message.content}
      </p>
      <Timestamp at={props.message.createdAt} />
    </div>
  );
});
