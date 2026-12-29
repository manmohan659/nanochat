export type Role = 'user' | 'assistant' | 'system';

export interface ReplyStats {
  tokens: number;
  ms: number;
  model: string;
}

export interface Message {
  id: string;
  role: Role;
  content: string;
  createdAt: number;
  /** Set only for replies written in this visit. Stopped and failed replies are not saved by the server. */
  status?: 'streaming' | 'done' | 'stopped' | 'failed';
  error?: string;
  /** Why the model ended, when the server says: stop, length, context or tool_loop. */
  finishReason?: string;
  thinkingMs?: number;
  stats?: ReplyStats;
}

export interface Conversation {
  pendingCreation?: boolean;
  id: string;
  title: string;
  messages: Message[];
  /** Whether the messages have been fetched. */
  load: 'idle' | 'loading' | 'ready' | 'failed';
  createdAt: number;
  updatedAt: number;
}
