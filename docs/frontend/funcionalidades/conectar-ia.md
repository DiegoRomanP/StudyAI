# Conectar IA (SettingsPage), estado de la IA y modo de despliegue

> **Leer antes de** tocar `SettingsPage.tsx`, `components/llm/`, el paso «Elige tu IA» de `StudySetup`
> o cualquier indicador de "modo demo". Backend: [../../backend/llm/](../../backend/llm/).

- Hay 5 proveedores, todos con API key propia: Anthropic, OpenAI, Gemini, DeepSeek y xAI
  (`LLMProviderKey`). `SettingsPage` renders one card per catalog entry, **fetched from the backend**
  (`GET /llm-settings/catalog`), so the provider list/model suggestions never drift from the registry.
  Iconos en `components/llm/ProviderIcon.tsx`; enlaces oficiales de claves y notas de coste, fijos en
  `lib/aiSetupHelp.ts`.
- Flujo por proveedor: guardar clave → elegir modelo (borrador) → probar esa revisión → activar solo con
  evidencia del servidor. Cambiar el modelo invalida la verificación anterior.
- `GET /llm-settings/runtime` dice qué IA se usará. **Muestra "modo demo" únicamente cuando
  `source === "MOCK"`**. `source === "UNAVAILABLE"` (saas sin clave verificada) es el estado
  `needs-setup`: pide conectar la API key. El estado se invalida tras guardar, probar, activar,
  desactivar o eliminar una credencial.
- **Modo de despliegue** (`useAppConfig`, `GET /config`): «Conectar IA» (`/settings`) y el paso «Elige tu
  IA» existen en ambos modos. En `saas` no hay modo demo. Con créditos (runtime `ENV` + `bundled`) el paso muestra
  «IA incluida (en uso)» seleccionada y «Mi API key (opcional)»; sin ellos o con clave propia, solo «Mi API key».
  El registro menciona los créditos gratis si `free_credits_enabled`. El backend impone las reglas.
- En `self_hosted` el paso ofrece además «Gratis · N al día» (solo si `runtime.free_ai` existe; usarla
  desactiva las credenciales propias) y el modo demo elegido de forma explícita (`useDemoAccepted`, flag
  compartida con la checklist). No hay opciones de Ollama ni de agentes de terminal.

## Créditos gratis (solo `saas` con `free_credits_enabled`)

- `useCredits` combina `GET /config`, `total` de `GET /account/credits` (caché `account-usage`) y el runtime.
  Sin `free_credits_enabled` (o en `self_hosted`) no consulta el saldo y no se muestra nada de créditos.
- `components/credits/CreditNotice` es la única pieza visual (AiStep, StudySetup, Cuenta, Conectar IA). Nunca
  ofrece compras ni precios. Estados:
  - con créditos: «IA incluida: N créditos; conecta tu clave para seguir sin gastar créditos»;
  - `total = 0` y runtime `UNAVAILABLE`: aviso con CTA «Conectar mi clave»;
  - runtime `USER`: indica que la clave propia no gasta créditos.
- `onlyEmpty` muestra solo el aviso sin créditos: junto a errores de plan, refuerzo, asistente y evaluación
  (`errorAction` en `AdaptiveAssessment`, que no depende de la API). Sin créditos, «Continuar generación» y
  «Reforzar con IA» quedan deshabilitados con ese aviso como motivo y «Siempre con IA» no se autolanza.
- El saldo y el runtime se invalidan al generar o reanudar un plan, al iniciar o cancelar un refuerzo y cuando
  una de esas tareas deja `PROCESSING` (cobro o devolución).
- El runtime con créditos es `source=ENV`, `bundled=true`, `free_ai=null`: no asumir proveedor ni cupo diario.
