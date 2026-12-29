#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
build_dir=$(mktemp -d)
trap 'rm -rf "$build_dir"' EXIT HUP INT TERM
"$root/services/frontend/node_modules/.bin/tsc" "$root/services/frontend/lib/reply.ts" "$root/services/frontend/lib/chart.ts" "$root/services/frontend/lib/widget.ts" --target ES2022 --module commonjs --strict --skipLibCheck --types node --typeRoots "$root/services/frontend/node_modules/@types" --outDir "$build_dir"
node "$root/scripts/test_reply_rendering.cjs" "$build_dir"
