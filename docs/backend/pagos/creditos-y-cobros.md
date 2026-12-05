# Créditos gratis (activos) y cobros (archivados)

> Leer antes de tocar `credit_service.py`, `ai_charge.py`, el cobro en `plan_service.py` /
> `reinforcement_service.py`, `models/billing.py`, `models/credit_ledger.py` o `/account/credits`.
> **Las compras están desactivadas.** Lo que hay bajo «Diseño archivado» solo describe el comportamiento
> actual donde la sección «Estado actual» remite a ello.

## Estado actual

Modelo híbrido en `saas`: clave propia sin límite de créditos, o **créditos gratis** gastados con la
`GEMINI_API_KEY` del servidor ([resolución](../llm/resolucion-y-cuota-gratuita.md)). En `self_hosted` no hay
créditos.

| Acción en `saas` con la clave del servidor | Coste |
|---|---|
| Plan nuevo | 1 crédito (`plan:{plan_id}:{intento}`) |
| Reanudar plan | 1 crédito, salvo que el plan conserve uno sin devolver |
| Refuerzo con IA | 1 crédito (`reinforcement:{session_id}:{intento}`) |
| Asistente / corrección abierta | 0 créditos; exige saldo ≥ 1 y aplica `FREE_AI_ASSISTANT_DAILY_LIMIT` / `FREE_AI_GRADING_DAILY_LIMIT` |

Con clave propia, o sin créditos ni clave (la tarea falla con `LLM_UNAVAILABLE`), no se cobra nada. 402
`INSUFFICIENT_CREDITS` solo aparece si otra petición gasta el último crédito entre resolver y cobrar.

**Cobro y devolución** (`app/services/ai_charge.py`):

- El plan guarda el cobro en `plans.charge_ledger_id`; se limpia al quedar READY. El refuerzo, en
  `sessions.reinforcement_charge_ledger_id` y en el token de la tarea (`AiCharge`; en Lambda viaja como
  `{"ledger_id": n}`).
- `refund_credit` limpia la columna y devuelve en **una** transacción; la clave `refund:{charge_id}` garantiza
  una sola devolución aunque compitan tarea, arranque y barrido.
- Plan: se devuelve si la generación falla, si la recuperación (arranque o `worker_handler`) lo marca FAILED, o
  si al ejecutarse la tarea ya responde la clave propia. La recuperación reintenta además todo plan FAILED que
  conserve un cobro. Solo se devuelve en FAILED: si se reanudó antes, el cobro paga el nuevo intento. Un plan
  borrado a mitad no se devuelve.
- Refuerzo: se devuelve si falla el proveedor, si ya responde la clave propia o si la recuperación encuentra un
  cobro sin refuerzo READY (con `before`, solo filas inactivas desde antes). Cancelar con la IA ya respondida
  deja el crédito gastado.
- Límite conocido: si un refuerzo v1 se cancela, se relanza y falla la tarea antigua, esta marca FAILED el
  intento nuevo y su crédito puede quedar gastado.

**Alta**: `on_user_created` concede `SIGNUP_BONUS_CREDITS` (10; `0` lo desactiva) a cada cuenta nueva en `saas`,
con las reglas antiabuso de «Regalo de bienvenida». `GET /config` expone `free_credits_enabled` y
`signup_bonus_credits`; el saldo es `total` en `GET /account/credits`.

**Cuentas existentes**: `python scripts/topup_signup_credits.py --dry-run` y, revisado el recuento, sin la
opción. Completa a 10 el `credit_balance` de **una cuenta registrada por bandeja** (`normalize_email`): la que
recibió el bono de alta o, si ninguna, la más antigua; omite demo y correos desechables. Asiento
`admin_adjustment`, todo en una transacción y una sola vez por bandeja. Su clave es
`signup_bonus:{bandeja}` si la bandeja no tenía bono (así un alias registrado después tampoco lo recibe) y
`signup_topup:{bandeja}:10` si ya lo tenía. Modifica la BD: requiere aprobación explícita.

- Retirados: `/billing/*` (404), `routes/billing.py`, `services/billing/`, el ajuste de créditos en admin y las
  variables `PAYMENT_GATEWAY` y `MP_*`.
