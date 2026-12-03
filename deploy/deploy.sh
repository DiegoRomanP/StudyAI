#!/usr/bin/env bash
set -euo pipefail

ALLOW_DIRTY=0
HOST=""
for arg in "$@"; do
  case "$arg" in
    --allow-dirty) ALLOW_DIRTY=1 ;;
    *) HOST="$arg" ;;
  esac
done
[ -n "$HOST" ] || { echo "Uso: $0 [--allow-dirty] usuario@host" >&2; exit 1; }

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ "$ALLOW_DIRTY" -ne 1 ] && [ -n "$(git -C "$ROOT" status --porcelain)" ]; then
  echo "Working tree sucio: haz commit o usa --allow-dirty" >&2
  exit 1
fi
echo "Desplegando rama $(git -C "$ROOT" rev-parse --abbrev-ref HEAD) @ $(git -C "$ROOT" rev-parse --short HEAD)"

rsync -az --delete \
  --exclude '.git' --exclude '.env' --exclude '.env.*' --exclude 'node_modules' \
  --exclude '/storage' --exclude '/backend/storage' --exclude '.venv' --exclude '__pycache__' --exclude 'dist' \
  --exclude '*.db*' --exclude '.claude' --exclude 'frontend' \
  --exclude '.agents' --exclude '.opencode' --exclude '.playwright-mcp' --exclude '.pytest_cache' \
  --exclude '.serena' --exclude '.codex' --exclude '.pi' --exclude '.superpowers' \
  --exclude 'plans' --exclude 'docs' --exclude 'scp' \
  "$ROOT/" "$HOST:/opt/studyai/"

ssh "$HOST" bash -s <<'REMOTE'
set -euo pipefail
cd /opt/studyai
DC="docker compose -p studyai -f deploy/docker-compose.yml"

if docker image inspect studyai-api:latest >/dev/null 2>&1; then
  docker tag studyai-api:latest studyai-api:rollback
fi

$DC build --pull

docker run --rm --env-file /opt/studyai/.env -e DEPLOYMENT_MODE=saas -e APP_ENV=production studyai-api:latest \
  python -c "from app.core.config import get_settings; get_settings()" \
  || { echo "Validacion de /opt/studyai/.env fallida; abortando antes de up -d" >&2; exit 1; }

$DC up -d

cid="$($DC ps -q api)"
status=""
for _ in $(seq 1 30); do
  status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid")"
  [ "$status" = "healthy" ] && { echo "api healthy"; exit 0; }
  sleep 2
done

echo "api no alcanzo healthy (estado: $status)" >&2
$DC logs --tail 100 api >&2
echo "Rollback: docker tag studyai-api:rollback studyai-api:latest && $DC up -d --no-build api" >&2
exit 1
REMOTE
