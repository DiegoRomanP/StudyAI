# Despliegue en la VM (Lightsail, Docker + Caddy)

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
   PAYMENT_GATEWAY=none               # beta gratuita sin compras (usar mercadopago al habilitar cobros)
   SIGNUP_BONUS_CREDITS=5             # créditos iniciales por cuenta verificada (0 desactiva el bono)
   NEW_ACCOUNTS_PER_IP_PER_DAY=20     # máximo de altas nuevas por IP/día (0 desactiva el límite)
   SAAS_LLM_PROVIDER=gemini           # o anthropic, con ANTHROPIC_API_KEY
   GEMINI_API_KEY=<clave de nivel de pago>
   LLM_PRICES_USD_PER_MTOK={"gemini-4-hydrogen": [1.5, 7.5, 0.075]}
   # SUPABASE_*, S3/R2_* (y MP_* solo cuando PAYMENT_GATEWAY=mercadopago) según backend/.env.example
   ```
5. **Supabase** (panel de Authentication, fuera del código): proveedor Email con **Confirm email** activado
   (el backend da por verificado todo token no anónimo). **Advertencia — NO activar CAPTCHA / Cloudflare Turnstile todavía:**
   mantener CAPTCHA **desactivado** en el panel de Supabase hasta implementar soporte de Turnstile en el frontend en una fase posterior; activarlo antes rompería el registro, login y recuperación por correo. Durante la beta gratuita el antiabuso se apoya en «Confirm email», el bloqueo de dominios desechables, la clave por bandeja normalizada y `NEW_ACCOUNTS_PER_IP_PER_DAY` (por defecto `20`).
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
      (Supabase, S3, Postgres, clave de la IA, CORS, URLs `https`; con `PAYMENT_GATEWAY=mercadopago` exige `MP_*`, con `PAYMENT_GATEWAY=none` arranca sin credenciales de pago y `fake` siempre se rechaza). El error lista todo lo que falta.
- [ ] Supabase: «Confirm email» activado; **CAPTCHA / Turnstile desactivado** hasta implementar soporte en el frontend (paso 5).
- [ ] **Google Cloud Billing**: verificar que el proyecto vinculado a `GEMINI_API_KEY` (nivel de pago) consume efectivamente el crédito promocional de **US$ 200** (vigente hasta `2027-01-30`) y no la tarjeta directamente.
- [ ] CI en verde, incluido `audit` (`pip-audit` sobre `backend/requirements.lock` bloquea). Si cambiaste
      `requirements*.txt`, regenera el lock (comando en su cabecera y en `docs/backend/despliegue/operacion.md`).
- [ ] Tras desplegar: `curl https://api.studyinflow.app/health` y `docker compose logs api` sin errores.

## CD automático y reversión

- `.github/workflows/deploy-backend.yml` despliega al terminar `CI` en verde sobre `release/saas-launch`, o a mano con
  `workflow_dispatch`. Requiere los secrets `VPS_HOST`, `VPS_USER`, `VPS_SSH_KEY` y `VPS_KNOWN_HOSTS`; los despliegues
  se serializan (`deploy-backend-production`).
- `deploy.sh` valida el `.env` con un contenedor efímero antes de `up -d`, espera 60 s a `healthy` y etiqueta la
  imagen previa como `studyai-api:rollback`. Reversión en la VM, desde `/opt/studyai`:
  ```bash
  docker tag studyai-api:rollback studyai-api:latest && docker compose -f deploy/docker-compose.yml up -d --no-build api
  ```
- La reversión no deshace migraciones: mantenerlas aditivas (expand/contract).
- Flujo de ramas, checks requeridos y CI: `docs/backend/despliegue/operacion.md`.
