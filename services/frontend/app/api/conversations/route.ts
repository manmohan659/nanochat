import { NextRequest } from 'next/server';
import { authHeader, getSessionTraceId, getTraceId, jsonWithTrace, logRouteError, upstreamHeaders } from '@/lib/logger';
import { boundedJSON } from '@/lib/request-guard';

export const runtime = 'nodejs';

const CHAT_API = process.env.CHAT_API_URL || 'http://chat-api:8002';

export async function GET(req: NextRequest) {
  const traceId = getTraceId(req);
  const sessionTraceId = getSessionTraceId(req);
  if (!authHeader(req)) return jsonWithTrace({ error: 'Unauthorized' }, { status: 401 }, traceId, sessionTraceId);

  try {
    const res = await fetch(`${CHAT_API}/api/conversations`, {
      headers: upstreamHeaders(req, traceId),
    });
    const data = await res.json();
    return jsonWithTrace(data, { status: res.status }, res.headers.get('x-trace-id') || traceId, sessionTraceId);
  } catch (err) {
    logRouteError('conversations_proxy_error', err, traceId, { session_trace_id: sessionTraceId });
    return jsonWithTrace({ conversations: [] }, {}, traceId, sessionTraceId);
  }
}

export async function POST(req: NextRequest) {
  const traceId = getTraceId(req);
  const sessionTraceId = getSessionTraceId(req);
  if (!authHeader(req)) return jsonWithTrace({ error: 'Unauthorized' }, { status: 401 }, traceId, sessionTraceId);

  const body = await boundedJSON(req.body).catch(() => null);
  if (!body) return jsonWithTrace({ error: 'Invalid or oversized request' }, { status: 400 }, traceId, sessionTraceId);
  try {
    const res = await fetch(`${CHAT_API}/api/conversations`, {
      method: 'POST',
      headers: upstreamHeaders(req, traceId),
      body: JSON.stringify(body),
    });
    const data = await res.json();
    return jsonWithTrace(data, { status: res.status }, res.headers.get('x-trace-id') || traceId, sessionTraceId);
  } catch (err) {
    logRouteError('conversation_create_error', err, traceId, { session_trace_id: sessionTraceId });
    return jsonWithTrace({ error: 'Failed to create conversation' }, { status: 500 }, traceId, sessionTraceId);
  }
}
