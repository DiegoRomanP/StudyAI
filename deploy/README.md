# Despliegue en la VM (Lightsail, Docker + Caddy)

Pasos que se hacen **una sola vez** en la VM. Después, cada despliegue es `deploy/deploy.sh usuario@host`.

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
   PAYMENT_GATEWAY=mercadopago        # en sandbox hasta el lanzamiento
   SAAS_LLM_PROVIDER=gemini           # o anthropic, con ANTHROPIC_API_KEY
   GEMINI_API_KEY=<clave de nivel de pago>
   LLM_PRICES_USD_PER_MTOK={"gemini-4-hydrogen": [1.5, 7.5, 0.075]}
   # SUPABASE_*, S3/R2_* y MP_* según backend/.env.example (los añade la fase P0)
   ```
5. **Supabase** (panel de Authentication, fuera del código): proveedor Email con **Confirm email** activado
   (el backend da por verificado todo token no anónimo) y **CAPTCHA** en el registro (Turnstile o hCaptcha). Sin ellos el regalo de bienvenida queda
   abierto a altas masivas: el límite de 3 altas/día por IP del backend es solo una segunda barrera.
6. **Desplegar** desde tu máquina: `deploy/deploy.sh ubuntu@<ip-o-host>`.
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
      (Mercado Pago, Supabase, S3, Postgres, clave de la IA, CORS, URLs `https`). El error lista todo lo que falta.
- [ ] Supabase: «Confirm email» y CAPTCHA en el registro activados (paso 5).
- [ ] CI en verde, incluido `audit` (`pip-audit` sobre `backend/requirements.lock` bloquea). Si cambiaste
      `requirements*.txt`, regenera el lock (comando en su cabecera y en `docs/backend/despliegue/operacion.md`).
- [ ] Tras desplegar: `curl https://api.studyinflow.app/health` y `docker compose logs api` sin errores.
