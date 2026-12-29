import { NextRequest } from 'next/server';
import {
  authHeader,
  getSessionTraceId,
  getTraceId,
  logRouteError,
  textWithTrace,
  upstreamHeaders,
} from '@/lib/logger';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

const CHAT_API = process.env.CHAT_API_URL || 'http://chat-api:8002';
const MAX_BODY_BYTES = 4096; // sampling settings only

type RouteContext = { params: Promise<{ id: string }> };

export async function POST(req: NextRequest, { params }: RouteContext) {
  const { id } = await params;
  const traceId = getTraceId(req);
  const sessionTraceId = getSessionTraceId(req);
  if (!authHeader(req)) {
    return textWithTrace('Unauthorized', { status: 401 }, traceId, sessionTraceId);
  }
  const size = Number(req.headers.get('content-length') ?? NaN);
  if (!(size <= MAX_BODY_BYTES)) {
    return textWithTrace('Request too large', { status: 413 }, traceId, sessionTraceId);
  }

  try {
    const res = await fetch(`${CHAT_API}/api/conversations/${encodeURIComponent(id)}/regenerate`, {
      method: 'POST',
      headers: upstreamHeaders(req, traceId),
      body: await req.text(),
    });
    // Errors pass through too: chat-api writes the detail of a 429 for the reader.
    return new Response(res.body, {
      status: res.status,
      headers: {
        'Content-Type': res.headers.get('content-type') ?? 'text/plain',
        'Cache-Control': 'no-cache, no-transform',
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
