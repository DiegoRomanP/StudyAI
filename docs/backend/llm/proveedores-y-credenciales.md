# Proveedores LLM y credenciales

> **Leer antes de** añadir/modificar un proveedor, un perfil de petición, el flujo de credenciales
> (`/llm-settings/*`) o cualquier cosa que construya un cliente HTTP saliente.

## Registro de proveedores

Each provider owns its metadata, configuration validation, request profile, runtime construction and
verification contract under `app/llm/providers/`; `app/llm/provider_registry.py` is the sole assembly
point. `PROVIDER_CATALOG` (`app/llm/providers_catalog.py`) is a compatibility view derived from that
registry and is served to the frontend via `GET /llm-settings/catalog`. Keep transport/retry/error
primitives shared, but **do not add vendor branches to the factory, settings service, profile resolver,
or verification fingerprint**. Adding a provider requires its own definition, registry entry,
`LLMProviderName` member/database migration, and contract tests.

Hay **exactamente 5 proveedores**, todos con API key propia del usuario (BYOK), en `self_hosted` y en
`saas`:

| `LLMProviderName` | Adaptador | Endpoint | Modelo por defecto · sugeridos | Clave |
|---|---|---|---|---|
| `ANTHROPIC` | `AnthropicProvider` (SDK `anthropic`) | el del SDK | `claude-haiku-4-5` · `claude-sonnet-5`, `claude-opus-4-8` | `sk-ant-...` |
| `OPENAI` | `OpenAICompatibleProvider` (`httpx`, sin SDK) | `https://api.openai.com/v1` | `gpt-4o-mini` · `o4-mini`, `gpt-4.1-mini`, `gpt-4.1`, `gpt-4o` | `sk-...` |
| `GEMINI` | `GeminiProvider` (GenerateContent nativo) | `https://generativelanguage.googleapis.com/v1beta` | `gemini-3.8-flash` (`free=True`) · `gemini-4-hydrogen` | `AIza...` |
| `DEEPSEEK` | `OpenAICompatibleProvider` | `https://api.deepseek.com` | `deepseek-flash` · `deepseek-v4-pro` | `sk-...` |
| `XAI` | `OpenAICompatibleProvider` | `https://api.x.ai/v1` | `grok-4.20-0309-non-reasoning` · `grok-4.3`, `grok-4.7` | `xai-...` |

`OPENROUTER`, `NVIDIA`, `OLLAMA`, `CLAUDE_CODE`, `OPENCODE`, `PI`, `CODEX`, `GLM` y `HUGGINGFACE` están en
`RETIRED_PROVIDER_NAMES` (`models/llm_credential.py`): la migración `0005_byok_five_providers` (saas) y
`init_db` (self_hosted) borran sus credenciales; ver [../arquitectura/base-de-datos.md](../arquitectura/base-de-datos.md).
**Por qué:** un servicio multiusuario no puede ejecutar CLIs ligados a la suscripción personal del operador
(`CLAUDE_CODE` viola los términos de Anthropic) ni depender de modelos locales o URL arbitrarias.

- A user-configured credential always uses **one fixed model for every call kind** — deliberate product
  decision. Only the `.env` Anthropic path splits Opus-for-plan / Haiku-for-quiz
  (`AnthropicProvider._QUIZ_KINDS`, includes `assessment_grading`). `assessment_grading` uses
  `interactive_grading_policy` in all three adapters. En modo demo, `MockLLMProvider` devuelve una
  evaluación determinista con `simulated=True`.
- `common_models` is `ModelOption(id, free)`; custom model IDs are allowed (`allows_custom_model`).
  Ninguno admite descubrimiento de modelos (no existe `GET /llm-settings/{p}/models`).
- `ProviderMeta.key_placeholder` is UI-only.

## Razonamiento apagado o mínimo

Reasoning models spend hidden tokens that eat each call's sized `max_tokens` budget (the cause of old
`LLM_OUTPUT_LIMIT` failures). Fixed vendor fields go through `RequestProfile.extra_parameters`, never a
branch in the transport:

| Provider | Where | Field |
|---|---|---|
| Gemini 3.x Flash / Pro | `providers/gemini.py` (`gemini-3*`) | `thinkingConfig.thinkingLevel` `"minimal"` / `"low"` |
| Gemini 3.8 | `GEMINI_3_8_REQUEST_PROFILE` | `"low"` (nunca `"minimal"`) + `thinking_headroom_tokens` 1024 |
| Gemini 4 | `GEMINI_4_REQUEST_PROFILE` | `"low"` + `thinking_headroom_tokens` 4096 |
| DeepSeek | `providers/deepseek.py` | `"thinking": {"type": "disabled"}` |
| xAI (modelos que no terminan en `-non-reasoning`) | `XAI_REASONING_PROFILE` | `"reasoning_effort": "low"`, `test_max_tokens` 256 |
| OpenAI o-series y `gpt-5*` | `OPENAI_O_SERIES_PROFILE` | `max_completion_tokens`, `test_max_tokens` 256 |

Changing a profile's identity (`identifier`/`version`) invalidates every verified credential using it, so
do it **only** when the new field can break an already verified configuration.

## Flujo de credenciales revisionado (impuesto en backend)

`PUT /llm-settings/{p}` stores or replaces only the key. `PATCH /llm-settings/{p}/model` persists a
model/URL draft with its `expected_revision`, invalidating prior evidence. `POST .../test` tests exactly
that saved revision; it never substitutes a catalog default model. `POST .../activate` accepts only
evidence matching the same revision and effective URL fingerprint. `LLMCredential.model` is a draft, not a
verification marker; use the derived `is_verified` response field. Replacing a key resets the model and
evidence, while changing a model or URL creates a new revision and deactivates it.

**Model changes never inherit verification evidence.** `update_model` stays a no-network draft write so
users can recover from unavailable models, but it invalidates the prior revision atomically. The UI then
tests the saved draft and only enables activation after the server returns matching evidence.

Las rutas `/llm-settings/*` exigen usuario autenticado y funcionan igual en ambos modos; cada fila se
filtra por dueño. En `saas`, `POST .../test` está limitado a 20 por hora y usuario (`llm_test`).

## `base_url` y SSRF

`supports_custom_base_url` es `False` en los 5: guardar un `base_url` no vacío falla y los adaptadores usan
el endpoint fijo del registro. Anthropic con un override histórico falla con
`LLM_UNSUPPORTED_CONFIGURATION` antes de construir el SDK. Las defensas se mantienen para cualquier
proveedor futuro que lo admita: `core/url_safety.py::assert_safe_outbound_url` exige que toda IP resuelta
pase `is_public_ip` (solo `ip.is_global`, sin CGNAT, NAT64 ni IPv4 privadas embebidas en IPv6), al guardar y
antes de usar; y `OpenAICompatibleProvider` comprueba la IP real del peer en un hook de respuesta. Never
reintroduce a bare `startswith("http")` check.

## Seguridad de claves

`app/core/security.py` encrypts `LLMCredential.encrypted_api_key` at rest with Fernet keyed from
`SECRET_KEY` (SHA-256 → urlsafe-base64) — change `SECRET_KEY` from the placeholder before deploying.
Decryption failure (e.g. `SECRET_KEY` rotated) raises `SecretDecryptionError`, which `get_llm_provider`
treats as "this tier doesn't work," not a crash. `LLMCredentialResponse` (`app/schemas/llm_settings.py`)
is built field-by-field, **never `from_attributes=True` on the raw ORM row**. Only `key_preview` (computed
once at write time via `mask_secret()`) ever leaves the server. Provider code only logs status
codes/truncated error bodies, never request payloads or the `Authorization` header.
