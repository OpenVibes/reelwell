#!/bin/bash
# Copy Reelwell to a server over SSH, build, run pytest in the image, then (re)start it.
# Usage: server/deploy.sh [ssh-host]   (default: $REELWELL_HOST or "pc")
set -euo pipefail
cd "$(dirname "$0")/.."
HOST="${1:-${REELWELL_HOST:-pc}}"
DIR="${REELWELL_DIR:-Desktop/reelwell}"
rsync -az --delete --exclude .git --exclude .venv --exclude __pycache__ --exclude '*.egg-info' --exclude .pytest_cache \
  --exclude server/.env --exclude brand --exclude docs --exclude site --exclude .github --exclude android --exclude build ./ "$HOST:$DIR/"
ssh "$HOST" bash -s -- "$DIR" "${REELWELL_PORT:-8880}" <<'REMOTE'
set -euo pipefail
mkdir -p /tmp/reelwell-empty
cd ~/"$1/server"; PORT="$2"
docker compose build -q
if ! docker run --rm --network none --entrypoint python reelwell-api -m pytest -q -p no:cacheprovider /src/tests > /tmp/reelwell-tests.log 2>&1; then
  tail -15 /tmp/reelwell-tests.log; echo "Tests failed, not restarting. See /tmp/reelwell-tests.log on the server."; exit 1
fi
tail -2 /tmp/reelwell-tests.log
docker compose up -d 2>&1 | tail -1
want=$(docker image inspect -f '{{.Id}}' reelwell-api); got=$(docker inspect -f '{{.Image}}' reelwell-api-1)
[ "$want" = "$got" ] || { echo "The running container isn't the new build."; exit 1; }
for _ in $(seq 1 20); do
  h=$(curl -fsS -m 3 "http://127.0.0.1:$PORT/api/v1/health" 2>/dev/null || true)
  case "$h" in *reelwell*) echo "$h"; exit 0;; esac
  sleep 2
done
echo "Reelwell isn't answering on port $PORT (got: $h). See: docker logs reelwell-api-1"; exit 1
REMOTE
