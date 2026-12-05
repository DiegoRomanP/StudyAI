# Estado del Proyecto — StudyAI

Última actualización: 2026-12-04.

Este archivo describe el estado implementado del monorepo. El plan multi-agente
original se conserva en `studyai_multiagent_plan.md` como referencia histórica;
no es la cola de trabajo actual ni una fuente de verdad sobre los proveedores.

## Resumen

- Backend FastAPI y frontend Vite/React funcionando como monorepo.
- Modo demo operativo sin claves ni dependencias RAG pesadas.
- Generación de planes en segundo plano con `2 + N` llamadas LLM.
- Enseñanza y evaluación v2 opt-in con cinco perfiles académicos y respaldo general.
- Producto gratuito **BYOK** con 5 proveedores (Anthropic, OpenAI, Gemini, DeepSeek, xAI) en ambos modos;
  cobros desactivados (tablas conservadas). Plan `plans/BYOK_Cinco_Proveedores_Lambda_Zero_Cost.md`:
  fases A–F integradas en `feat/byok-five-providers-lambda-zero`; G (docs) hecha; H (verificación y
  revisión) pendiente. Corte a AWS Lambda **no ejecutado**: ver
  [despliegue/aws-lambda-zero-cost.md](backend/despliegue/aws-lambda-zero-cost.md).
- Configuración BYO-key con ciclo `PUT clave → PATCH borrador → POST test → POST activate`.
- Última verificación completa registrada (anterior a BYOK): backend `733 passed` en la verificación del 2026-11-11. El diferencial de 21 respuestas v1 coincide con la base `59a73b4`.
- Frontend: 391 pruebas Vitest, chequeo TypeScript y build de producción en la verificación del 2026-11-11. QA aislado pasó 11 pruebas de navegador, 3 de API con Playwright y 21 solicitudes con Bruno. Vite advierte un chunk JS de 524,81 kB minificado (165,66 kB gzip).

## Fases

### Fase 0 — Setup ✅

- [x] Estructura backend/frontend y configuración por entorno.
- [x] FastAPI, health check, CORS y OpenAPI en `/openapi.json`/`/docs`.
- [x] SQLAlchemy, SQLite por defecto, `create_all()` al inicio y backfills aditivos.
- [x] Contrato mantenido en `docs/api_contract.yaml`.

### Fase 1 — Datos, RAG y procesamiento ✅

- [x] Modelos, schemas, repositorios y endpoints CRUD.
- [x] Ingesta asíncrona `Validate → Parse → Chunk → Embed → Store`.
- [x] Fallbacks puros de Python para PDF opcional, embeddings, chunking y vector store.
- [x] Recuperación de contexto para la generación de planes.

### Fase 2 — LLM y lógica de negocio ✅

- [x] Anthropic y Gemini nativos, OpenAI/DeepSeek/xAI mediante transporte común y mock determinista.
- [x] Contratos por proveedor en `backend/app/llm/providers/` y registro único en `provider_registry.py`.
- [x] Perfiles de payload por modelo/proveedor, clasificación segura de errores, presupuestos y reintentos.
- [x] Revisión, fingerprint y evidencia persistida para activar credenciales verificadas.
- [x] SM-2, Pareto, estrategias de meta, generación asíncrona y eventos de sesión.
- [x] Instantáneas de perfil por tema, lecciones y evaluaciones con objetivos, y refuerzo v2 con control de revisión.

### Fase 3 — Frontend ✅

- [x] Documentos, metas, planes con polling, sesiones, quizzes y dashboard.
- [x] Selector opt-in desde Inicio y Planes, lecciones por perfil y evaluación v2 con resultado recuperable y reflexión local.
- [x] Página de configuración con catálogo servido por backend y estado runtime efectivo.
- [x] Manejo de conflictos de revisión y modelos históricos incompatibles.
- [x] Enlaces de YouTube construidos como búsquedas a partir de keywords.

### Fase 4 — QA y documentación ✅

