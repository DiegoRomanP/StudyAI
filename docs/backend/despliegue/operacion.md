# Operación: empaquetado, despliegue y CI

Estado: H3 y H4 de `plans/SaaS_SinCredenciales.md`. Los pasos de la VM están en `deploy/README.md`.

## Empaquetado (`backend/Dockerfile`)

- `python:3.14-slim` fijada por digest (`@sha256:…`), usuario no root (uid 10001), instala
  `requirements.lock` con `pip install --require-hashes --no-deps`: `requirements.txt` +
  `requirements-saas.txt` resueltos con versiones exactas y hashes (sin RAG pesado: en SaaS el vector store es pgvector y,
  sin `sentence-transformers`, el embedder es el de hashing). Imagen ~518 MB (2026-12-01).
- **Regenerar `requirements.lock`** tras tocar `requirements.txt` o `requirements-saas.txt` (el comando está
  en su cabecera; se resuelve para `x86_64-manylinux_2_28`, la plataforma verificada de la VM):
  ```bash
  cd backend && uv pip compile requirements.txt requirements-saas.txt --generate-hashes \
    --python-version 3.14 --python-platform x86_64-manylinux_2_28 -o requirements.lock
  ```
  Para actualizar la imagen base o Caddy, cambia el digest a mano (`docker buildx imagetools inspect <imagen>`).
- PDF: `requirements-saas.txt` trae `pymupdf` y `pymupdf4llm<1` (AGPL-3.0 o licencia comercial; las 1.x+
  arrastran `onnxruntime` y la imagen subía a ~848 MB).
- `HEALTHCHECK` contra `/health` (con `python`, la imagen no trae `curl`).
- `CMD`: si `DEPLOYMENT_MODE=saas` ejecuta `alembic upgrade head` y luego
  `uvicorn main:app --host 0.0.0.0 --port 8001 --workers 1 --proxy-headers`. Un solo worker: la
  generación corre en segundo plano dentro del proceso (sin cola en la beta).
- Migración en cada deploy: `upgrade head` corre en cada arranque del contenedor (idempotente; si falla, el
  contenedor no arranca y `restart: unless-stopped` reintenta). En `saas` `init_db` no crea tablas.
  `alembic.ini` y `app/db/migrations/` entran en la imagen (el `.dockerignore` no los excluye).
- `.dockerignore` deja fuera `.env`, `storage/`, `tests/`, bases SQLite y entornos virtuales.

## Despliegue (`deploy/`)

- `docker-compose.yml`: `api` (`env_file: /opt/studyai/.env`, `APP_ENV: production` fijado en
  `environment`, que gana al `.env`; solo expuesto a la red interna) y `caddy` (imagen fijada por digest,
  80/443, HTTPS automático, volumen `caddy_data` para no repetir certificados).
- `Caddyfile`: `api.{$DOMAIN}` -> `api:8001`. `DOMAIN` sale del `.env` del servidor.
- `deploy.sh [--allow-dirty] usuario@host`:
  - Aborta si el working tree tiene cambios sin commit, salvo `--allow-dirty`; imprime rama y SHA desplegados.
  - `rsync --delete` excluye `.git`, `.env`, `.env.*`, `/storage`, `/backend/storage`, `*.db*` (SQLite y sus
    `-wal`/`-shm`), `node_modules`, `.venv`, `__pycache__`, `dist`, `frontend`, `plans`, `docs`, `scp` y los
    directorios de herramientas (`.claude`, `.agents`, `.opencode`, `.playwright-mcp`, `.pytest_cache`, `.serena`,
    `.codex`, `.pi`, `.superpowers`). El `.env` de producción vive solo en la VM. Las exclusiones de datos van
    ancladas con `/` para no omitir el paquete `app/storage` (`tests/test_deploy_files.py`).
  - Por ssh: si existe `studyai-api:latest`, la etiqueta como `studyai-api:rollback`; `docker compose build --pull`;
    valida `/opt/studyai/.env` con un contenedor efímero (`get_settings()` con `DEPLOYMENT_MODE=saas` y
    `APP_ENV=production`) y aborta **antes** de `up -d` si falla; `up -d`; espera hasta 60 s (30 intentos de 2 s)
    a que `api` esté `healthy`.
  - Si no llega a `healthy`: imprime los últimos 100 logs de `api`, el comando de reversión y sale con código 1.
  - El servicio `api` usa `image: studyai-api:latest` con el nombre de proyecto de compose por defecto.