- Conservados: las tablas `orders`, `products`, `payment_events`, `scripts/topup_beta_credits.py` y las cifras
  históricas de `/admin`.
- `/account/credits` entrega también los límites: en `saas` se aplican `FREE_MAX_DOCUMENTS_PER_USER` (15) y
  `FREE_MAX_ACTIVE_GOALS_PER_USER` (10) en `DocumentService` y `routes/goals.py`.
- Reactivar compras = recuperar el código desde `release/saas-launch`.

---

# Diseño archivado

Leer antes de tocar `credit_service.py`, `ai_charge.py`, el cobro en `plan_service.py` /
`reinforcement_service.py`, los límites por nivel, `/account/*`, `app/services/billing/` o `/billing/*`. Decisiones de producto:
[../despliegue/saas-produccion.md](../despliegue/saas-produccion.md) §3 y §6.

## Qué cuesta

| Acción | `saas` | `self_hosted` |
|---|---|---|
| Plan nuevo (`POST /plans/generate`) | 1 crédito (`plan:{plan_id}:charge`) | cuota diaria `FreeAiQuota` (igual que antes) |
| Refuerzo con IA (`POST /sessions/{id}/reinforcement`) | 1 crédito (`reinforcement:{session_id}:{intento}`) | cuota diaria |
| Reanudar plan (`/plans/{id}/resume`) | 1 crédito si el cobro anterior se reembolsó (`plan:{plan_id}:charge:{intento}`) | cuota diaria si usa la IA incluida |
| Asistente de estudio | **0**: límite diario `FREE_AI_ASSISTANT_DAILY_LIMIT` | el mismo límite, solo con la IA incluida |
| Subir documento, crear meta, tests, ruta adaptativa | 0 | 0 |

En `saas`, `uses_free_ai()` devuelve `False`: la cuota diaria no interviene nunca.

## Modelo

- `credit_ledger` (`CreditLedger`): libro **solo de altas**. `delta`, `reason`, `source` (`purchased`|`pass`),
  `reference_type/id` (enlace blando, sin FK: sobrevive al borrado del plan), `balance_after` (total gastable
  tras el movimiento), `idempotency_key` UNIQUE, `actor_user_id` (nullable, FK a `users.id` para auditoría)
  y `note` (`VARCHAR(255)` nullable). Los enums se guardan como `VARCHAR` (`native_enum=False`).
- `users.credit_balance` (comprados/regalados, no vencen), `users.pass_credits`, `users.pass_expires_at`: cachés
  coherentes con el ledger. El **nivel no es columna** (D8): pase vigente → `pass`; alguna compra en el ledger →
  `credits`; si no → `free`.
- `plans.charge_ledger_id`: fila del cobro del plan; se limpia al reembolsar o al quedar READY.
- `goals.archived_at`. Todas con backfill en `init_db._ensure_credit_columns`.

## `CreditService` (`app/services/credit_service.py`)

Cada método hace commit propio, como `FreeAiQuota`.

- `consume(...)`: si la clave existe devuelve ese id sin cobrar. Si no, `UPDATE` condicional (primero el pase
  vigente, luego lo comprado) + fila de ledger en la **misma transacción**. Sin saldo: rollback y
  `InsufficientCreditsError` (402 `INSUFFICIENT_CREDITS`), nada gastado. Dos peticiones sobre el último crédito:
  una gana, la otra 402; nunca saldo negativo (probado con hilos en SQLite y Postgres).
- `refund(charge_id)`: clave `refund:{charge_id}` → exactamente una vez; vuelve a la misma `source`.
- `grant(...)`: abono idempotente por clave.
- `adjust_credits(user_id, *, delta, note, idempotency_key, actor_user_id)`: ajuste manual de soporte sobre
  `credit_balance` (`reason=admin_adjustment`, `source=purchased`), idempotente con clave
  `admin:{idempotency_key}`. Exige `delta != 0`, `note` obligatoria (3–255 caracteres) y `actor_user_id` como
  rastro de auditoría. Si `delta < 0`, aplica `UPDATE` condicional (`credit_balance >= -delta`) para
  garantizar saldo no negativo; si no alcanza, hace rollback y lanza `ValidationError`.
