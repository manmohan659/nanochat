#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
build_dir=$(mktemp -d)
trap 'rm -rf "$build_dir"' EXIT HUP INT TERM
"$root/services/frontend/node_modules/.bin/tsc" "$root/services/frontend/lib/season.ts" "$root/services/frontend/lib/reply.ts" --target ES2022 --module commonjs --strict --skipLibCheck --types node --typeRoots "$root/services/frontend/node_modules/@types" --outDir "$build_dir"
node --no-warnings "$root/scripts/test_looks.cjs" "$build_dir"
