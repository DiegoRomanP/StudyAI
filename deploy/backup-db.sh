#!/usr/bin/env bash
set -euo pipefail

HOST="${1:-}"
[ -n "$HOST" ] || { echo "Uso: $0 usuario@host" >&2; exit 1; }

PASS_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/studyai/backup.pass"
if [ ! -s "$PASS_FILE" ]; then
  umask 077
  mkdir -p "$(dirname "$PASS_FILE")"
  openssl rand -base64 32 > "$PASS_FILE"
  echo "Passphrase nueva en $PASS_FILE: guarda una copia, sin ella los respaldos no se pueden abrir" >&2
fi
chmod 600 "$PASS_FILE"

read -r -d '' REMOTE <<'REMOTE_SCRIPT' || true
set -euo pipefail
umask 077
IFS= read -r PASS
[ -n "$PASS" ]
for tool in docker gpg python3 crontab; do
  command -v "$tool" >/dev/null || { echo "Falta $tool en el servidor" >&2; exit 1; }
done

DIR="$HOME/studyai-backups"
mkdir -p "$DIR"
chmod 700 "$DIR"
job="17 3 * * * find '$DIR' -maxdepth 1 -type f -name 'studyai-*' -mmin +$((29 * 24 * 60)) -delete"
{ crontab -l 2>/dev/null | grep -vF "$DIR" || true; echo "$job"; } | crontab -

read -r -d '' DUMP <<'PY' || true
import os
from urllib.parse import parse_qs, unquote, urlsplit

path = os.environ.get("STUDYAI_ENV_FILE", "/opt/studyai/.env")
with open(path, encoding="utf-8") as env_file:
    values = [line.split("=", 1)[1].strip().strip("\"'") for line in env_file if line.startswith("DATABASE_URL=")]
if not values or not values[-1].startswith("postgresql"):
    raise SystemExit("DATABASE_URL de Postgres no encontrada en " + path)
userinfo, _, location = values[-1].split("://", 1)[1].rpartition("@")
user, _, password = userinfo.partition(":")
url = urlsplit("//" + location)
env = {
    "PGHOST": url.hostname or "",
    "PGPORT": str(url.port or 5432),
    "PGUSER": unquote(user),
    "PGPASSWORD": unquote(password),
    "PGDATABASE": unquote(url.path.lstrip("/")) or "postgres",
    "PGSSLMODE": parse_qs(url.query).get("sslmode", ["prefer"])[0],
}
args = ["docker", "run", "--rm"]
for name in env:
    args += ["-e", name]
args += [
    "postgres:17-alpine@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73",
    "pg_dump", "--format=custom", "--no-owner", "--no-privileges", "--strict-names",
    "--table=public.llm_credentials", "--table=public.credit_*",
]
os.execvpe("docker", args, {**os.environ, **env})
PY

out="$DIR/studyai-$(date -u +%Y%m%dT%H%M%SZ).dump.gpg"
trap 'rm -f "$out.part"' EXIT
gpg_run() { gpg --batch --quiet --pinentry-mode loopback --no-symkey-cache --passphrase-fd 3 "$@" 3< <(printf '%s\n' "$PASS"); }
python3 -c "$DUMP" | gpg_run --symmetric --cipher-algo AES256 > "$out.part"
bytes="$(gpg_run --decrypt "$out.part" | wc -c)"
[ "$bytes" -gt 0 ] || { echo "El respaldo esta vacio" >&2; exit 1; }
mv "$out.part" "$out"
echo "Respaldo cifrado: $out ($bytes bytes sin cifrar)"
REMOTE_SCRIPT

ssh "$HOST" "bash -c $(printf '%q' "$REMOTE")" < "$PASS_FILE"