- `grant_pass(...)`: inicia o extiende el pase: `pass_credits` se **reinicia** a los del producto (no se acumulan)
  y `pass_expires_at = max(ahora, vencimiento actual) + días`; asiento `pass_grant`, idempotente por clave.
- `balance(user_id)` → `CreditBalance` (con `total`, límites y usos). `ensure_document_slot` /
  `ensure_goal_slot` lanzan `PlanLimitError` (403 `PLAN_LIMIT_REACHED`).

## Cobro y reembolso

- **Plan** (`PlanService._charge_credit`): en `saas` la fila del plan se crea primero (su id forma la clave) y
  después se cobra; sin créditos la fila se borra y la petición recibe 402, así que no queda plan ni gasto. Un
  reintento con la misma `Idempotency-Key` devuelve el plan existente antes de cobrar.
- **Reembolso del plan**: `_refund_plan_use` generaliza lo de `free_ai_use_date`: limpia por UPDATE condicional
  `free_ai_use_date` y `charge_ledger_id` y devuelve lo que hubiera. Cubre fallo de generación (el proveedor
  falla) y recuperación al arrancar (`recover_interrupted_plans`). **Un plan borrado a mitad no se reembolsa**:
  sin fila no hay nada que devolver y el gasto se queda (si no, borrar y regenerar daría IA gratis).
  `DELETE /plans/{id}` tiene rate limit `plan_delete` (20/h por usuario).
- Reanudar tras un fallo vuelve a cobrar (el cobro anterior ya se reembolsó); sin créditos responde 402 y el
  plan sigue FAILED. Si el plan aún conserva su `charge_ledger_id`, no cobra.
- **Refuerzo** (`ai_charge.py`): el reclamo `NONE|FAILED → PROCESSING` es atómico, así que los intentos son
  seriales y `n = cobros previos + 1` da una clave única por intento; un doble POST es una réplica sin cobro.
  El token que viaja a la tarea es un `date` (self_hosted) o `AiCharge(ledger_id)` (saas); la tarea
  reembolsa (`refund_charge`, idempotente) solo si falla el proveedor o si la sesión/plan ya no existe o el
  refuerzo dejó de estar PROCESSING **antes** de llamar a la IA. Si el usuario cancela cuando la IA ya
  respondió (la publicación ya no se puede reclamar), el uso **se queda gastado** (`_keep_charge` limpia
  `reinforcement_charge_ledger_id` para que un reinicio tampoco lo devuelva). `.../reinforcement/cancel`
  tiene rate limit `reinforce_cancel` (20/h por usuario). El id queda además en
  `sessions.reinforcement_charge_ledger_id`: al arrancar, `recover_interrupted_reinforcements` reembolsa todo
  cobro de una sesión sin refuerzo READY (interrumpido, cancelado o fallido) y limpia el id; el uso gratuito
  de self_hosted no se devuelve. Límite conocido: si se cancela, se relanza y el servidor se reinicia antes de
  que termine la tarea antigua, solo se recupera el cobro más reciente.

## Regalo de bienvenida y antiabuso

`on_user_created` (en `user_service.py`, solo la primera vez que se crea el usuario) concede
`SIGNUP_BONUS_CREDITS` créditos en `saas` (por defecto `10`; `0` desactiva el bono; D2: un token válido ya
implica correo verificado). Antiabuso básico: dominios desechables (`core/disposable_domains.py`, lista
estática; también cuenta cualquier subdominio, `x.mailinator.com`), clave por **bandeja normalizada**
(`signup_bonus:{correo sin +etiqueta ni puntos de Gmail}`), así los alias no multiplican el regalo, y como
mucho **`NEW_ACCOUNTS_PER_IP_PER_DAY` altas nuevas por IP y día** (por defecto `20`; `0` desactiva el límite;
IPv6 agrupada por `/64`; cubo `new_account` en `get_or_create_supabase_user`, 429 `RATE_LIMITED`, solo con
`RATE_LIMIT_ENABLED`). Requisitos fuera del código (Supabase «Confirm email» y estado de CAPTCHA):
[deploy/README.md](../../../deploy/README.md).

