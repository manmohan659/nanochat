# Abuse protection

What limits the cost and damage of abusive traffic, and how to operate it.

| Layer | Protection | Setting |
| --- | --- | --- |
| GPU endpoint | Modal proxy auth: requests without the token get a 401 | `MODAL_PROXY_KEY`, `MODAL_PROXY_SECRET` on the service that calls Modal |
| GPU endpoint | At most 2 GPU containers | `max_containers` in `modal/serve.py` |
| chat-api | Messages per user: 10 a minute, 200 a day | `USAGE_MESSAGES_PER_MINUTE`, `USAGE_MESSAGES_PER_DAY` |
| chat-api | Messages from all users: 1,000 a day | `USAGE_MESSAGES_PER_DAY_TOTAL` |
| chat-api | Messages with web search switched on: 50 a day per user | `USAGE_FORCED_SEARCHES_PER_DAY` |
| chat-api | Replies in progress: 2 per user and replica | `USAGE_CONCURRENT_REPLIES` |
| chat-api | New conversations: 30 a minute per user | `USAGE_NEW_CONVERSATIONS_PER_MINUTE` |
| chat-api, frontend | Request bodies over 128 KB are refused | `MAX_REQUEST_BODY_BYTES` (chat-api) |
| auth | Sign-in and session limits are counted per visitor address | `CLIENT_IP_HEADER` |
| Tools | The search and arithmetic detector reads at most 1,000 characters; web results cannot imitate tool or thinking markers | none |
| Tools | `open_page` opens only search results and links the user sent, and Tavily fetches the page, not our server ([browsing.md](browsing.md)) | none |
| Browser | Pages load scripts, images and data only from our own origin (and avatars from Google and GitHub) | `next.config.mjs` |

A limit of `0` blocks the action. `USAGE_MESSAGES_PER_DAY_TOTAL=0` stops all replies.
Daily limits reset at midnight UTC. Deleting a conversation does not give messages back.

`CLIENT_IP_HEADER` must name a header that our own proxy overwrites or appends to:
`x-real-ip` behind Railway (the default there) and nginx, `x-forwarded-for` behind the
ALB. When it is unset elsewhere, everyone behind the proxy shares one limit. Check it
again after putting another proxy, such as Cloudflare, in front.

These limits do not absorb a flood of traffic. That takes a service in front of the app,
such as Cloudflare or Railway's own firewall.

## Rollout

The order matters. If Modal is deployed first, chat gets a 401 until the services send
the token.

1. Create a token: `modal workspace proxy-tokens create --name samosachaat`.
2. Set `MODAL_PROXY_KEY` and `MODAL_PROXY_SECRET` on the service that calls Modal: the
   one with `UPSTREAM_GENERATE_URL` (inference), or chat-api if its
   `INFERENCE_SERVICE_URL` is a `modal.run` address. For EKS, add them as GitHub secrets.
3. Deploy the services. Migration `006_usage_counters` runs before chat-api starts.
4. Send a chat message, then run `modal deploy modal/serve.py` and send another.
5. Check that the endpoint refuses a request without a token:
   `curl -s -o /dev/null -w '%{http_code}\n' -X POST "$UPSTREAM_GENERATE_URL"` prints `401`.

To roll back the endpoint, deploy the previous `modal/serve.py`. The counters table can
stay when the services are rolled back.
