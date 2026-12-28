#!/usr/bin/env bash
# Builds the site against the mocked provider and starts both. Stop it with Ctrl+C.
#   bash e2e/mock/start.sh [site port] [provider port]
set -euo pipefail
cd "$(dirname "$0")/../.."
SITE=${1:-3010}
MOCK=${2:-4010}
export API_ORIGIN="http://127.0.0.1:$MOCK"
export NEXT_PUBLIC_SUPABASE_URL="http://127.0.0.1:$MOCK"
export NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=mock
export NEXT_PUBLIC_DEMO_EMAIL=reader@example.test
export NEXT_PUBLIC_DEMO_PASSWORD=long-enough
node node_modules/next/dist/bin/next build
node e2e/mock/server.mjs "$MOCK" &
trap 'kill %1' EXIT
node node_modules/next/dist/bin/next start -p "$SITE" -H 127.0.0.1
