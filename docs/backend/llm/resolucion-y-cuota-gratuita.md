# Qué LLM se llama: cadena de resolución e IA gratuita

> **Leer antes de** asumir qué proveedor atiende una llamada, tocar `app/llm/factory.py`,
> `app/llm/default_free_provider.py`, `app/services/free_ai_quota.py`, o añadir una funcionalidad que
> llame al LLM (debe gastar y devolver la cuota gratuita igual que las existentes).

## Cadena de resolución (bring-your-own-key)

Cada usuario guarda su API key desde **Conectar IA** (`/settings`), en ambos modos.
`resolve_llm_provider(db, user_id)` (`app/llm/factory.py`) resuelve:

| Orden | `self_hosted` | `saas` | `source` |
|---|---|---|---|
| 1 | `LLMCredential` activa **y verificada** del usuario | igual | `USER` |
| 2 | `ANTHROPIC_API_KEY` del `.env` | — | `ENV` |
| 3 | IA gratuita incluida (`DEEPSEEK_API_KEY`, `default_free_provider.py`) | — | `ENV`, `bundled=true` |
| 4 | `MockLLMProvider` | — | `MOCK` |
| fin | | `UnavailableLLMProvider` | `UNAVAILABLE` |

En `saas` **nunca** se usa el mock ni una clave del servidor: sin credencial verificada (o si no se puede
descifrar o construir) la llamada falla con `LLM_UNAVAILABLE` y `fallback_reason` pide conectar la API key.
En `self_hosted` el modo demo sin `.env` es un invariante. La IA gratuita incluida: un tier cuya clave deja
de funcionar (saldo, clave rechazada, modelo retirado) entra en cooldown en memoria y se lanza
`LLM_QUOTA_EXHAUSTED`, nunca cae al mock; un fallo temporal (timeout, 429, 5xx) no lo desactiva.

`resolve_llm_provider()` es la única resolución compartida por la generación y `GET /llm-settings/runtime`.
El endpoint devuelve solo `source` (`USER`, `ENV`, `MOCK` o `UNAVAILABLE`), `bundled` (IA gratuita
incluida del servidor), proveedor, modelos por tipo de llamada, `free_ai` (`limit`/`used`/`remaining`,
null cuando el servidor no tiene claves gratuitas o hay clave Anthropic en `.env`) y un motivo de fallback
saneado (`free_ai` es null en `saas`); no prueba conectividad ni expone/descifra claves hacia el navegador.

Provider construction is cheap (an SDK/httpx client, no network I/O), so it's rebuilt on every call;
that's required because credentials can change at runtime. `PlanService._Generator` builds it in `run()`
(after loading the `Plan`, so `plan.user_id` is known), not in `__init__`.

## Cuota diaria de la IA gratuita (patrón compartido: gastar → devolver una vez)

Contada por usuario y día UTC en `free_ai_usage` (`app/services/free_ai_quota.py`). Solo cuenta cuando
el proveedor resuelto es **bundled** (`uses_free_ai`); la clave propia y el mock nunca cuentan. En `saas`
no hay IA incluida, así que estas cuotas no intervienen: protegen los
[rate limits](../arquitectura/configuracion-y-despliegue.md#rate-limit-appcorerate_limitpy).

| Uso | Límite | Se gasta en | Se devuelve | Error si no quedan |
|---|---|---|---|---|
| Generar un plan | `FREE_AI_DAILY_LIMIT` (3) | `PlanService.create_plan` (sin fila de plan si falla) | `_Generator` si la generación falla | 429 `FREE_AI_DAILY_LIMIT` |
| Reanudar un plan | mismo contador | `resume_plan` (429 deja el plan FAILED con su mensaje) | igual que generar | 429 `FREE_AI_DAILY_LIMIT` |
| Refuerzo con IA | mismo contador | `POST /sessions/{id}/reinforcement` | **solo la tarea en segundo plano** (fallo, cancelación o plan borrado); cancelar por sí solo no | 429 `FREE_AI_DAILY_LIMIT` |
| Asistente | `FREE_AI_ASSISTANT_DAILY_LIMIT` (20), columna `assistant_uses` | cada mensaje | si la llamada falla | 429 `FREE_AI_ASSISTANT_LIMIT` |
| Corrección IA de respuestas abiertas (`assessment_grading`, `OUTPUT_BUDGETS=2048`) | `FREE_AI_GRADING_DAILY_LIMIT` (30), columna `grading_uses` | `AdaptiveQuizService._grade_open_answers` (`consume_grading`) | `refund_grading` si la llamada falla | 429 `FREE_AI_GRADING_LIMIT` |

- Las repeticiones idempotentes no gastan otro uso.
- La devolución usa el día UTC guardado (`Plan.free_ai_use_date`) y lo limpia: se devuelve **exactamente
  una vez**, el día en que se gastó, aunque cruce medianoche o haya un reinicio.
- La recuperación al arrancar devuelve el uso de un plan interrumpido, **no** el de un refuerzo.
- **Una funcionalidad nueva que llame al LLM debe seguir esta tabla** (gastar solo si bundled, devolver
  una sola vez en fallo, código 429 propio) y añadir aquí su fila.
