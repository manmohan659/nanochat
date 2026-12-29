'use client';

import { useCallback } from 'react';
import { useChatStore } from '@/store/chatStore';
import { authHeaders } from '@/lib/auth-client';
import { buildSendMessageBody } from '@/lib/chat-request';

export interface ReplyOptions {
  thinking: boolean;
  search: boolean;
}

/** One running reply per conversation, so switching chats does not stop it. */
const running = new Map<string, AbortController>();

export function stopReply(conversationId: string) {
  running.get(conversationId)?.abort();
}

function describeHttpError(status: number): string {
  if (status === 401 || status === 403) return 'Your session has expired. Sign in again to continue.';
  if (status === 404) return 'This chat no longer exists.';
  if (status === 413 || status === 422) return 'That message is too long to send.';
  if (status === 429) return 'Too many messages in a short time. Wait a moment, then try again.';
  return 'samosaChaat could not be reached. Try again in a moment.';
}

export function useReply() {
  const { appendMessage, updateMessage } = useChatStore.getState();

  const run = useCallback(
    async (conversationId: string, path: string, content: string, options: ReplyOptions) => {
      const { temperature, topK } = useChatStore.getState();
      const id = appendMessage(conversationId, { role: 'assistant', content: '', status: 'streaming' });
      const update = (patch: Parameters<typeof updateMessage>[2]) => updateMessage(conversationId, id, patch);
      const controller = new AbortController();
      running.set(conversationId, controller);

      const started = performance.now();
      let text = '';
      let tokens = 0;
      let thinkingSince = 0;
      let thinkingMs: number | undefined;

      const trackThinking = () => {
        const open = text.lastIndexOf('<think>') > text.lastIndexOf('</think>');
        if (open && !thinkingSince) thinkingSince = performance.now();
        if (!open && thinkingSince) {
          thinkingMs = (thinkingMs ?? 0) + performance.now() - thinkingSince;
          thinkingSince = 0;
        }
      };
      const fail = (error: string) => update({ status: 'failed', error });

      try {
        const res = await fetch(`/api/conversations/${conversationId}/${path}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', ...authHeaders() },
          body: JSON.stringify(
            buildSendMessageBody({
              content,
              temperature,
              topK,
              thinking: options.thinking,
              forceSearch: options.search,
            }),
          ),
          signal: controller.signal,
        });
        if (!res.ok || !res.body) {
          const limited = res.status === 429 ? await res.json().catch(() => null) : null;
          return fail(typeof limited?.detail === 'string' ? limited.detail : describeHttpError(res.status));
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        while (true) {
          const { done, value } = await reader.read();
          if (done) return fail('The connection dropped before the reply was finished.');
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split('\n');
          buffer = lines.pop() ?? '';

          for (const line of lines) {
            if (!line.startsWith('data:')) continue;
            let data: { token?: unknown; done?: unknown; error?: unknown; finish_reason?: unknown };
            try {
              data = JSON.parse(line.slice(5));
            } catch {
              continue;
            }
            if (data.error) return fail('The model stopped with an error before finishing.');
            if (typeof data.token === 'string') {
              text += data.token;
              tokens += 1;
              trackThinking();
            }
            if (data.done) {
              if (!text.trim()) return fail('The model sent back an empty reply.');
              return update({
                content: text,
                status: 'done',
                thinkingMs,
                finishReason: typeof data.finish_reason === 'string' ? data.finish_reason : undefined,
                stats: { tokens, ms: performance.now() - started, model: '' },
              });
            }
          }
          update({ content: text, thinkingMs });
        }
      } catch (err) {
        if ((err as Error).name === 'AbortError') update({ status: 'stopped' });
        else {
          console.error('[chat] stream error:', err);
          fail('The connection dropped before the reply was finished.');
        }
      } finally {
        controller.abort(); // release the connection when we stopped reading early
        running.delete(conversationId);
      }
    },
    [appendMessage, updateMessage],
  );

  const send = useCallback(
    (conversationId: string, content: string, options: ReplyOptions) => {
      appendMessage(conversationId, { role: 'user', content });
      return run(conversationId, 'messages', content, options);
    },
    [appendMessage, run],
  );

  /** Only for a finished last reply: the server deletes the last reply it saved. */
  const regenerate = useCallback(
    (conversationId: string, messageId: string, options: ReplyOptions) => {
      useChatStore.setState((s) => ({
        conversations: s.conversations.map((c) =>
          c.id === conversationId ? { ...c, messages: c.messages.filter((m) => m.id !== messageId) } : c,
        ),
      }));
      return run(conversationId, 'regenerate', '', options);
    },
    [run],
  );

  return { send, regenerate };
}
