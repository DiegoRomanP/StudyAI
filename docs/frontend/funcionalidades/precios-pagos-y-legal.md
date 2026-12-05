# Gratuidad, cuenta, contacto, apoyo y páginas legales

> **Leer antes de** tocar `AccountPage`, `pages/legal/`, `components/PublicLayout.tsx`,
> `components/support/` o `hooks/useContact.ts`. Contrato: `docs/api_contract.yaml`
> (`/account/credits`, `/complaints`).

El producto es gratuito: BYOK más 10 créditos gratuitos con la clave Gemini del servidor. No hay compras ni
existen `/precios` o `/pago/resultado`. El diseño de cobros está archivado en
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
`pages/legal/LegalDocument.tsx`, que pone el aviso **«Borrador pendiente de revisión legal»**. Responsable:
Diego Osvaldo Roman Palomino, `diegoromanwork@gmail.com` (publicado por decisión del propietario).

- Términos: uso de la propia API key (relación directa con el proveedor, límites de gasto, cifrado y
  revocación), 10 créditos gratuitos por usuario sin compra ni valor monetario, gratuidad, donaciones y
  sostenibilidad. Sin precios, RUC ni pasarela.
- Privacidad (Ley 29733), cierta para la VM actual: AWS Lightsail y Supabase en São Paulo, Cloudflare (web y
  R2; la API va directa a la VM, DNS only), Resend, Google (Gemini de los créditos, login y fuentes de
  `index.html`) y el proveedor BYOK. Aviso de que el nivel gratuito de Gemini puede usar los datos para
  entrenar ([condiciones](https://ai.google.dev/gemini-api/terms)), extendido a la clave del servidor mientras
  no se confirme que es de pago. Publicidad futura solo contextual. Un encargado nuevo se nombra aquí.
- Plazos publicados: clave de API, borrado inmediato; eliminación de cuenta por correo, 10 días hábiles
  ([procedimiento manual](../../backend/despliegue/operacion.md#eliminación-de-cuentas-solicitudes-arco));
  respuestas ARCO 8/20/10 días hábiles (D.S. 016-2024-JUS, art. 69); copias de seguridad previas a cambios,
  máximo 30 días. Los registros del servidor no tienen plazo fijo: si se configura rotación, actualizar el
  texto.
- El corte a Lambda obliga a reescribir ubicación, proxy y registros (anunciado en la sección 9).
- Contacto: formulario simple (`useSubmitComplaint` en `hooks/useContact.ts`) sobre `POST /complaints`.
  El backend conserva el DTO del antiguo libro de reclamaciones, así que el formulario envía
  `document_id`, `address` y `phone` como `"N/A"` y `amount_cents: null`; muestra el código devuelto.
- `LegalLinks` va en el pie de la landing, de `PublicLayout` y de `AppShell`.

## Tests

`src/__tests__/legal.test.tsx`.