Para ajustar cuentas SaaS existentes en la beta gratuita existe el script opt-in
`backend/scripts/topup_beta_credits.py`: corre en `--dry-run` por defecto (solo lectura) y con `--apply`
completa hasta `--target` (por defecto `5`) los saldos por debajo del objetivo mediante `CreditService.grant`
(`reason=admin_adjustment`, `source=purchased`, clave idempotente `beta_bonus_topup:{user_id}:{target}`),
omitiendo el usuario demo y correos desechables. No se ejecuta automáticamente ni contra producción sin
aprobación explícita.

## Límites por nivel (solo `saas`)

| Nivel | Documentos | Metas activas |
|---|---|---|
| free | 3 | 2 |
| credits | 30 | 10 |
| pass | 100 | sin límite |

«Activa» = ni borrada ni archivada. `POST /goals/{id}/archive|unarchive` son idempotentes; reactivar sin hueco
da 403. Una meta archivada sigue en `GET /goals` con `archived_at` y aún admite planes (cuestan crédito igual).
Los límites se comprueban antes de guardar (blandos ante subidas simultáneas).

## Endpoints

Compras: ver «Compras» arriba. `GET /account/credits` → saldo, nivel, límites y usos. `GET /account/credits/history?limit=50` → movimientos del
usuario, recientes primero (`CreditLedgerEntryResponse`: **no** expone `actor_user_id` ni `note` al alumno; esos campos solo se devuelven en `/admin/*`). Contrato: `docs/api_contract.yaml`. En `self_hosted` el saldo es 0 y los límites `null`.

## Compras (`app/services/billing/`, `/billing/*`)

Solo en `saas`: en `self_hosted` todo `/billing/*` es 404 (`require_saas`). Contrato: `docs/api_contract.yaml`.

Cuando `PAYMENT_GATEWAY=none` (beta gratuita), `Settings.billing_enabled` (`is_saas and PAYMENT_GATEWAY != "none"`)
es `False`: `require_billing_enabled` devuelve **404** en `POST /billing/checkout`,
`POST /billing/webhooks/{gateway}` y `POST /billing/fake/complete/{order_id}`, y `get_payment_gateway()` lanza
`ValueError` (sin fallback silencioso a `FakeGateway`). `GET /billing/products`, `GET /billing/orders` y
`GET /billing/orders/{id}` siguen bajo `require_saas`, pero la UI no los invoca cuando `!billingEnabled`.

**Productos** (D12, sembrados si la tabla está vacía, céntimos de sol): `pack_10` S/ 4,90 → 10 créditos,
`pack_60` S/ 19,90 → 60, `pass_30d` S/ 34,90 → pase de 30 días con 150 créditos.

**Pasarela** (Strategy `PaymentGateway`, factory `get_payment_gateway()` según `PAYMENT_GATEWAY`: `none` | `fake` | `mercadopago`):

| | `FakeGateway` (`fake`, por defecto) | `MercadoPagoGateway` (`mercadopago`) |
|---|---|---|
| Checkout | `{PUBLIC_APP_URL}/pago/resultado?order={id}` | `POST /checkout/preferences` (Checkout Pro): `external_reference=studyai-order-{id}`, `back_urls` → `/pago/resultado?order={id}`, `auto_return=approved`, `notification_url={PUBLIC_API_URL}/billing/webhooks/mercadopago`, `X-Idempotency-Key: order-{id}`; devuelve `init_point` |
| Webhook | JSON sin firma `{event_id, order_id, amount_cents}`; solo con `APP_ENV` en `development`/`test`/`qa` | `x-signature: ts=..,v1=..` = HMAC-SHA256(`MP_WEBHOOK_SECRET`, `id:{data.id};request-id:{x-request-id};ts:{ts};`), `hmac.compare_digest`. Sin secreto, sin firma o firma mala → 400 `WEBHOOK_INVALID` (falla cerrado). Tipo ≠ `payment` → 200 ignorado |
| Consultar pago | el id lleva `order_id:amount` | `GET /v1/payments/{id}` (id solo dígitos): estado, `transaction_amount` (soles → céntimos con `Decimal`), `currency_id`, `external_reference` |

