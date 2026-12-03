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

## Créditos y metas archivadas (solo `saas`)

En `self_hosted`/demo nada de esto aparece ni llama a `/account/credits`.

- **Saldo**: `CreditChip` en la cabecera (sidebar y barra móvil). «N créditos», o «Sin créditos» con
  color de aviso más texto. Al pulsarlo abre un `Dialog` con el aviso y el historial de movimientos
  (`GET /account/credits/history`, fechas con `parseApiDate`). `/settings` no existe en saas, por eso el
  historial vive aquí.
- **Aviso gris antes de gastar** (`CreditNotice`, textos de §3.7 del plan SaaS): paso «Listo» de
  `StudySetup` y `ReviewPanel` (refuerzo). Sin saldo el botón queda deshabilitado con su motivo
  (`aria-describedby`); en `StudySetup` aparece además «Recargar créditos».
- **402 `INSUFFICIENT_CREDITS`** (generar plan, continuar, refuerzo): abre `OutOfCreditsDialog`, que enlaza a
  `/precios` y se puede cerrar con «Ahora no».
- **403 `PLAN_LIMIT_REACHED`** (subir documento, crear meta, desarchivar): se muestra el mensaje del servidor.
- **Metas**: botón archivar/desarchivar en `GoalsPage`; las archivadas van en una sección «Archivadas · N»
  aparte, atenuadas, con borde discontinuo e insignia, plegadas con `useShowMore` (2 visibles).
