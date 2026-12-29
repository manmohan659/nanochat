# samosaChaat — Frontend Service

Next.js 14 (App Router) application that replaces the legacy `nanochat/ui.html`. It blends Sarvam.ai's clean split-screen layout with samosaChaat's warm desi personality — samosa and chai illustrations, lemon-mirchi toran, gold + cream palette.

## Pages

- `/` Landing — Devanagari + Great Vibes calligraphy, animated samosa (float), chai kettle (wobble + steam), toran (pendulum), ambient doodles, CTA.
- `/login` Sign-in — left: architectural/mandala motif with saffron-cream gradient; right: Google + GitHub OAuth, disabled email input.
- `/chat` Chat — collapsible 260px sidebar (grouped history, model selector, user avatar, logout), main area with empty state + suggestion chips, markdown rendering with code-copy, auto-expanding textarea, slash commands (`/temperature`, `/topk`, `/clear`, `/help`), SSE streaming with steam typing indicator.

## Tech

- Next.js 14 (App Router, standalone output)
- Tailwind CSS (theme tokens carried from `ui.html`)
- Zustand (persisted conversations/settings)
- NextAuth.js v5 (Google + GitHub)
- Framer Motion (hero transitions)
- Lucide React (icons)
- react-markdown + rehype-highlight (assistant rendering)

## Environment

Copy `.env.example` → `.env.local` and fill in:

| Var | Purpose |
| --- | --- |
| `NEXT_PUBLIC_APP_URL` | Public URL (defaults to `http://localhost:3000`) |
| `AUTH_SERVICE_URL` | Auth microservice (BFF only; reserved for future) |
| `CHAT_API_URL` | Upstream chat service. **If unset the frontend serves mock echo responses** — perfect for local dev. |
| `NEXTAUTH_SECRET` | `openssl rand -base64 32` |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Google OAuth (optional in dev) |
| `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET` | GitHub OAuth (optional in dev) |

Middleware protects `/chat/*` — unauthenticated users are redirected to `/login?callbackUrl=/chat`.

## Run locally

```bash
cd services/frontend
npm install
cp .env.example .env.local    # then edit
npm run dev
# → http://localhost:3000
```

Without any OAuth keys the `/login` buttons will show the NextAuth error page; the rest of the UI works via the mocked API routes.

## API routes (BFF pattern)

All client calls hit Next.js routes — the frontend never talks to the chat backend directly.

- `GET  /api/health` — service info + upstream config flags
- `GET  /api/conversations` — mocked conversation list
- `POST /api/chat/stream` — proxies to `CHAT_API_URL/chat/completions` if set, otherwise streams a mock echo. Emits SSE: `data: {"token": "...", "gpu": 0}\n\n` and terminates with `data: {"done": true}\n\n`.

## Docker

```bash
docker build -t samosachaat-frontend .
docker run --rm -p 3000:3000 \
  -e NEXTAUTH_SECRET=... \
  -e CHAT_API_URL=http://host.docker.internal:8000 \
  samosachaat-frontend
```

The image is based on `node:20-alpine`, uses Next.js `output: standalone`, and runs as a non-root user.

## Porting notes

All SVG assets (samosa, chai kettle, toran, steam, doodles, logo) are componentized under `components/svg/`. CSS keyframes (`pendulum`, `float`, `wobble`, `steamFloat`, `steamType`) moved into `tailwind.config.ts` — reference via the `animate-*` utilities. The original single-file UI lives at `nanochat/ui.html` for reference.

## How a reply is drawn

`lib/reply.ts` splits the model's text into thinking, tool steps and answer text. `lib/chart.ts`
reads charts and cards. Both are plain functions, tested by `npm run test:reply`.

- A markdown table with number columns gets a Chart tab. The model does nothing extra for this.
- A `chart` code block draws a bar, line or pie chart, and a `card` block draws a fact card. The
  format is one item per line, so a small model can write it. A block that cannot be read is
  shown as a table or as code.
- A `widget` block opens an interactive widget from `lib/widget.ts`: `projectile`, `toss`, `line`,
  `quadratic` or `interest`. The model names it and gives numbers. It never supplies code.
- Model text is untrusted. HTML is shown as text, only http(s) links work, and images become
  links, so that text from a web page cannot send a chat to another server through an image address.

## Festivals and months

`seasons/calendar.json` lists the festivals and the craft of each month: names, dates, facts and their sources. The app uses it to pick the season, and chat-api adds its facts to questions about a festival.

- Dates are in India time, and `end` is included. `main` is the main day when it is not the first one.
- `"provisional": true` marks a date that depends on the moon, or a year for which no official list was out yet.
- Never guess a date. Leave the year out until a source gives it, and check that the source is for India: calendars made for another country can be a day off.
- Add the next year's dates each December. Gangaur and Losar have none for 2028 yet.
- `npm run test:seasons` checks the file.