`httpx` se importa perezosamente; un cliente compartido por proceso con timeout 10 s (connect 5 s). Error
de red o HTTP ≥ 400 → `PaymentGatewayError` (502 `PAYMENT_GATEWAY_ERROR`) sin el cuerpo de la pasarela.

**Flujo y reglas de dinero** (`BillingService`):

1. `checkout(user, product_code, idempotency_key)`: monto y moneda **siempre** de `products` (un `amount`
   del cliente se ignora). La misma clave del mismo usuario y producto devuelve la misma orden y la misma
   `checkout_url` guardada (no crea otra preferencia); con otro producto u otro usuario → 409
   `IDEMPOTENCY_CONFLICT`. Si la pasarela falla, la orden queda `pending` sin URL y un reintento con la
   misma clave vuelve a pedirla.
2. **Nunca se acredita desde la redirección** a `/pago/resultado`: la página solo hace polling de
   `GET /billing/orders/{id}`.
3. `handle_webhook`: verifica la firma, registra `payment_events.event_id` (`mp:{x-request-id}`) —una
   entrega ya procesada se descarta sin llamar a la API—, consulta el pago y llama a `apply_payment`. Si la
   consulta falla, el evento guarda `error`, la respuesta es 502 y el reintento de la pasarela (mismo
   `event_id`) se procesa de nuevo.
4. `apply_payment(payment)`: solo `approved`; monto o moneda distintos a los de la orden → log y nada (la
   orden sigue `pending`). `UPDATE orders SET status='paid' WHERE id=:id AND status='pending'`
   (`BillingRepository.claim_paid`, sin commit) y, si ganó, el abono con clave `order:{id}:credit`
   (`grant` para paquetes, `grant_pass` para el pase) confirma ambas cosas en **una** transacción. Dos
   eventos distintos del mismo pago acreditan una vez.
   Solo valen referencias `studyai-order-{id}`; una numérica sin prefijo (formato antiguo) solo para órdenes
   creadas antes de `MP_LEGACY_REFERENCE_CUTOFF` (setting, UTC sin zona, por defecto 2026-12-03; ponlo a la hora
   del despliegue); cualquier otra se ignora
   con un log.
5. **Reembolso o contracargo** (MP `refunded` / `charged_back` → `refunded`) del pago que acreditó una orden
   `paid` (`payment.id == order.gateway_payment_id`): `claim_refunded` (`paid → refunded`, UPDATE condicional)
   y `CreditService.revoke` en la misma transacción, asiento negativo idempotente `order:{id}:reversal`
   (motivo `admin_adjustment`). Retira como mucho lo que queda en el bolsillo de origen (comprados o pase):
   **el saldo nunca queda negativo**. Un pase pierde además `pass_days` de vigencia, sin acabar antes de ahora.
   Otros estados no aprobados sobre una orden pagada solo dejan un warning.
6. `POST /billing/fake/complete/{order_id}` (D10): solo con `PAYMENT_GATEWAY=fake` y `APP_ENV` en
   `development`/`test`/`qa` (`allows_dev_fallbacks`); recorre el mismo `apply_payment`.

Órdenes de otro usuario responden 404, igual que las inexistentes. Un pago rechazado deja la orden `pending`
(se puede reintentar el mismo checkout). No hay conciliación diaria de pendientes todavía.

## Subida de PDF

`inspect_pdf` (PyMuPDF opcional; sin él solo mira `/Encrypt`) rechaza PDF cifrado («El PDF está protegido con
contraseña.») y PDF con más de `MAX_PDF_PAGES` (200 por defecto). 400 en ambos casos, en cualquier modo.

## Trampas

- SQLite reutiliza ids de planes borrados (no de documentos: `documents` usa `AUTOINCREMENT`); las claves `plan:{id}:charge` no se repiten en Postgres (secuencias),
  pero los tests vacían el ledger antes de cada caso.
- Un reembolso de pase vuelve a `pass_credits` aunque el pase haya vencido (`shortcut:` en el código).
