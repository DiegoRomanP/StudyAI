# Gratuidad, cuenta, contacto, apoyo y páginas legales

> **Leer antes de** tocar `AccountPage`, `pages/legal/`, `components/PublicLayout.tsx`,
> `components/support/` o `hooks/useContact.ts`. Contrato: `docs/api_contract.yaml`
> (`/account/credits`, `/complaints`).

El producto es gratuito y BYOK: no existen `/precios`, `/pago/resultado`, saldo ni créditos en la UI. El
diseño de cobros está archivado en
[../../backend/pagos/creditos-y-cobros.md](../../backend/pagos/creditos-y-cobros.md).

## Cuenta

`/cuenta` muestra los límites de uso (documentos y metas activas usados y máximos, de
`GET /account/credits`; `null` = sin límite). El 403 `PLAN_LIMIT_REACHED` se muestra con el `detail` del
servidor. El panel `/admin` no muestra créditos ni órdenes, aunque el backend aún devuelve esos campos.

## Apoyo y publicidad (`components/support/`)

- `SupportLink`: enlace de donación; solo se pinta si `VITE_SUPPORT_URL` es una URL `https:`.
- `AdSlot`: apagado salvo `VITE_ADS_ENABLED === "true"` (por defecto `false` → `null`). Antes de activar una
  red hay que revisar CSP y la política de privacidad.
- **Ninguno aparece en modo Focus** (`AppShell chrome="focus"`, `/session/:id`).

## Páginas legales y contacto (todas las modalidades)

`/terminos`, `/privacidad` y `/contacto` (`/reclamaciones` es su alias) son públicas y usan
`pages/legal/LegalDocument.tsx`, que pone el aviso **«Borrador pendiente de revisión legal»**. Los datos del
responsable siguen como `[… pendiente]`.

- Términos: uso de la propia API key (relación directa con el proveedor, límites de gasto, cifrado y
  revocación), gratuidad, donaciones y sostenibilidad. Sin precios, RUC ni pasarela.
- Privacidad (Ley 29733): el material se envía solo al proveedor de IA que elija el usuario; las claves se
  cifran en reposo; encargados Supabase, Cloudflare, AWS Lambda (EE. UU., `us-east-1` por defecto en
  `deploy-lambda.yml`; cambiar `AWS_REGION` obliga a cambiar el texto) y Resend; la IP solo se usa en memoria y no
  hay CloudWatch; aviso de que el nivel gratuito de Gemini puede usar los datos para entrenar
  ([condiciones de la API de Gemini](https://ai.google.dev/gemini-api/terms)); publicidad futura solo
  contextual, sin venta de datos ni uso de documentos. Un proveedor o encargado nuevo se nombra aquí.
- Contacto: formulario simple (`useSubmitComplaint` en `hooks/useContact.ts`) sobre `POST /complaints`.
  El backend conserva el DTO del antiguo libro de reclamaciones, así que el formulario envía
  `document_id`, `address` y `phone` como `"N/A"` y `amount_cents: null`; muestra el código devuelto.
- `LegalLinks` va en el pie de la landing, de `PublicLayout` y de `AppShell`.

## Tests

`src/__tests__/legal.test.tsx`.
