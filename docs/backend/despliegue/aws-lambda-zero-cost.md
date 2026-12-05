# Despliegue serverless a coste ~0: AWS Lambda ZIP + Cloudflare

> **Leer antes de** tocar `deploy/aws-lambda/`, `deploy/cloudflare-worker/`, `lambda_handler.py`,
> `worker_handler.py`, `core/task_dispatcher.py`, `.github/workflows/deploy-lambda.yml` o apagar Lightsail.

## Decisión (aceptada, corte no ejecutado)

**Contexto:** el producto es gratuito (BYOK) y la VM de Lightsail es un coste fijo 24/7.
**Decisión:** backend en AWS Lambda como ZIP `arm64` (`python3.14`) detrás de un Cloudflare Worker.
**Descartado:** VM (coste fijo), imagen de contenedor (obliga a ECR), SQS, API Gateway, EventBridge y VPC
(coste o piezas innecesarias).
**Consecuencias:** sin logs en AWS, tareas de fondo en una segunda Lambda y las limitaciones de abajo.

## Arquitectura

```
api.studyinflow.app → Cloudflare Worker (añade X-Origin-Verify y X-Edge-Client-IP) → Function URL → ApiFunction
ApiFunction --lambda:InvokeFunction (Event)--> WorkerFunction
Ambas → Supabase Postgres (Transaction Pooler :6543, NullPool) y Cloudflare R2
Cron del Worker (cada 4 días, 09:00 UTC) → GET /health/db (evita la pausa de Supabase Free)
```

| Función | Handler | Memoria · timeout | Concurrencia reservada | Reintentos |
|---|---|---|---|---|
| `<stack>-api` | `lambda_handler.handler` (Mangum, `lifespan="off"`) | 512 MB · 60 s | 5 | — |
| `<stack>-worker` | `worker_handler.handler` (`index_document`, `generate_plan`, `generate_reinforcement`) | 1024 MB · 900 s | 2 | 0, evento válido 15 min |

- **Sin CloudWatch:** ningún rol tiene permisos `logs:*`; no se crean log groups.
- **Presupuesto:** `AWS::Budgets::Budget` mensual de 5 USD con avisos por correo al 20 % (1 USD) y al 100 %
  (5 USD) de gasto real. Avisa, no corta.
- **Sentry (opcional, no integrado):** el código no lee `SENTRY_DSN` ni incluye el SDK; añadirlo es un cambio
  de código. Mientras tanto, para depurar, concede temporalmente `logs:*` al rol y retíralo después.

## Paquete

`bash deploy/aws-lambda/build_zip.sh` genera `deploy/aws-lambda/dist/studyai-lambda.zip` desde
`backend/requirements-lambda.txt` (sin `boto3`, que trae el runtime, ni `uvicorn`, `alembic`, `numpy`,
`onnxruntime`, `openai` o `pytest`) y falla si descomprimido alcanza 240 MB (límite de AWS: 250 MB). Instala
ruedas `manylinux2014_aarch64` y `manylinux_2_28_aarch64`; última medición: 129 MB descomprimido, 45 MB
comprimido. `--dry-run` omite `pip install`. En Lambda no hay RAG semántico: embedder por hashing con
`VECTOR_BACKEND=pgvector`.

## Despliegue

1. **Supabase / R2:** `DATABASE_URL` del Transaction Pooler (`postgresql+psycopg://...:6543/postgres`),
   bucket R2 y sus claves. Copia de seguridad de la base antes de la primera migración (`0005` borra las
   credenciales de proveedores retirados).
2. **Secrets de GitHub:** `DATABASE_URL`, `SECRET_KEY` (**la misma de la VM**, o las claves guardadas dejan
   de descifrarse), `ORIGIN_VERIFY_SECRET` (≥ 32 caracteres), `SUPABASE_URL`, `SUPABASE_JWKS_URL`, `SUPABASE_PUBLISHABLE_KEY`,
   `S3_ENDPOINT_URL`, `S3_BUCKET`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `AWS_ACCESS_KEY_ID`,
   `AWS_SECRET_ACCESS_KEY`, `BUDGET_ALERT_EMAIL`. Variables opcionales: `AWS_REGION`, `SAM_STACK_NAME`,
   `PUBLIC_APP_URL`, `PUBLIC_API_URL`, `CORS_ORIGINS`, `S3_REGION`.
3. **Deploy Lambda** (`workflow_dispatch`): `alembic upgrade head` → `build_zip.sh` → `sam deploy`. La Lambda
   nunca migra (`RUNNING_IN_LAMBDA=true`). El último paso comprueba `/health/db` en la
   Function URL (salida `ApiFunctionUrl`): 200 con `X-Origin-Verify` y 403 sin ella. No usa el dominio, que hasta
   el corte sigue respondiendo la VM.
4. **Cloudflare Worker**, desde `deploy/cloudflare-worker/`:
   ```bash
   npx wrangler secret put LAMBDA_FUNCTION_URL
   npx wrangler secret put ORIGIN_VERIFY_SECRET
   npx wrangler deploy
   ```
   `wrangler.toml` tiene `workers_dev = false` y no declara rutas: el dominio `api.studyinflow.app` se asigna
   al Worker (Custom Domain) en el panel, que es el momento del corte.

## Limitaciones conocidas

Resolver o aceptar antes del corte:

- **Cuerpo máximo de 6 MB** por petición síncrona en Lambda (menos en binario, que viaja en base64);
  `MAX_UPLOAD_MB` es 25. Las subidas grandes fallarán.
- **60 s** de timeout en la API: las llamadas síncronas al LLM (asistente) que tarden más se cortan.
- **Recuperación de tareas interrumpidas diferida:** la Worker no reintenta (gastaría de nuevo los tokens del
  usuario) y descarta eventos de más de 15 min. Cada invocación de la Worker marca su fila (`updated_at`) y
  pasa a FAILED (corrección: `open`) lo que lleve más de 15 min sin escribirse, incluidos documentos
  `PENDING`. Sin otra invocación, lo atascado sigue en proceso.
- **Rate limit** en memoria por instancia: cada límite se cuenta por instancia, no globalmente. La IP del
  cliente llega en `X-Edge-Client-IP` desde el Worker.
- `task_slots` no limita en la Worker; solo la concurrencia reservada.
- Migrar antes de desplegar: mantener las migraciones aditivas.

## Runbook de apagado de Lightsail (no ejecutado)

Cada paso lo ejecuta el propietario; ninguno es automático.

1. Desactivar el workflow `Deploy Backend` (`deploy-backend.yml`): sigue desplegando a la VM tras el CI de
   `release/saas-launch`.
2. Desplegar la Lambda y validar la Function URL con la cabecera: `/health` y `/health/db` → 200; sin
   cabecera → 403.
3. Asignar `api.studyinflow.app` al Worker (sustituye el registro `A` a la VM). Anotar la IP para revertir.
4. Actualizar la política de privacidad (ubicación, proxy de Cloudflare para la API, registros) en el mismo
   corte. Probar registro, inicio de sesión, subida, plan completo, refuerzo, asistente y contacto; revisar que
   ningún plan quede en proceso.
5. Parar los contenedores (`docker compose -f deploy/docker-compose.yml down`) y mantener la VM unos días.
   **Reversión:** levantar los contenedores y restaurar el registro `A` (DNS only).
6. Tras el periodo de prueba: guardar una copia de `/opt/studyai/.env`, crear un snapshot si se quiere,
   eliminar la instancia, liberar la IP estática y borrar snapshots sobrantes (parar la instancia no detiene
   el cobro).
7. Retirar `deploy-backend.yml` y los secrets `VPS_*`.
