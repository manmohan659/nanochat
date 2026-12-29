'use client';

import { useEffect, useRef } from 'react';
import { ArrowUp, Brain, Globe, Square } from 'lucide-react';
import clsx from 'clsx';

const MAX_LENGTH = 8000; // chat-api refuses longer messages

interface Props {
  value: string;
  onChange: (v: string) => void;
  onSubmit: () => void;
  onStop: () => void;
  isStreaming: boolean;
  disabled?: boolean;
  thinking: boolean;
  onToggleThinking: () => void;
  search: boolean;
  onToggleSearch: () => void;
  /** Changes when another chat opens, to put the cursor back in the box. */
  focusKey: string | null;
}

function ModeButton({ icon: Icon, label, hint, on, onClick }: {
  icon: typeof Brain; label: string; hint: string; on: boolean; onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={on}
      aria-label={label}
      title={hint}
      className={clsx(
        'inline-flex h-10 min-w-10 items-center justify-center gap-1.5 rounded-full px-2.5 text-sm transition-colors',
        on ? 'bg-accent/15 text-accent' : 'text-muted hover:bg-line/60 hover:text-fg',
      )}
    >
      <Icon size={18} />
      <span className="hidden sm:inline">{label}</span>
    </button>
  );
}

export default function ChatInput(props: Props) {
  const { value, onChange, onSubmit, onStop, isStreaming, disabled, focusKey } = props;
  const ref = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`;
  }, [value]);

  useEffect(() => {
    // On a phone, focusing would open the keyboard over the chat.
    if (window.matchMedia('(pointer: fine)').matches) ref.current?.focus();
  }, [focusKey]);

  const tooLong = value.length > MAX_LENGTH;
  const canSend = value.trim().length > 0 && !tooLong && !disabled && !isStreaming;

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (canSend) onSubmit();
    }
  };

  return (
    <div>
      <div className="flex items-end gap-1 rounded-[28px] border border-line bg-raised p-2 pl-5 transition-colors focus-within:border-muted/60">
        <textarea
          ref={ref}
          rows={1}
          aria-label="Message samosaChaat"
          placeholder="Ask samosaChaat"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          className="nice-scrollbar max-h-[220px] min-h-10 min-w-0 flex-1 resize-none bg-transparent py-2 text-base leading-6 text-fg placeholder:text-muted focus:outline-none"
        />
        <ModeButton
          icon={Globe} label="Search" on={props.search} onClick={props.onToggleSearch}
          hint={props.search ? 'Every message is searched on the web' : 'Search the web for every message'}
        />
        <ModeButton
          icon={Brain} label="Think" on={props.thinking} onClick={props.onToggleThinking}
          hint={props.thinking ? 'The model thinks before it answers' : 'Think before answering'}
        />
        {isStreaming ? (
          <button
            type="button"
            onClick={onStop}
            aria-label="Stop the reply"
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-fg text-page transition-opacity hover:opacity-85"
          >
            <Square size={13} fill="currentColor" />
          </button>
        ) : (
          <button
            type="button"
            onClick={onSubmit}
            disabled={!canSend}
            aria-label="Send message"
            className={clsx(
              'flex h-10 w-10 shrink-0 items-center justify-center rounded-full transition-colors',
              canSend ? 'bg-saffron text-black hover:bg-saffron-soft' : 'bg-line text-muted',
            )}
          >
            <ArrowUp size={19} strokeWidth={2.25} />
          </button>
        )}
      </div>
      {tooLong && (
        <p role="alert" className="mt-2 px-5 text-sm text-muted">
          {value.length.toLocaleString('en-US')} characters. The limit is {MAX_LENGTH.toLocaleString('en-US')}.
        </p>
      )}
    </div>
  );
}
