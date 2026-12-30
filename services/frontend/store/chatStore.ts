'use client';

import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';
import { authGeneration, authHeaders, onSessionClear } from '@/lib/auth-client';
import type { Conversation, Message } from '@/types/chat';

import { calendarBounds, instant } from '@/lib/local-time';

const uid = () => crypto.randomUUID();
const now = () => Date.now();

/* ------------------------------------------------------------------ */
/*  State shape                                                       */
/* ------------------------------------------------------------------ */

interface ChatState {
  /* data */
  conversations: Conversation[];
  currentConversationId: string | null;

  /* settings (persisted in localStorage) */
  temperature: number;
  topK: number;
  sidebarOpen: boolean;

  /* setting mutators */
  setTemperature: (t: number) => void;
  setTopK: (k: number) => void;
  toggleSidebar: () => void;

  /* API-backed actions */
  fetchConversations: () => Promise<void>;
  fetchMessages: (conversationId: string) => Promise<void>;
  createConversation: () => string;
  deleteConversation: (id: string) => Promise<boolean>;
  /** Pass null to show the empty new-chat screen. */
  selectConversation: (id: string | null) => void;

  /* local-only helpers (optimistic UI) */
  appendMessage: (conversationId: string, message: Omit<Message, 'id' | 'createdAt'>) => string;
  updateMessage: (conversationId: string, messageId: string, patch: Partial<Message>) => void;
}

/* ------------------------------------------------------------------ */
/*  Store                                                             */
/* ------------------------------------------------------------------ */

/* Calmer than 0.8, which made about three in four replies of the model go wrong. */
const DEFAULT_TEMPERATURE = 0.4;