- Reversión manual (en la VM, `/opt/studyai`):
  ```bash
  docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.rollback.yml up -d --no-build api
  ```
  `docker-compose.rollback.yml` arranca `studyai-api:rollback` solo con `uvicorn` y `PAYMENT_GATEWAY=none`. Sin él,
  la imagen anterior falla con `Can't locate revision` porque **la base no retrocede**. Por eso las
  migraciones deben ser aditivas (expand/contract): añadir columnas/tablas nullable o con default, y eliminar o
  renombrar solo en un deploy posterior, cuando ninguna versión desplegada dependa de lo antiguo. Excepciones ya
  asumidas: `0005` borra credenciales sin vuelta atrás y el código antiguo no lee filas `XAI`. Probado en local
  (imagen de `release/saas-launch` contra Postgres en `0006`): `/health` y `/config` responden.
- `backup-db.sh usuario@host`: respaldo cifrado con borrado automático; uso y restauración en `deploy/README.md`.
- DNS `api` en modo "DNS only" (si no, Caddy no emite el certificado).

## Base de datos existente (Supabase) y Alembic

Antes del primer deploy con la línea base `0001_baseline`, mira la base de Supabase:

- **Vacía** (sin tablas en `public`): no hagas nada; el contenedor ejecuta `alembic upgrade head`.
- **Ya tiene el esquema** (creado por `create_all` en pruebas): adóptala sin recrear tablas. Desde
  `backend/`, con el `DATABASE_URL` de producción en el entorno:
  ```bash
  alembic stamp 0001_baseline   # escribe alembic_version sin tocar tablas
  alembic check                 # "No new upgrade operations detected." = coincide con los modelos
  ```
  Si `alembic check` muestra diferencias, la base no coincide: si es de pruebas, lo más simple es vaciar
  `public` y dejar que `upgrade head` la cree; si tiene datos reales, escribe una migración de ajuste.
  Sin `stamp`, `upgrade head` fallaría al intentar crear tablas que ya existen y el API no arrancaría.
