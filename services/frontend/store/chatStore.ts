'use client';

import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import { authHeaders } from '@/lib/auth-client';
import type { Conversation, Message } from '@/types/chat';

const uid = () => Math.random().toString(36).slice(2, 10);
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
  createConversation: (title?: string) => Promise<string | null>;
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

export const useChatStore = create<ChatState>()(
  persist(
    (set, get) => ({
      conversations: [],
      currentConversationId: null,
      temperature: 0.8,
      topK: 50,
      sidebarOpen: true,

      setTemperature: (t) => set({ temperature: t }),
      setTopK: (k) => set({ topK: k }),
      toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),

      /* ---- API actions ---- */

      fetchConversations: async () => {
        try {
          const res = await fetch('/api/conversations', {
            headers: { ...authHeaders(), 'Content-Type': 'application/json' },
          });
          if (!res.ok) return;
          const data = await res.json();
          const list: Conversation[] = (data.items ?? []).map(
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            (c: any) => ({
              id: c.id,
              title: c.title ?? 'New chat',
              messages: [],
              load: 'idle',
              createdAt: c.created_at ? new Date(c.created_at).getTime() : now(),
              updatedAt: c.updated_at ? new Date(c.updated_at).getTime() : now(),
            }),
          );
          // Keep chats that are already open, so a reply being written is not lost.
          set((s) => ({
            conversations: list.map((c) => {
              const known = s.conversations.find((k) => k.id === c.id);
              return known ? { ...c, messages: known.messages, load: known.load } : c;
            }),
          }));
        } catch (err) {
          console.error('[chatStore] fetchConversations error:', err);
        }
      },

      fetchMessages: async (conversationId) => {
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
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          const messages: Message[] = (data.messages ?? []).map((m: any) => ({
            id: m.id ?? uid(),
            role: m.role,
            content: m.content,
            createdAt: m.created_at ? new Date(m.created_at).getTime() : now(),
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

      createConversation: async (title) => {
        try {
          const res = await fetch('/api/conversations', {
            method: 'POST',
            headers: { ...authHeaders(), 'Content-Type': 'application/json' },
            body: JSON.stringify({ title: title ?? 'New chat' }),
          });
          if (!res.ok) return null;
          const data = await res.json();
          const conv: Conversation = {
            id: data.id,
            title: data.title ?? title ?? 'New chat',
            messages: [],
            load: 'ready',
            createdAt: data.created_at ? new Date(data.created_at).getTime() : now(),
            updatedAt: data.updated_at ? new Date(data.updated_at).getTime() : now(),
          };
          set((s) => ({
            conversations: [conv, ...s.conversations],
            currentConversationId: conv.id,
          }));
          return conv.id;
        } catch (err) {
          console.error('[chatStore] createConversation error:', err);
          return null;
        }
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
/*  Grouping helper (unchanged)                                       */
/* ------------------------------------------------------------------ */

export function groupConversations(conversations: Conversation[]) {
  const day = 1000 * 60 * 60 * 24;
  const t = now();
  const startOfToday = new Date(t).setHours(0, 0, 0, 0);
  const startOfYesterday = startOfToday - day;
  const startOfWeek = startOfToday - day * 6;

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
