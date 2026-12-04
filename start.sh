#!/usr/bin/env bash
# Runs both Rivive processes in one container:
#   - the voice agent (answers phone and browser calls via LiveKit)
#   - the token server (serves the page and LiveKit tokens on $PORT)
# If either one exits, the container exits too, so the platform (Render,
# Docker restart policy) restarts the whole thing instead of leaving a
# half-working service that silently stops answering calls.
set -u

python rivive_agent.py start &
uvicorn web.server:app --host 0.0.0.0 --port "${PORT:-8000}" &

wait -n
status=$?
echo "A Rivive process exited (status $status); stopping the container." >&2
kill 0 2>/dev/null
exit "$status"
