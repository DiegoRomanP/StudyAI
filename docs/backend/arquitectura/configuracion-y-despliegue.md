# Configuración y modo de despliegue

> **Leer antes de** añadir una variable de entorno, tocar `app/core/config.py`, o cambiar algo que se
> comporte distinto entre `self_hosted` y `saas`.

## Config (Twelve-Factor)

`app/core/config.py` is the single place environment variables are read; nothing else should touch
`os.environ` directly. One deliberate exception: `harness/provider.py::_child_env` passes the process
environment through to the agent CLIs (they need `HOME`/`PATH` to find their own login) — it forwards
it, it does not read configuration from it. `Settings` has safe defaults for every field so the app
boots with no `.env` at all. Note `CORS_ORIGINS` and `REVIEW_INTERVALS_DAYS` use `NoDecode` + a
`field_validator` to accept plain comma-separated strings — pydantic-settings would otherwise try
`json.loads()` on them first and crash on boot.

`VISUALS_PER_PLAN` (4 por defecto, 0–12) limita las sesiones de un plan v2 que pueden pedir un visual por
pasos, que gasta tokens de salida. Los refuerzos v2 no cuentan para el límite; `0` los apaga también (ver
[../generacion-planes/contenido-adaptativo-v2.md](../generacion-planes/contenido-adaptativo-v2.md#visuales-por-pasos)).

`MAX_PDF_PAGES` (200 por defecto) limita las páginas de un PDF subido y `PDF_PARSE_TIMEOUT_SECONDS` (120)
el tiempo de parseo en el subproceso aislado (ver [../documentos/ingesta-y-figuras.md](../documentos/ingesta-y-figuras.md)).

`BACKGROUND_TASK_SLOTS` (8) y `BACKGROUND_TASK_SLOTS_PER_USER` (2) limitan las tareas de fondo simultáneas
(indexado, generación de plan, refuerzo), aplicados en las rutas; ver [capas-y-patrones.md](capas-y-patrones.md#tareas-de-fondo-coretask_slotspy).

`Settings` reads the **repo-root `.env`** and then `backend/.env` (the latter wins; both git-ignored).
A real environment variable beats both `.env` files (pydantic-settings), so a stale key exported in the
shell silently overrides them (it showed up as 403 "Authorization failed" with the old NVIDIA tier).

**Al añadir una clave de entorno que gaste dinero o cuota** (como `DEEPSEEK_API_KEY`), fuérzala vacía en
`tests/conftest.py` y en el runner de QA (`scripts/qa-runtime.mjs`) como variable de entorno.

## Deployment mode (`self_hosted` | `saas`)

`Settings.DEPLOYMENT_MODE` (default `self_hosted` = everything, unchanged). In `saas`,
`resolve_llm_provider` skips the learner's credential and the free tier and uses **only** the server key
of `SAAS_LLM_PROVIDER` (`gemini` by default, or `anthropic`), built by that definition's
`build_server_provider()`; without it, `UnavailableLLMProvider` raises `LLM_UNAVAILABLE` and the runtime reports
`source="UNAVAILABLE"` — never the mock, so a paying user never gets fake content. `require_self_hosted`
(`app/api/deps.py`) makes every `/llm-settings/*` route except `catalog` and `runtime` answer 404.
`GET /config` tells the frontend the mode, `auth_mode`, `billing_enabled` and `signup_bonus_credits` (ver [frontend/funcionalidades/conectar-ia.md](../../frontend/funcionalidades/conectar-ia.md)).
Hiding in the UI is courtesy; the backend enforces.

Los agentes CLI de terminal son **solo self-hosted** (ver [llm/agentes-cli.md](../llm/agentes-cli.md)).

## Variables de despliegue SaaS

Todas con default seguro (self-hosted/demo); `tests/conftest.py` las fuerza vacías/seguras.

| Variable | Default | Uso |
|---|---|---|
| `APP_ENV` | `production` | texto libre; en `saas` solo `development`, `test` y `qa` (exactos, en minúscula) desactivan las comprobaciones de arranque y permiten la pasarela `fake`. Cualquier otro valor, o ninguno, cuenta como producción (falla cerrado). Un `.env` saas local necesita `APP_ENV=development` |
| `PUBLIC_APP_URL` / `PUBLIC_API_URL` | `http://localhost:5173` / `http://localhost:8001` | URLs públicas (enlaces, redirecciones, webhooks); en saas + producción deben ser `https` y no locales |
| `AUTH_MODE` | `demo` | `demo` (usuario único) \| `supabase` (valida JWT) |
| `SUPABASE_URL`, `SUPABASE_JWKS_URL`, `SUPABASE_PUBLISHABLE_KEY` | vacío | Supabase Auth; solo clave publicable |
| `SUPABASE_JWT_AUDIENCE` | `authenticated` | `aud` esperado del token |
| `STORAGE_BACKEND` | `local` | `local` (`UPLOAD_DIR`) \| `s3` (compatible S3, p. ej. R2) |
| `S3_ENDPOINT_URL`, `S3_BUCKET`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_REGION` | vacío (`auto`) | Credenciales del almacenamiento S3 (`app/storage`; requiere `boto3` de `requirements-saas.txt`; si faltan o `boto3` no está, cae a local con warning, **salvo en saas + producción**, donde el arranque falla). Detalle: [../documentos/ingesta-y-figuras.md](../documentos/ingesta-y-figuras.md) |
| `SAAS_LLM_PROVIDER` | `gemini` | `gemini` \| `anthropic`; en saas + producción el arranque exige su clave |
| `SAAS_LLM_MODEL` | `gemini-4-hydrogen` | Modelo cuando el proveedor es `gemini` (`anthropic` usa `LLM_MODEL_PLAN`/`QUIZ`) |
| `SAAS_LLM_FAST_MODEL` | `gemini-3.8-flash` | Modelo rápido en `saas` para `assessment_grading` (si queda vacío, cae a `SAAS_LLM_MODEL`) |
| `FREE_AI_GRADING_DAILY_LIMIT` | `30` | Límite diario por usuario de correcciones abiertas con IA gratuita (`free_ai_usage.grading_uses`) |
| `GEMINI_API_KEY` | vacío | Clave del servidor, **de nivel de pago**: en el gratuito Google usa el contenido para mejorar sus productos |
| `PAYMENT_GATEWAY` | `fake` | `none` (compras desactivadas / beta gratuita) \| `fake` (sin cobros reales, solo dev) \| `mercadopago` (real) |
| `MP_ACCESS_TOKEN`, `MP_WEBHOOK_SECRET` | vacío | Mercado Pago (exigidos solo cuando `PAYMENT_GATEWAY=mercadopago`) |
| `SIGNUP_BONUS_CREDITS` | `5` | Créditos iniciales otorgados al verificar cuenta en SaaS (`0` desactiva el bono) |
| `NEW_ACCOUNTS_PER_IP_PER_DAY` | `20` | Máximo de cuentas nuevas por IP y día en SaaS (`0` desactiva el límite) |
| `RATE_LIMIT_ENABLED` | `true` | Límites por usuario/IP (solo actúan en `saas`); `tests/conftest.py` lo pone a `false` |

`CLAUDE_API_KEY` se acepta como alias de `ANTHROPIC_API_KEY` (gana `ANTHROPIC_API_KEY`). Los secretos son
`str` (como el resto del archivo), no `SecretStr`. Dependencias nuevas en `requirements-saas.txt`: `pyjwt[crypto]`, `boto3`.

Empaquetado y despliegue (`backend/Dockerfile`, `deploy/`, CI): ver [despliegue/operacion.md](../despliegue/operacion.md).
La imagen ejecuta `alembic upgrade head` solo con `DEPLOYMENT_MODE=saas` (incluye `0003_grading_quota` para
`free_ai_usage.grading_uses`), y en ese modo `init_db` no llama a `create_all` ni a los backfills (solo
siembra datos); en `self_hosted` el arranque crea el esquema solo (`_ensure_free_ai_grading_column`).
`Settings.interactive_grading_policy` fija el presupuesto síncrono para corrección abierta (`connect=5s`,
`read=25s`, `total_budget=40s`, `max_attempts=2`, `max_rate_limit_retries=1`).
`env.py` de Alembic lee la URL de `get_settings().DATABASE_URL`. Ver
[base-de-datos.md](base-de-datos.md#quién-pone-el-esquema-create_all-self_hosted-o-alembic-saas).

Hoja de ruta hacia SaaS de pago: [despliegue/saas-produccion.md](../despliegue/saas-produccion.md).

## Validación al arrancar (saas + producción)

«Producción» = `Settings.is_saas_production`: `DEPLOYMENT_MODE=saas` y `APP_ENV` fuera de
`DEV_APP_ENVS` (`development`, `test`, `qa`). `allows_dev_fallbacks` es lo contrario y también decide si
existe `POST /billing/fake/complete`. En `self_hosted` el validador no corre nunca.

El error lista lo que falta sin repetir el entorno (`hide_input_in_errors`): ningún secreto acaba en los logs.

En producción, `Settings._saas_production_is_fully_configured`
(`app/core/config.py`) impide arrancar y lista **todos** los problemas a la vez si: `PAYMENT_GATEWAY=fake` (`none` es válido en producción sin credenciales de Mercado Pago);
`mercadopago` sin `MP_ACCESS_TOKEN` o `MP_WEBHOOK_SECRET`; faltan `SUPABASE_URL` o `SUPABASE_JWKS_URL`
(`AUTH_MODE=supabase` ya lo exige cualquier `saas`); `STORAGE_BACKEND` no es `s3` o le falta alguna `S3_*`
(el disco del contenedor no persiste); `DATABASE_URL` es SQLite; `SECRET_KEY` es la de por defecto o tiene menos de 32 caracteres; falta la clave de
`SAAS_LLM_PROVIDER`; `CORS_ORIGINS` contiene `*`, `localhost` o `127.0.0.1`; `PUBLIC_APP_URL`/`PUBLIC_API_URL`
no son `https` públicas. Fuera de producción no cambia nada (invariante del modo demo). En cualquier modo,
si `SECRET_KEY` es la de por defecto, el arranque (`main.py`) deja un warning: las claves guardadas se
cifrarían con una clave pública.

En saas + producción además: `/docs`, `/redoc` y `/openapi.json` dan 404, y la respuesta lleva HSTS. En
todos los modos: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`
(middleware de `main.py`).

## Rate limit (`app/core/rate_limit.py`)

Ventana deslizante en memoria (`SlidingWindowLimiter`); **solo en `saas`** y con `RATE_LIMIT_ENABLED`.
Al pasarse: 429 `RATE_LIMITED` con `Retry-After` (segundos). Límites (por hora):

| Bucket | Ruta | Clave | Límite |
|---|---|---|---|
| `generate` | `POST /plans/generate` y `POST /plans/{id}/resume` (comparten cubo) | usuario | 10 |
| `reinforce` | `POST /sessions/{id}/reinforcement` | usuario | 20 |
| `upload` | `POST /documents/upload` | usuario | 30 |
| `checkout` | `POST /billing/checkout` | usuario | 10 |
| `assistant` | `POST /sessions/{id}/assistant` | usuario | 60 |
| `complaints` | `POST /complaints` | IP | 5 |
| `reinforce_cancel` | `POST /sessions/{id}/reinforcement/cancel` | usuario | 20 |
| `plan_delete` | `DELETE /plans/{id}` | usuario | 20 |
| `assessment_submit` | `POST /quizzes/{quiz_id}/assessment-v2/submit` | usuario | 30 |
| `new_account` | primera petición autenticada de un `sub` nuevo (alta *just-in-time*) | IP | **`NEW_ACCOUNTS_PER_IP_PER_DAY`** (`20` por día por defecto; `0` lo desactiva) |

Las claves por IP pasan por `ip_key`: IPv4 tal cual (también la IPv4 mapeada en IPv6) e IPv6 agrupada por
su `/64`, el bloque mínimo que suele tener un cliente; así rotar direcciones dentro del mismo `/64` no
esquiva el límite. `limit_ip` aplica el mismo límite fuera de una dependencia de ruta (lo usa
`user_service.get_or_create_supabase_user`).

Nuevo límite: `dependencies=[Depends(rate_limit("bucket", limit=..., window_seconds=...))]` (o
`rate_limit_by_ip` en rutas públicas). Limitación conocida: memoria del proceso, válido con **un solo
worker** (como la recuperación al arrancar); con varios, pasar a Redis. Cada 60 s se borran las claves
sin golpes en su ventana, así que rotar IPs no hace crecer la memoria sin límite.

IP real: Caddy sobrescribe `X-Forwarded-For` con la IP del cliente (no confía en la que llega) y uvicorn
corre con `--proxy-headers` y `FORWARDED_ALLOW_IPS="*"` (`deploy/docker-compose.yml`). Es seguro porque
`api` solo se `expose` a la red interna de Docker: nadie llega sin pasar por Caddy. Sin esa variable,
uvicorn solo confía en `127.0.0.1` y la cabecera se ignora.

## Autenticación (`AUTH_MODE`)

- `demo` (por defecto): `get_current_user` devuelve el usuario 1; sin login, comportamiento autoalojado intacto.
- `supabase`: `get_current_user` (`app/api/deps.py`) exige `Authorization: Bearer <access token>`.
  `SupabaseTokenVerifier` (`app/core/auth.py`) valida con **JWKS asimétrico** (`SUPABASE_JWKS_URL`,
  solo `ES256`/`RS256`, nunca HS256 ni *JWT secret*), `aud=SUPABASE_JWT_AUDIENCE`,
  `iss={SUPABASE_URL}/auth/v1`, y exige `exp/iss/aud/sub`. Rechaza tokens anónimos (`is_anonymous`):
  con «Confirm email» activado, un token no anónimo implica correo verificado (requisito de despliegue:
  [deploy/README.md](../../../deploy/README.md)).
- JWKS: `PyJWKClient` con timeout de 5 s y caché de 600 s. Un `kid` desconocido fuerza como mucho una
  descarga cada 30 s (global) y queda en caché negativa 60 s, así un token con `kid` inventado no martillea
  Supabase. Tras un fallo de descarga del JWKS (incluido el timeout de 5 s) no se reintenta durante 30 s
  (`FETCH_BACKOFF_SECONDS`): se usan las últimas claves buenas o, si no las hay, 401 `AUTH_INVALID_TOKEN`
  genérico.
- Usuario *just-in-time*: `user_service.get_or_create_supabase_user` busca por `users.supabase_user_id`
  y lo crea en la primera petición (carrera resuelta con `IntegrityError` → rollback y relectura); crear
  cuenta consume el cubo `new_account` (`NEW_ACCOUNTS_PER_IP_PER_DAY` altas/día por IP, `20` por defecto, `0` lo desactiva, solo saas con `RATE_LIMIT_ENABLED`, 429). Un
  correo que ya pertenece a otro `sub` da 409. `on_user_created` concede `SIGNUP_BONUS_CREDITS` créditos iniciales en `saas` (`5` por defecto; `0` lo desactiva; salvo dominios desechables).
- Errores (con `code` estable): `AUTH_REQUIRED` 401, `AUTH_INVALID_TOKEN` 401, `AUTH_EMAIL_CONFLICT` 409.
- `jwt` (PyJWT) se importa de forma perezosa; `requirements-saas.txt` lo incluye, la app autoalojada
  arranca sin él. `DEPLOYMENT_MODE=saas` exige `AUTH_MODE=supabase` (validador de `Settings`).
- `GET /config` expone `deployment_mode`, `auth_mode`, `billing_enabled` (`is_saas and PAYMENT_GATEWAY != "none"`) y `signup_bonus_credits` (`SIGNUP_BONUS_CREDITS`). Columnas nuevas de `users`: `supabase_user_id` (único), `email_verified_at`
  (backfill en `_ensure_user_auth_columns`).
- Aislamiento entre usuarios: `tests/test_user_isolation.py` recorre todas las rutas con ids ajenos (404).
