'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ArrowDown, Menu, Moon, SquarePen, Sun } from 'lucide-react';
import MessageBubble from './MessageBubble';
import Suggestions from './Suggestions';
import ChatInput from './ChatInput';
import Season from './Season';
import { Stage } from './Art';
import { useChatStore } from '@/store/chatStore';
import { selectMoment, selectTheme, useLookStore } from '@/store/lookStore';
import { useAuth } from '@/hooks/useAuth';
import { useGlide } from '@/hooks/useGlide';
import { stopReply, useReply, type ReplyOptions } from '@/hooks/useReply';
import { parseSlashCommand } from '@/lib/slashCommands';
import { replyPhase } from '@/lib/reply';
import clsx from 'clsx';
import type { Message } from '@/types/chat';

const NO_MESSAGES: Message[] = [];
const NEAR_BOTTOM = 80;
const barButton = 'ib flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-muted hover:text-fg';

export default function ChatWindow() {
  const { user } = useAuth();
  const {
    conversations,
    currentConversationId,
    toggleSidebar,
    createConversation,
    selectConversation,
    fetchMessages,
    setTemperature,
    setTopK,
  } = useChatStore();
  const { send, regenerate } = useReply();

  const [draft, setDraft] = useState('');
  const [notice, setNotice] = useState('');
  const [starting, setStarting] = useState(false);
  const [thinking, setThinking] = useState(false);
  const [search, setSearch] = useState(false);

  const active = useMemo(
    () => conversations.find((c) => c.id === currentConversationId) ?? null,
    [conversations, currentConversationId],
  );
  const messages = active?.messages ?? NO_MESSAGES;
  const last = messages[messages.length - 1];
  const isStreaming = last?.status === 'streaming';
  const isNew = !active || (active.load === 'ready' && messages.length === 0);

  /* ---- the theme's art follows what the chat is doing ---- */
  const theme = useLookStore(selectTheme);
  const moment = useLookStore(selectMoment);
  const { mode, setMode } = useLookStore();
  const view = isNew ? 'home' : 'chat';
  const phase = isStreaming ? replyPhase(last.content) : 'idle';
  useEffect(() => useLookStore.setState({ view, phase }), [view, phase]);
  const composerRef = useGlide<HTMLDivElement>(view);

  /* ---- scrolling: follow the reply, unless the reader has scrolled up ---- */
  const scrollRef = useRef<HTMLDivElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  const following = useRef(true);
  const [away, setAway] = useState(false);

  const jumpToEnd = useCallback(() => {
    following.current = true;
    setAway(false);
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, []);

  useEffect(() => {
    const el = scrollRef.current;
    const content = contentRef.current;
    if (!el || !content) return;
    jumpToEnd();
    let lastTop = el.scrollTop;
    const onScroll = () => {
      const near = el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM;
      if (near) following.current = true;
      else if (el.scrollTop < lastTop) following.current = false;
      lastTop = el.scrollTop;
      setAway(!near && !following.current);
    };
    const observer = new ResizeObserver(() => {
      if (following.current) el.scrollTop = el.scrollHeight;
    });
    observer.observe(content);
    observer.observe(el);
    el.addEventListener('scroll', onScroll, { passive: true });
    return () => {
      observer.disconnect();
      el.removeEventListener('scroll', onScroll);
    };
  }, [currentConversationId, isNew, jumpToEnd]);

  /* ---- sending ---- */
  const submit = useCallback(
    async (raw: string, options: ReplyOptions) => {
      const text = raw.trim();
      if (!text) return;

      const { temperature, topK } = useChatStore.getState();
      const slash = parseSlashCommand(text, { temperature, topK });
      if (slash.handled) {
        setDraft('');
        if (slash.setTemperature !== undefined) setTemperature(slash.setTemperature);
        if (slash.setTopK !== undefined) setTopK(slash.setTopK);
        if (slash.clear) selectConversation(null);
        setNotice(slash.consoleMessage ?? '');
        return;
      }

      setNotice('');
      let id = useChatStore.getState().currentConversationId;
      if (!id) {
        setStarting(true);
        id = await createConversation();
        setStarting(false);
        if (!id) {
          setDraft(text);
          setNotice('A new chat could not be started. Your message is still in the box, so you can try again.');
          return;
        }
      }
      setDraft('');
      jumpToEnd();
      void send(id, text, options);
    },
    [createConversation, jumpToEnd, selectConversation, send, setTemperature, setTopK],
  );

  const retry = useCallback(() => {
    if (!active || !last) return;
    const options = { thinking, search };
    // A stopped or failed reply was never saved, so asking the server to regenerate
    // would delete the reply before it. Send the question again instead.
    if (last.status === 'stopped' || last.status === 'failed') {
      const question = [...messages].reverse().find((m) => m.role === 'user');
      if (question) void submit(question.content, options);
    } else {
      void regenerate(active.id, last.id, options);
    }
  }, [active, last, messages, regenerate, search, submit, thinking]);

  const composer = (
    <div ref={composerRef}>
      {notice && (
        <p role="status" className="mb-3 whitespace-pre-wrap rounded-xl border border-line bg-panel px-4 py-3 text-sm text-muted">
          {notice}
        </p>
      )}
      <ChatInput
        value={draft}
        onChange={setDraft}
        onSubmit={() => submit(draft, { thinking, search })}
        onStop={() => active && stopReply(active.id)}
        isStreaming={isStreaming}
        disabled={starting || active?.load === 'loading'}
        thinking={thinking}
        onToggleThinking={() => setThinking((v) => !v)}
        search={search}
        onToggleSearch={() => setSearch((v) => !v)}
        focusKey={currentConversationId}
      />
    </div>
  );

  const firstName = user?.name && !user.name.includes('@') ? user.name.split(' ')[0] : '';

  // A month lasts too long to take the theme's own words away.
  const greeting = moment?.kind === 'festival' ? moment.greeting : theme.greeting;
  const season = <Season place={isNew ? 'home' : 'bar'} onAsk={(m) => submit(m.ask, { thinking, search })} />;

  return (
    <section className="main relative flex min-w-0 flex-1 flex-col bg-page text-fg">
      <Stage chat={currentConversationId ?? ''} />
      <header className="top flex h-14 shrink-0 items-center gap-1 px-2">
        <button type="button" onClick={toggleSidebar} aria-label="Open sidebar" className={clsx(barButton, 'menu2 md:hidden')}>
          <Menu size={20} />
        </button>
        <span className="min-w-0 flex-1 truncate px-1 font-medium"><span className="md:hidden">{!isNew && active?.title}</span></span>
        {!isNew && season}
        <button type="button" onClick={() => setMode(mode === 'night' ? 'day' : 'night')} aria-label={mode === 'night' ? 'Switch to day' : 'Switch to night'} className={barButton}>
          {mode === 'night' ? <Sun size={19} /> : <Moon size={19} />}
        </button>
        <button type="button" onClick={() => selectConversation(null)} aria-label="New chat" className={clsx(barButton, 'md:hidden')}>
          <SquarePen size={19} />
        </button>
      </header>

      {isNew ? (
        <div className="scroll-y nice-scrollbar flex-1 overflow-y-auto">
          <div className="home">
            <h1 className="rise">{firstName && moment?.kind === 'festival' ? `${greeting}, ${firstName}` : greeting}</h1>
            {season}
            {composer}
            <Suggestions onPick={(prompt, options) => submit(prompt, { thinking, search, ...options })} />
          </div>
        </div>
      ) : (
        <>
          <div ref={scrollRef} className="scroll-y nice-scrollbar flex-1 overflow-y-auto px-4 [overflow-anchor:none]">
            <div ref={contentRef} className="mx-auto max-w-3xl pb-4 pt-6 md:pt-4">
              {active?.load === 'loading' && <p className="shimmer w-fit">Opening the chat</p>}
              {active?.load === 'failed' && (
                <p className="text-muted">
                  This chat could not be loaded.{' '}
                  <button type="button" onClick={() => fetchMessages(active.id)} className="text-fg underline underline-offset-4">Try again</button>
                </p>
              )}
              {messages.map((m) => (
                <MessageBubble
                  key={m.id}
                  message={m}
                  onRetry={m === last && m.role === 'assistant' && !isStreaming ? retry : undefined}
                />
              ))}
            </div>
          </div>
          <div className="dock px-4 pb-[calc(0.5rem+env(safe-area-inset-bottom))]">
            {away && (
              <button
                type="button"
                onClick={jumpToEnd}
                aria-label="Jump to the latest message"
                className="absolute -top-12 left-1/2 flex h-9 w-9 -translate-x-1/2 items-center justify-center rounded-full border border-line bg-raised text-fg shadow-lg"
              >
                <ArrowDown size={17} />
              </button>
            )}
            <div className="mx-auto max-w-3xl">
              {composer}
              <p className="mt-2 text-center text-xs text-muted">
                samosaChaat is a small open model and can be wrong. Type /help for commands.
              </p>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
