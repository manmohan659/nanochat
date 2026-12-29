// Longest chat message (8000 characters) with every character escaped, plus settings.
export const MAX_BODY_BYTES = 131072;

/** Read a JSON object without buffering more than `limit` bytes. Throws if it is larger or invalid. */
export async function boundedJSON(body: ReadableStream<Uint8Array> | null, limit = MAX_BODY_BYTES): Promise<Record<string, unknown>> {
  if (!body) throw new Error('Missing body');
  const reader = body.getReader(); const chunks: Uint8Array[] = []; let size = 0;
  try {
    while (true) { const item = await reader.read(); if (item.done) break; size += item.value.length; if (size > limit) { await reader.cancel(); throw new Error('Body too large'); } chunks.push(item.value); }
    const parsed = JSON.parse(Buffer.concat(chunks).toString('utf8'));
    if (parsed === null || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error('Expected object');
    return parsed;
  } finally { reader.releaseLock(); }
}

/**
 * The visitor's address as reported by our own proxy, or null if none is configured.
 * CLIENT_IP_HEADER must name a header that the proxy overwrites or appends to.
 */
export function clientAddress(headers: Headers): string | null {
  const name = process.env.CLIENT_IP_HEADER || (process.env.RAILWAY_PROJECT_ID ? 'x-real-ip' : '');
  if (!name) return null;
  return headers.get(name)?.split(',').pop()?.trim() || null;
}