- Ver la versión aplicada: `alembic current`. Nuevas migraciones: ver
  [base-de-datos.md](../arquitectura/base-de-datos.md#cambiar-el-esquema-desde-ahora-columna-o-tabla-nueva).

## Frontend (Cloudflare Pages)

`frontend/public/_redirects` (301 y reescrituras a `/spa`, ver `docs/frontend/seo.md`) y `_headers` (HSTS, nosniff, Referrer-Policy y CSP) se copian
a `dist/` con `npm run build`. La CSP permite `https://api.studyinflow.app`, `*.supabase.co` (también
`wss`); las fuentes son propias (`font-src 'self'`); `style-src 'unsafe-inline'` por los estilos en
línea de React. Si cambia el dominio de la API o se añade un origen nuevo, edita ese archivo.

## Ramas y CI (`.github/workflows/ci.yml`)

Ramas: `release/saas-launch` es la rama de despliegue del SaaS; `main` es la base estable.

Disparadores: `pull_request` y `push` sobre `main` y `release/saas-launch`, y `workflow_dispatch`. Concurrencia
`${{ github.workflow }}-${{ github.ref }}` con `cancel-in-progress: true` (un push nuevo cancela la ejecución
anterior de la misma rama). Permisos `contents: read`; cada job con `timeout-minutes: 15`.

Jobs:

- `backend-sqlite`: Python 3.14, `requirements.txt` + `requirements-dev.txt`, `python -m pytest -q`.
- `backend-postgres`: servicio `pgvector/pgvector:pg17`, `TEST_DATABASE_URL`, instala además `requirements-saas.txt`,
  `python -m pytest -q`.
- `backend-docker`: construye `backend/Dockerfile` y arranca el contenedor con `DEPLOYMENT_MODE=self_hosted`;
  hasta 30 intentos (2 s) esperando `200` en `/health`.
- `frontend`: Node según `frontend/.node-version` (`actions/setup-node` con `node-version-file`), `npm ci`,
  `npm run lint`, `npm test`, `npm run build`, `npm run test:qa:types` y verificación de los artefactos estáticos de
  Cloudflare Pages en `dist/`: `_headers`, `_redirects`, `robots.txt` y `sitemap.xml`.
- `audit`: `pip-audit --require-hashes` sobre `requirements.lock`, **bloqueante**; `npm audit --audit-level=high`
  sigue sin bloquear (`continue-on-error`).

## CD automático del backend (`.github/workflows/deploy-backend.yml`)

- Disparadores: `workflow_run` al completarse `CI` en `release/saas-launch` (despliega solo si la conclusión es
  `success`, sobre el `head_sha` de esa ejecución) y `workflow_dispatch` manual.
- Secrets de GitHub requeridos: `VPS_HOST`, `VPS_USER`, `VPS_SSH_KEY` y `VPS_KNOWN_HOSTS` (salida de `ssh-keyscan`
  del host; se usa para verificar el host, sin desactivar `StrictHostKeyChecking`).
- Pasos: configura SSH, ejecuta `deploy/deploy.sh "$VPS_USER@$VPS_HOST"` y comprueba
  `curl -fsS https://api.studyinflow.app/health`.
- Concurrencia `deploy-backend-production` con `cancel-in-progress: false`: los despliegues se serializan y nunca se
  cancela uno en curso. `timeout-minutes: 15`.

## Destino serverless

El reemplazo de la VM (AWS Lambda + Cloudflare) y el runbook de apagado de Lightsail están en
[aws-lambda-zero-cost.md](aws-lambda-zero-cost.md). Hasta ejecutar el corte, lo de este documento sigue vigente.

## Checklist del `.env` del VPS antes de desplegar

- `SECRET_KEY` de **≥ 32 caracteres** (`openssl rand -hex 32`).
- `NEW_ACCOUNTS_PER_IP_PER_DAY=20`; `SUPABASE_*` y `S3_*` según `backend/.env.example`.
- `GEMINI_API_KEY` (sin ella los créditos quedan desactivados sin error), `SIGNUP_BONUS_CREDITS=10`,
  `TASK_DISPATCHER=background` y `FREE_MAX_*`. Sin `PAYMENT_GATEWAY`, `MP_*` ni `SAAS_LLM_*`.
- Antes de publicar: respaldo y `.env`, en el orden de `deploy/README.md`.
- Supabase: «Confirm email» activado y **CAPTCHA / Turnstile desactivado** hasta implementar soporte en el
  frontend; activarlo antes rompería registro, login y recuperación por correo.
- El `.env` se valida en cada deploy con un contenedor efímero; un valor faltante aborta antes de `up -d`.

## Sincronización de ramas

`release/saas-launch` -> `main` solo mediante pull request, con el CI en verde:

1. Abrir PR `release/saas-launch` -> `main`.
2. Esperar los 5 jobs en verde y fusionar desde GitHub (sin `push --force`, ni a `main` ni a
   `release/saas-launch`).
3. Mantener protección de rama en ambas: PR obligatorio, checks de estado requeridos (`backend-sqlite`,
   `backend-postgres`, `backend-docker`, `frontend`, `audit`) y force-push y borrado bloqueados.
4. Tras fusionar, si `main` recibió commits propios, volver a traerlos a `release/saas-launch` por PR.

Reversión y migraciones: ver «Reversión manual» arriba; las migraciones de Alembic deben ser aditivas.

## Administración y RBAC (`/admin`)

- **Bootstrap / revocación por CLI:** no existe endpoint HTTP de autopromoción. Para otorgar o revocar el rol
  administrador (`users.is_admin`) sobre un usuario existente, ejecutar desde `backend/`:
  ```bash
  python scripts/set_admin.py --email <email> --grant
  python scripts/set_admin.py --email <email> --revoke
  ```
  Normaliza el correo (`strip().lower()`), actualiza `users.is_admin` en la base de datos y sale con código
  `1` si el usuario no existe.
- **RBAC (`require_admin`):** todas las rutas `/admin/*` dependen de `require_admin` (`app/api/deps.py`), que
  exige `user.is_admin == True` tras `get_current_user`; en caso contrario responde **403 `ADMIN_REQUIRED`**.
- **Rate limits (`app/api/v1/routes/admin.py`):**
  - `admin_read`: **60/min** en `GET /admin/overview`, `GET /admin/users` y `GET /admin/users/{user_id}`.

## Registros técnicos y conservación

uvicorn escribe el log de acceso (con la IP real del cliente, por `--proxy-headers`) en stdout y Docker lo
guarda. `deploy/docker-compose.yml` no configura rotación (`logging`), así que duran lo que dure el contenedor.
La política de privacidad lo declara así; cualquier cambio de retención obliga a actualizarla.

## Eliminación de cuentas (solicitudes ARCO)

No hay endpoint ni script. Plazo publicado: **10 días hábiles**. El borrado es manual, con copia previa y
aprobación del propietario antes de ejecutar nada contra la base:

1. Confirmar que la solicitud llega desde el correo de la cuenta.
2. Borrar en R2 los originales y figuras de sus documentos.
3. Borrar en la base `document_chunks` de sus documentos, las filas de sus metas, planes, sesiones y tests,
   las tablas con su `user_id`, sus mensajes de `complaints` (se relacionan por correo) y la fila de `users`.
4. Borrar el usuario en Supabase → Authentication.
5. Responder al solicitante. Las copias de seguridad de `deploy/backup-db.sh` se borran solas a los 29 días;
   cualquier otra copia manual debe eliminarse en máximo 30.

## Pendiente

Pruebas de humo en producción (checklist de la fase X) y runbook de reversión: se anotan aquí al ejecutarlas.
