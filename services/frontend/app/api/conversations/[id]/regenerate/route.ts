import { NextRequest } from 'next/server';
import {
  authHeader,
  getSessionTraceId,
  getTraceId,
  logRouteError,
  textWithTrace,
  upstreamHeaders,
} from '@/lib/logger';
import { boundedJSON } from '@/lib/request-guard';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

const CHAT_API = process.env.CHAT_API_URL || 'http://chat-api:8002';

type RouteContext = { params: Promise<{ id: string }> };

export async function POST(req: NextRequest, { params }: RouteContext) {
  const { id } = await params;
  const traceId = getTraceId(req);
  const sessionTraceId = getSessionTraceId(req);
  if (!authHeader(req)) {
    return textWithTrace('Unauthorized', { status: 401 }, traceId, sessionTraceId);
  }
  const body = await boundedJSON(req.body, 4096).catch(() => null); // sampling settings only
  if (!body) return textWithTrace('Invalid or oversized request', { status: 400 }, traceId, sessionTraceId);

  try {
    const res = await fetch(`${CHAT_API}/api/conversations/${encodeURIComponent(id)}/regenerate`, {
      method: 'POST',
      headers: upstreamHeaders(req, traceId),
      body: JSON.stringify(body),
      signal: req.signal,
    });
    // Errors pass through too: chat-api writes the detail of a 429 for the reader.
    return new Response(res.body, {
      status: res.status,
      headers: {
        'Content-Type': res.headers.get('content-type') ?? 'text/plain',
        'Cache-Control': 'no-cache, no-transform',
        'X-Accel-Buffering': 'no',
        'x-trace-id': res.headers.get('x-trace-id') || traceId,
        ...(sessionTraceId ? { 'x-session-trace-id': sessionTraceId } : {}),
      },
    });
  } catch (err) {
    logRouteError('conversation_regenerate_error', err, traceId, {
      conversation_id: id,
      session_trace_id: sessionTraceId,
    });
    return textWithTrace('Internal Server Error', { status: 500 }, traceId, sessionTraceId);
  }
}
