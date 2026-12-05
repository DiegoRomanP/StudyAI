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
  IA» existen en ambos modos. En `saas` el paso solo ofrece «Mi API key»: ni IA incluida del servidor ni
  modo demo. El backend impone las reglas.
- En `self_hosted` el paso ofrece además «Gratis · N al día» (solo si `runtime.free_ai` existe; usarla
  desactiva las credenciales propias) y el modo demo elegido de forma explícita (`useDemoAccepted`, flag
  compartida con la checklist). No hay opciones de Ollama ni de agentes de terminal.
