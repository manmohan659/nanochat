#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
build_dir=$(mktemp -d)
trap 'rm -rf "$build_dir"' EXIT HUP INT TERM
"$root/services/frontend/node_modules/.bin/tsc" "$root/services/frontend/lib/session-request.ts" "$root/services/frontend/lib/auth-client.ts" "$root/services/frontend/lib/chat-request.ts" "$root/services/frontend/lib/local-time.ts" --target ES2022 --module commonjs --skipLibCheck --outDir "$build_dir"
node "$root/scripts/test_session_request.cjs" "$build_dir/session-request.js"
node "$root/scripts/test_logout_confirmation.cjs" "$build_dir/auth-client.js"
node "$root/scripts/test_chat_request.cjs" "$build_dir/chat-request.js"
node "$root/scripts/test_local_time.cjs" "$build_dir/local-time.js"
