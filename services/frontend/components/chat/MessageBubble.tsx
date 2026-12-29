'use client';

import { memo, useMemo } from 'react';
import { RotateCcw } from 'lucide-react';
import Markdown from './Markdown';
import CopyButton from './CopyButton';
import { ThinkStep, ToolRow } from './Steps';
import { useSmoothText } from '@/hooks/useSmoothText';
import { parseReply } from '@/lib/reply';
import type { Message, ReplyStats } from '@/types/chat';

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
  const parts = [`${tokens.toLocaleString('en-US')} tokens`];
  if (ms > 0) parts.push(`${(ms / 1000).toFixed(1)} s`);
  if (model && model !== 'default') parts.push(model);
  return parts.join(' · ');
}

const retryButton = 'inline-flex h-8 items-center gap-1.5 rounded-lg px-2 text-sm text-muted transition-colors hover:bg-raised hover:text-fg';

function Reply({ message, onRetry }: Props) {
  const { shown, typing } = useSmoothText(message.content, message.status === 'streaming');
  const blocks = useMemo(() => parseReply(shown, typing), [shown, typing]);
  const answer = blocks.flatMap((b) => (b.kind === 'text' ? [b.content.trim()] : [])).join('\n\n');
  const cutShort = message.finishReason ? CUT_SHORT[message.finishReason] : undefined;
  const incomplete = message.status === 'stopped' || message.status === 'failed';

  return (
    <article aria-label="samosaChaat's reply" aria-busy={typing} className="reply group mb-8">
      <div className="markdown-body">
        {blocks.length === 0 && typing && <p className="shimmer w-fit">Warming up</p>}
        {blocks.map((block, i) => {
          if (block.kind === 'think') {
            return <ThinkStep key={i} content={block.content} running={!block.closed} ms={message.thinkingMs} />;
          }
          if (block.kind === 'tool') return <ToolRow key={i} step={block} />;
          return <Markdown key={i} text={block.content} typing={typing} />;
        })}
      </div>

      {!typing && (
        <>
          {(cutShort || incomplete) && (
            <p role="status" className="mt-4 rounded-xl border border-line bg-panel px-4 py-3 text-sm text-muted">
              {cutShort ?? (message.status === 'stopped' ? 'You stopped this reply. It will not be kept.' : message.error)}
            </p>
          )}
          <div className="-ml-2 mt-2 flex items-center gap-1">
            {answer && <CopyButton text={answer} label="Copy reply" />}
            {onRetry && (
              <button type="button" onClick={onRetry} className={retryButton}>
                <RotateCcw size={15} />
                {incomplete ? 'Try again' : 'Regenerate'}
              </button>
            )}
            {message.stats && message.stats.tokens > 0 && (
              <span className="px-2 text-xs tabular-nums text-muted">{describeStats(message.stats)}</span>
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
    <div className="user mb-8 flex justify-end">
      <p className="max-w-[85%] whitespace-pre-wrap rounded-3xl bg-raised px-5 py-2.5 leading-7 text-fg [overflow-wrap:anywhere] md:max-w-[75%]">
        {props.message.content}
      </p>
    </div>
  );
});
