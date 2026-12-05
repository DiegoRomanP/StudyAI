# Despliegue en la VM (Lightsail, Docker + Caddy)

> Despliegue actual en VM. Destino serverless (~$0/mes) y apagado de Lightsail:
> [`docs/backend/despliegue/aws-lambda-zero-cost.md`](../docs/backend/despliegue/aws-lambda-zero-cost.md).

Pasos que se hacen **una sola vez** en la VM. Después, cada despliegue es `deploy/deploy.sh usuario@host` (o automático por CD, ver abajo).

1. **DNS** (Cloudflare): registro `A` `api` -> IP estática de la VM, en modo **DNS only** (nube gris).
   Con el proxy naranja Caddy no puede emitir el certificado. El frontend (`studyinflow.app`) va en Pages.
2. **Firewall de Lightsail**: abrir 22, 80 y 443.
3. **Docker**:
   ```bash
   curl -fsSL https://get.docker.com | sh
   sudo usermod -aG docker $USER   # volver a entrar por ssh
   sudo mkdir -p /opt/studyai && sudo chown $USER /opt/studyai
   ```
4. **`/opt/studyai/.env`** (permisos `chmod 600`; nunca está en el repo, `deploy.sh` no lo toca):
   ```bash
   DOMAIN=studyinflow.app
   DEPLOYMENT_MODE=saas
   APP_ENV=production
   SECRET_KEY=<aleatoria, mínimo 32 caracteres: openssl rand -hex 32>
   CORS_ORIGINS=https://studyinflow.app
   PUBLIC_APP_URL=https://studyinflow.app
   PUBLIC_API_URL=https://api.studyinflow.app
   DATABASE_URL=<Supabase session pooler, postgresql+psycopg://...>
   VECTOR_BACKEND=pgvector
   AUTH_MODE=supabase
   STORAGE_BACKEND=s3
   NEW_ACCOUNTS_PER_IP_PER_DAY=20     # máximo de altas nuevas por IP/día (0 desactiva el límite)
   GEMINI_API_KEY=<clave de pago; sin ella los créditos gratis quedan desactivados sin ningún error>
   SIGNUP_BONUS_CREDITS=10
   TASK_DISPATCHER=background
   FREE_MAX_DOCUMENTS_PER_USER=15
   FREE_MAX_ACTIVE_GOALS_PER_USER=10
   # SUPABASE_* y S3_* según backend/.env.example.
   ```
   Retirar si existen: `PAYMENT_GATEWAY`, `MP_*` y `SAAS_LLM_*`. En [AI Studio](https://aistudio.google.com) >
   **Spend**, fijar un «Monthly spend cap» de US$ 20 para el proyecto de `GEMINI_API_KEY`.
5. **Supabase** (panel de Authentication, fuera del código): proveedor Email con **Confirm email** activado
   (el backend da por verificado todo token no anónimo). **Advertencia — NO activar CAPTCHA / Cloudflare Turnstile todavía:**
   mantener CAPTCHA **desactivado** en el panel de Supabase hasta implementar soporte de Turnstile en el frontend en una fase posterior; activarlo antes rompería el registro, login y recuperación por correo. El antiabuso se apoya en «Confirm email», el bloqueo de dominios desechables, la clave por bandeja normalizada y `NEW_ACCOUNTS_PER_IP_PER_DAY` (por defecto `20`).
6. **Desplegar** desde tu máquina: `deploy/deploy.sh ubuntu@<ip-o-host>` (exige working tree limpio; `--allow-dirty` lo omite).
7. **Comprobar**: `curl https://api.studyinflow.app/health` devuelve `{"status":"ok"}`.

Notas: `deploy.sh` no sube `frontend/` (va por Cloudflare Pages). El contenedor ejecuta
`alembic upgrade head` al arrancar solo si `DEPLOYMENT_MODE=saas`. Ver
`docs/backend/despliegue/operacion.md`.

## Checklist antes de cada despliegue

- [ ] `APP_ENV=production` en el `.env` (el compose ya lo fija; cualquier valor que no sea
      `development`/`test`/`qa` cuenta como producción).
- [ ] `SECRET_KEY` propia de **≥ 32 caracteres** (no la de ejemplo). Cambiarla invalida las claves cifradas.
- [ ] Revisar el `.env` de producción contra `backend/.env.example`: el validador de arranque ahora corre en
      saas salvo con `APP_ENV` `development`/`test`/`qa` (antes solo con `APP_ENV=production` exacto) y el contenedor no arranca si falta algo
      (Supabase, S3, Postgres, `SECRET_KEY`, CORS, URLs `https`). El error lista todo lo que falta.
- [ ] Supabase: «Confirm email» activado; **CAPTCHA / Turnstile desactivado** hasta implementar soporte en el frontend (paso 5).
- [ ] CI en verde, incluido `audit` (`pip-audit` sobre `backend/requirements.lock` bloquea). Si cambiaste
      `requirements*.txt`, regenera el lock (comando en su cabecera y en `docs/backend/despliegue/operacion.md`).
- [ ] Tras desplegar: `curl https://api.studyinflow.app/health` y `docker compose logs api` sin errores.

## Publicar una versión (orden obligatorio)

Un push a `release/saas-launch` despliega solo: el backend al quedar `CI` en verde y el frontend por Cloudflare
Pages. El contenedor nuevo ejecuta las migraciones al arrancar. Por tanto, **antes** de cualquier push:

1. Respaldo desde tu máquina: `deploy/backup-db.sh ubuntu@<host>`.
2. En la VM, copiar `/opt/studyai/.env` (`cp -p /opt/studyai/.env ~/studyai.env.bak`) y editarlo (paso 4).
3. Push.
4. `curl https://api.studyinflow.app/health` y `curl https://api.studyinflow.app/config`: debe devolver
   `"free_credits_enabled": true` y `"signup_bonus_credits": 10`. `false` significa que falta `GEMINI_API_KEY`.
5. Solo con aprobación, en la VM desde `/opt/studyai`:
   `docker compose -f deploy/docker-compose.yml exec api python scripts/topup_signup_credits.py --dry-run`
   y, revisado el recuento, sin `--dry-run`.
6. Borrar `~/studyai.env.bak` cuando ya no haga falta revertir.

## Respaldo y restauración

`deploy/backup-db.sh usuario@host` se ejecuta en tu máquina (la VM necesita `docker`, `gpg`, `python3` y `cron`):

- Vuelca `llm_credentials` y `credit_*` con `pg_dump` 17 usando el `DATABASE_URL` de `/opt/studyai/.env`, cifra con
  `gpg` (AES256) y guarda `~/studyai-backups/studyai-<UTC>.dump.gpg` en la VM (`700`/`600`).
- La passphrase vive solo en `~/.config/studyai/backup.pass` (se genera si falta). Guarda otra copia: sin ella el
  respaldo no se abre.
- Instala en la VM un cron diario que borra los respaldos de más de 29 días (la Privacidad promete máximo 30).
- No incluye `users`: los saldos (`users.credit_balance`) se reconstruyen desde `credit_ledger`.

Restauración (modifica la BD: requiere aprobación). En tu máquina:

```bash
scp ubuntu@<host>:studyai-backups/<archivo>.dump.gpg .
umask 077
gpg --batch --pinentry-mode loopback --passphrase-file ~/.config/studyai/backup.pass \
  --decrypt <archivo>.dump.gpg > backup.dump
docker run --rm -i postgres:17-alpine pg_restore --data-only --table=llm_credentials -f - < backup.dump \
  | sed 's/^COPY public\.llm_credentials /COPY restore_llm_credentials /' > data.sql
{ echo 'BEGIN; CREATE TEMP TABLE restore_llm_credentials (LIKE public.llm_credentials) ON COMMIT DROP;'
  cat data.sql
  echo 'INSERT INTO public.llm_credentials SELECT * FROM restore_llm_credentials ON CONFLICT DO NOTHING; COMMIT;'
} > restore.sql
```

Ejecutar `restore.sql` con `psql -v ON_ERROR_STOP=1` contra la base y borrar `backup.dump`, `data.sql` y
`restore.sql`. Para `credit_ledger`, repetir cambiando el nombre de la tabla. Las filas de proveedores retirados
por `0005` solo las lee el código antiguo: restaurarlas únicamente tras un rollback (la versión nueva falla al
leerlas).

## CD automático y reversión

- `.github/workflows/deploy-backend.yml` despliega al terminar `CI` en verde sobre `release/saas-launch`, o a mano con
  `workflow_dispatch`. Requiere los secrets `VPS_HOST`, `VPS_USER`, `VPS_SSH_KEY` y `VPS_KNOWN_HOSTS`; los despliegues
  se serializan (`deploy-backend-production`).
- `deploy.sh` valida el `.env` con un contenedor efímero antes de `up -d`, espera 60 s a `healthy` y etiqueta la
  imagen previa como `studyai-api:rollback`. Reversión en la VM, desde `/opt/studyai`:
  ```bash
  docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.rollback.yml up -d --no-build api
  ```
  El override arranca la imagen anterior **sin** `alembic upgrade head` (no conoce las revisiones nuevas y no
  arrancaría) y fija `PAYMENT_GATEWAY=none`, que esa imagen exige.
- La reversión no deshace migraciones. Límites al volver desde `0006`: las credenciales que borró `0005` solo
  vuelven desde el respaldo, y el código antiguo falla (`LookupError`) al leer filas `XAI`.
- No relances `deploy.sh` antes de revertir: volvería a etiquetar como `rollback` la imagen que falla. Cualquier
  `up` sin el override recrea el contenedor con la imagen nueva.
- Flujo de ramas, checks requeridos y CI: `docs/backend/despliegue/operacion.md`.