export const useChatStore = create<ChatState>()(
  persist(
    (set, get) => ({
      conversations: [],
      currentConversationId: null,
      temperature: DEFAULT_TEMPERATURE,
      topK: 50,
      sidebarOpen: true,

      setTemperature: (t) => set({ temperature: t }),
      setTopK: (k) => set({ topK: k }),
      toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),

      /* ---- API actions ---- */

      fetchConversations: async () => {
        const started = authGeneration();
        const initial = new Set(get().conversations.map(c => c.id));
        try {
          const res = await fetch('/api/conversations', {
            headers: { ...authHeaders(), 'Content-Type': 'application/json' },
          });
          if (!res.ok) return;
          const data = await res.json();
          if (started !== authGeneration()) return;
          const list: Conversation[] = (data.items ?? []).map(
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            (c: any) => ({
              id: c.id,
              title: c.title ?? 'New chat',
              messages: [],
              load: 'idle',
              createdAt: c.created_at ? instant(c.created_at) : now(),
              updatedAt: c.updated_at ? instant(c.updated_at) : now(),
            }),
          );
          // A slow list response can predate a new chat or a reply in progress.
          set((s) => {
            const known = new Map(s.conversations.map((c) => [c.id, c]));
            const fetched = new Set(list.map(c => c.id));
            const local = s.conversations.filter(c => !fetched.has(c.id) && !initial.has(c.id) && c.messages.length);
            return { conversations: [...local, ...list.filter(c => !initial.has(c.id) || known.has(c.id)).map(c => known.get(c.id) ?? c)] };
          });
        } catch (err) {
          console.error('[chatStore] fetchConversations error:', err);
        }
      },

      fetchMessages: async (conversationId) => {
        const started = authGeneration();
        const setLoad = (load: Conversation['load']) =>
          set((s) => ({
            conversations: s.conversations.map((c) => (c.id === conversationId ? { ...c, load } : c)),
          }));
        setLoad('loading');
        try {
          const res = await fetch(`/api/conversations/${conversationId}`, {
            headers: { ...authHeaders() },
          });
          if (!res.ok) { setLoad('failed'); return; }
          const data = await res.json();
          if (started !== authGeneration()) return;
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          const messages: Message[] = (data.messages ?? []).map((m: any) => ({
            id: m.id ?? uid(),
            role: m.role,
            content: m.content,
            createdAt: m.created_at ? instant(m.created_at) : now(),
            stats: m.token_count
              ? { tokens: m.token_count, ms: m.inference_time_ms ?? 0, model: m.model_tag ?? '' }
              : undefined,
          }));
          set((s) => ({
            conversations: s.conversations.map((c) =>
              c.id === conversationId ? { ...c, messages, load: 'ready' } : c,
            ),
          }));
        } catch (err) {
          console.error('[chatStore] fetchMessages error:', err);
          setLoad('failed');
        }
      },

      createConversation: () => {
        const id = crypto.randomUUID();
        const conv: Conversation = { id, title: 'New chat', messages: [], load: 'ready',
          createdAt: now(), updatedAt: now(), pendingCreation: true };
        set((s) => ({ conversations: [conv, ...s.conversations], currentConversationId: id }));
        return id;
      },

      deleteConversation: async (id) => {
        try {
          const res = await fetch(`/api/conversations/${id}`, {
            method: 'DELETE',
            headers: { ...authHeaders() },
          });
          if (!res.ok && res.status !== 404) return false;
        } catch (err) {
          console.error('[chatStore] deleteConversation error:', err);
          return false;
        }
        set((s) => ({
          conversations: s.conversations.filter((c) => c.id !== id),
          currentConversationId: s.currentConversationId === id ? null : s.currentConversationId,
        }));
        return true;
      },

      selectConversation: (id) => {
        set({ currentConversationId: id });
        const load = get().conversations.find((c) => c.id === id)?.load;
        if (id && (load === 'idle' || load === 'failed')) get().fetchMessages(id);
      },

      /* ---- local-only helpers (optimistic UI) ---- */

      appendMessage: (conversationId, message) => {
        const id = uid();
        set((s) => ({
          conversations: s.conversations.map((c) =>
            c.id === conversationId
              ? {
                  ...c,
                  messages: [...c.messages, { ...message, id, createdAt: now() }],
                  updatedAt: now(),
                  title:
                    c.title === 'New chat' && message.role === 'user'
                      ? message.content.slice(0, 48)
                      : c.title,
                }
              : c,
          ),
        }));
        return id;
      },

      updateMessage: (conversationId, messageId, patch) =>
        set((s) => ({
          conversations: s.conversations.map((c) =>
            c.id === conversationId
              ? {
                  ...c,
                  messages: c.messages.map((m) =>
                    m.id === messageId ? { ...m, ...patch } : m,
                  ),
                  updatedAt: now(),
                }
              : c,
          ),
        })),
    }),
    {
      name: 'samosachaat-settings',
      version: 1,
      migrate: (saved, version) => {
        const settings = saved as { temperature?: number };
        // 0.8 was the old default. Browsers saved it without anyone choosing it.
        return version < 1 && settings.temperature === 0.8
          ? { ...settings, temperature: DEFAULT_TEMPERATURE }
          : settings;
      },
      storage: createJSONStorage(() => {
        let last: string | null = null;
        return {
          getItem: (key) => localStorage.getItem(key),
          setItem: (key, value) => {
            if (last !== value) {
              try { localStorage.setItem(key, value); } catch { /* private mode */ }
              last = value;
            }
          },
          removeItem: (key) => localStorage.removeItem(key),
        };
      }),
      // Only persist user preferences — conversations live in the DB
      partialize: (s) => ({
        temperature: s.temperature,
        topK: s.topK,
        sidebarOpen: s.sidebarOpen,
      }),
    },
  ),
);

/* ------------------------------------------------------------------ */
/*  Grouping helper                                                   */
/* ------------------------------------------------------------------ */

export function groupConversations(conversations: Conversation[]) {
  const { today: startOfToday, yesterday: startOfYesterday, week: startOfWeek } = calendarBounds(new Date());

  const buckets: Record<string, Conversation[]> = {
    Today: [],
    Yesterday: [],
    'Last 7 days': [],
    Older: [],
  };

  for (const c of [...conversations].sort((a, b) => b.updatedAt - a.updatedAt)) {
    if (c.updatedAt >= startOfToday) buckets.Today.push(c);
    else if (c.updatedAt >= startOfYesterday) buckets.Yesterday.push(c);
    else if (c.updatedAt >= startOfWeek) buckets['Last 7 days'].push(c);
    else buckets.Older.push(c);
  }

  return buckets;
}

if (typeof window !== 'undefined') onSessionClear(() => {
  useChatStore.setState({ conversations: [], currentConversationId: null });
});
