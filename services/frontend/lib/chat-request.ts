export interface SendMessageOptions {
  content: string;
  temperature?: number;
  topK?: number;
  thinking?: boolean;
  forceSearch?: boolean;
}

/** Body for POST /api/conversations/:id/messages. Reply length is left out on
 *  purpose: chat-api owns those limits, and a value here would override them. */
export function buildSendMessageBody({ content, temperature, topK, thinking, forceSearch }: SendMessageOptions) {
  return {
    content,
    temperature,
    top_k: topK,
    thinking_mode: !!thinking,
    force_web_search: !!forceSearch,
  };
}