- [x] Pruebas backend unitarias, de integración y de contratos de proveedores.
- [x] Pruebas frontend de errores API y `SettingsPage` con Vitest/Testing Library.
- [x] Typecheck, build frontend y sincronización del contrato API.
- [x] Piloto comparativo automatizado en modo demo, diferencial v1 y recorridos v2 en Chromium.
- [x] README, instrucciones de agentes y documentación de arquitectura actualizados.

## Seguridad y límites vigentes

- [x] Claves cifradas en reposo; la API solo devuelve una vista enmascarada.
- [x] URLs personalizadas validadas contra SSRF al guardar y antes de usar.
- [x] Ninguno de los 5 proveedores admite override de URL.
- [x] Cuerpos de error upstream, prompts, payloads y encabezados de autorización no se exponen.
- [x] La verificación no equivale a tener un modelo no vacío; requiere evidencia de la revisión actual.
- [x] No se renderizan URLs entregadas por el LLM.

### Endurecimiento de seguridad (`plans/Seguridad_Hardening.md`, rama `fix/security-hardening`)

- [x] Ingesta: figuras confinadas al scratch dir y a `assets/{document_id}/`; almacén local solo dentro de
  `UPLOAD_DIR`; PDF parseado en subproceso con timeout y límite de memoria; `error_message` sin detalles internos.
- [x] Config fail-closed: `APP_ENV` por defecto `production`, validación en saas salvo `development`/`test`/`qa`,
  `SECRET_KEY` ≥ 32; imágenes por digest, `requirements.lock` con hashes y `pip-audit` bloqueante.
- [x] Pagos: reembolso/contracargo de Mercado Pago revierte créditos (`order:{id}:reversal`); referencias
  `studyai-order-{id}`.
- [x] Auth: JWKS con timeout y refetch acotado; 3 altas/día por IP (IPv6 `/64`); desechables con subdominios.
- [x] Cobros: cancelar refuerzo o borrar plan a mitad no reembolsa; rate limit de cancel/delete; RAG nunca
  sin filtro de documentos del dueño; `flashcard_qualities` validadas.
- [x] SSRF: `is_public_ip` (CGNAT, NAT64, IPv4 embebidas) y comprobación de la IP del peer tras conectar;
  `safeNext` resuelto contra el origin.
- [x] Tareas de fondo con límite de concurrencia (`core/task_slots.py`, 8 global / 2 por usuario, en cola).
- [ ] Fuera del código: Supabase «Confirm email» + CAPTCHA y revisar el `.env` de producción
  (checklist en `deploy/README.md`).

## Pendiente fuera del MVP

- Fase H del plan BYOK y corte de Lightsail a Lambda (limitaciones abiertas en la guía de despliegue).
- Datos del responsable y revisión legal de las páginas públicas.
- Rate limiting en almacén compartido (hoy en memoria, válido con un solo worker).
- Ocultar las respuestas del quiz v1 hasta el envío. La evaluación v2 ya aplica la proyección pública y el revelado posterior.
- Rediseño visual amplio y optimización adicional de PDF/tokens; la extracción y recuperación actuales siguen funcionando con fallbacks.
- Verificación live con cuentas reales de cada proveedor; la suite usa transporte simulado y no consume claves.
- Revisión pedagógica humana del [piloto de perfiles académicos](backend/generacion-planes/piloto-perfiles.md).

## Fuentes de verdad

- Código y pruebas ejecutables.
- `README.md`: instalación, uso y comportamiento visible.
- `CLAUDE.md`/`AGENTS.md`: arquitectura y reglas para agentes.
- `docs/api_contract.yaml`: contrato mantenido junto al OpenAPI de FastAPI.

## Historial de planes ejecutados

La integración incremental del frontend (A01–A18), la ruta adaptativa, la generación reanudable y el
onboarding UX están resumidos, con sus pendientes, en [`frontend/historial.md`](frontend/historial.md) y
[`backend/historial.md`](backend/historial.md). La hoja de ruta hacia SaaS de pago es
[`backend/despliegue/saas-produccion.md`](backend/despliegue/saas-produccion.md); la guía de QA aislado, [`frontend/qa/qa-aislado.md`](frontend/qa/qa-aislado.md).
