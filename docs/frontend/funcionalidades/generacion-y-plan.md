# Generación de planes y vista de plan

> **Leer antes de** tocar `usePlan`, `GenerationProgress`, `PlanDetailPage`, `useStudyStart` o
> `useResumePlan`. Backend: [../../backend/generacion-planes/pipeline.md](../../backend/generacion-planes/pipeline.md).

- La generación es asíncrona: `usePlan` sondea un plan `PROCESSING` cada 3 s (`refetchInterval`), y `usePlans`
  sondea la lista cada 5 s mientras exista algún plan `PROCESSING` (para reflejar el progreso en `/inicio` y
  `/plan`).
- **Redirección temprana desde `/inicio`**: `useStudyStart` expone `firstSessionReady` (verdadero cuando el plan
  está `READY` con sesiones, o mientras sigue `PROCESSING` en cuanto alguna sesión tiene `content_ready === true`).
  En ese momento `StudySetup` resetea el asistente y navega a `/plan/:id` sin esperar al resto de sesiones.
- **Vista progresiva en `PlanDetailPage` y `SessionTimeline`**:
  - Con 0 sesiones listas (`readySessions.length === 0`), `PlanDetailPage` muestra `GenerationProgress` con la
    etapa real y, solo durante `CONTENT`, «Preparando la sesión N de M» con barra (**nunca un porcentaje
    inventado**); `generationLabel` da a Inicio el mismo texto.
  - En cuanto hay al menos 1 sesión lista mientras el plan sigue `PROCESSING`, `PlanDetailPage` muestra un
    banner en vivo («Generando sesiones: N de M», `ProgressBar` y el CTA «Comenzar sesión N» hacia la primera
    sesión lista según `routeOrder`) junto con `SessionTimeline` y los temas prioritarios.
  - En `SessionTimeline`, las sesiones aún no listas (`!isSessionReady(plan, session)`) se renderizan
    deshabilitadas con insignia ámbar **«Generando…»** mientras el plan está `PROCESSING`, o **«Pendiente»** si
    el plan pasó a `FAILED`; las listas sin completar muestran la insignia neutra **«Pendiente»**.
- **Auto-refetch en `SessionPage`**: si el usuario entra directamente a `/session/:id` cuando
  `session.content_ready === false`, `SessionPage` muestra `SessionPreparing` («Preparando esta sesión…») y
  observa `usePlan(session.plan_id)`; en cuanto la sesión pasa a `content_ready === true` (o el plan a
  `READY`), dispara `refetch()` automáticamente para cargar el contenido.
- Un plan FAILED se etiqueta **«Incompleto»** en todas partes y ofrece «Continuar generación»
  (`useResumePlan`, también `useStudyStart.resume`), que manda una sola petición aunque haya doble clic y se
  deshabilita con su motivo cuando la IA gratuita no tiene usos.
- `PlanDetailPage` muestra `error_message` del plan FAILED: es la única forma de que el usuario sepa por qué
  falló. No lo quites.
- Progreso del plan: cuenta solo sesiones `kind === "NEW"`. El orden de la ruta se calcula al leer con
  `routeOrder` (`src/lib/studyProgress.ts`), nunca se persiste (lo que "toca hoy" cambia cada día).

## Movimiento de `GenerationProgress` y `SessionTimeline`

- El check de cada etapa completada entra con `pop`; la etiqueta de progreso con `reveal` al cambiar de etapa
  (`skipFirst`). Las filas de `SessionTimeline` usan el patrón de presión
  (`transition-interactive duration-micro ease-flow motion-safe:active:scale-press active:duration-press`).

## Subida de documentos (`DocumentUpload`, `lib/pdfToMarkdown.ts`)

- Un `.pdf` de más de 4 MB (`MAX_DIRECT_UPLOAD_BYTES`; la Function URL de Lambda admite ~4,4 MB) se convierte
  en el navegador a `.md` antes de subirlo. Los PDF de 4 MB o menos y los `.md` se suben tal cual.
- Límites en cliente: 100 MB para PDF (`MAX_PDF_SIZE_MB`), 25 MB para Markdown y, al convertir, 200 páginas
  (`MAX_PDF_PAGES`, igual que el del backend: hay que cambiar los dos a la vez).
- `pdfjs-dist` (build `legacy`) y su worker se cargan con `import()` solo al convertir; el worker es un asset
  propio, compatible con `script-src 'self'`.
- La conversión conserva el texto de todas las páginas: títulos por tamaño de fuente, listas y párrafos. Las
  imágenes no se envían.
- Se rechaza con mensaje visible: PDF de más de 200 páginas, sin texto (escaneado), dañado, con contraseña, o
  cuyo texto supere 4 MB.
- Limitaciones: no se distribuyen los CMaps de pdfjs (fuentes CJK antiguas sin `ToUnicode`), y el backend no
  aplica `MAX_PDF_PAGES` al `.md` resultante (el límite del convertido solo lo impone el cliente).

## Límites y metas archivadas

No hay créditos ni cobros en la UI.

- **403 `PLAN_LIMIT_REACHED`** (subir documento, crear meta, desarchivar): se muestra el mensaje del servidor.
- **Metas**: botón archivar/desarchivar en `GoalsPage`; las archivadas van en una sección «Archivadas · N»
  aparte, atenuadas, con borde discontinuo e insignia, plegadas con `useShowMore` (2 visibles).
