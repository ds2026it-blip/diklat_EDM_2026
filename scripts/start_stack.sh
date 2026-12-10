#!/usr/bin/env bash
# Start (or confirm) the Day-1..4 local stack: Qdrant, Open WebUI, and the MCP server over HTTP.
# Safe to run repeatedly. Usage: scripts/start_stack.sh [role]      (role default: employee)
# The MCP server listens on the Docker bridge (172.17.0.1:8090) so Open WebUI in Docker can reach it.
# HTTP has NO authentication: every container on this machine gets the chosen role.
set -u
ROLE="${1:-employee}"
cd "$(dirname "$0")/.."
HOST=172.17.0.1; PORT=8090
LOG="${TMPDIR:-/tmp}/mcp_http_${ROLE}.log"

for c in qdrant-day1 open-webui; do
  docker start "$c" >/dev/null 2>&1 && echo "[ok] container $c running" || echo "[!!] container $c could not start"
done

if ss -ltn 2>/dev/null | grep -q "${HOST}:${PORT}\b"; then
  echo "[ok] MCP server already listening on ${HOST}:${PORT} (role is whatever it was started with)"
else
  MCP_USER_ROLE="$ROLE" nohup .venv/bin/python app/base_mcp_server.py --transport http --host "$HOST" --port "$PORT" >"$LOG" 2>&1 &
  echo "[ok] MCP server started as '$ROLE' (pid $!), log: $LOG; the engine needs about 15 s to load"
fi

# Layanan agent Day-4 (jembatan untuk Open WebUI Pipe). Butuh server MCP di atas; ia baru menyambung saat ada chat.
AHOST=172.17.0.1; APORT=8091
ALOG="${TMPDIR:-/tmp}/day4_agent_service.log"
if ss -ltn 2>/dev/null | grep -q "${AHOST}:${APORT}\b"; then
  echo "[ok] Day-4 agent service already listening on ${AHOST}:${APORT}"
else
  nohup .venv/bin/python app/day4_agent_service.py --host "$AHOST" --port "$APORT" >"$ALOG" 2>&1 &
  echo "[ok] Day-4 agent service started (pid $!), log: $ALOG"
fi

echo "Qdrant:     http://localhost:6333"
echo "Open WebUI: http://127.0.0.1:3000"
echo "MCP:        http://${HOST}:${PORT}/mcp (from Docker: http://host.docker.internal:${PORT}/mcp)"
echo "Day-4 Pipe: http://${AHOST}:${APORT}/chat (from Docker: http://host.docker.internal:${APORT}/chat)"
