# Sesión de estudio, test, refuerzo y asistente

> **Leer antes de** tocar `SessionPage`, `QuizPhase`, `AdaptiveAssessment`, `ChoiceOptions`,
> `SessionTimeline`, `AnswerReview`, `SessionResult`, `AdaptiveAssessmentResult`, `AssistantPanel`,
> `VisualPlayer`, `explainers/` o `AppShell` (`chrome="focus"`).
> Backend: [ruta adaptativa](../../backend/estudio/ruta-adaptativa-y-refuerzo.md),
> [v2](../../backend/generacion-planes/contenido-adaptativo-v2.md), [asistente](../../backend/estudio/asistente.md).

## Test

- El cliente lee `/sessions/{id}/learning-mode` antes de elegir endpoint de lección o test (v1/v2).
- Una respuesta de opción múltiple se corrige al elegirla (opción correcta en `state-correct`, elección
  incorrecta en `state-error`) y luego se bloquea; `ChoiceOptions` compara con `trim()` como
  `quiz_service.submit`.
- Los tipos de pregunta se mezclan con `seededShuffle` (`lib/shuffle.ts`, semilla = id del quiz
  [+ revisión]) para que recargar mantenga el orden.
- Respuestas sin terminar se guardan por navegador en `lib/quizDraft.ts` (`localStorage`, try/catch, se
  borran al enviar con éxito); `QuizPhase` retoma en la primera sin responder.
- 409 `QUIZ_OUTDATED` (un refuerzo reemplazó preguntas): recargar el quiz y conservar las respuestas que
  sigan aplicando.
- **Evaluación v2 con texto abierto y corrección IA (`AdaptiveAssessment` / `AdaptiveAssessmentResult`)**:
  en sesiones v2 se eliminan el revelado de flashcards, la autoevaluación 0–5 y `VisitReflection`; en su
  lugar las preguntas abiertas (`short_answer`, `essay`, `step_by_step`, `rubric`) recogen texto libre y
  se envían juntas. Mientras dura la petición, el botón de envío entra en estado pendiente bloqueado con
  «Corrigiendo tus respuestas con IA…». En el resultado, cada respuesta evaluada por IA muestra su
  puntuación, el feedback formateado con `SafeMarkdown`, el desglose por criterio (`criterion_grades`),
  los puntos a reforzar (`weak_points`) y, cuando `simulated` es verdadero (modo demo), el badge
  «Evaluación simulada (modo demo)».

## Panel de sesiones

En `SessionTimeline` cada sesión abre un `components/Dialog.tsx` cuyas acciones dependen de
`lib/sessionState.ts`: no empezada → material o `?fase=test`; borrador → reanudar o limpiar + `?fase=test`;
completada → `?fase=resultado` (último resultado + `AnswerReview`, de `GET /sessions/{id}/result`) o
`?reintento=1` (reintento ya confirmado, `QuizPhase` no vuelve a preguntar). Las filas completadas muestran
`SessionSummary.last_result` (`correct`/`total` cuentan solo opción múltiple, derivados de `detail`) con
`lib/timeAgo.ts`.

## Barra de acciones en resultados

- `AppShell` (`chrome="focus"`, usado en `/session/:sessionId`) aplica `overflow-x-clip` en `#main-content` en
  lugar de `overflow-x-hidden` para no crear un contenedor de scroll que rompa `position: sticky` dentro de las
  vistas de sesión.
- En `?fase=resultado`, `SessionPage` renderiza `ResultActionBar` (`<nav aria-label="Acciones del resultado">`,
  `sticky top-0 z-20`, fondo `bg-glass` con `backdrop-blur-sm`) **nunca** durante la fase `study`:
  - **Flujo v2 (`AdaptiveSessionFlow`, `phase !== "study" && showResult`)**: botón de salida `X`
    (`aria-label="Salir de la sesión"`), «Volver al material» (`setPhase("study")`) y acción primaria
    «Continuar en el plan» hacia `/plan/:planId` (con fallback a `/plan` mediante `getPlanPath`).
  - **Flujo v1 (`LegacySessionFlow`, `phase === "stats"`)**: botón `X` y acción secundaria «Volver al plan»
    hacia `/plan/:planId` (fallback `/plan`).
- Los encabezados que reciben foco al mostrar resultados (`#adaptive-results-title` en
  `AdaptiveAssessmentResult` y `#session-result-title` en `SessionResult`) usan `scroll-mt-20` (WCAG 2.4.11)
  para que la barra fija no los oculte al desplazar la vista.

## Refuerzo

«Siempre con IA» es una preferencia por navegador (`lib/reinforcePreference.ts`, `localStorage` con
try/catch), no un ajuste de usuario. "Hoy" es local en el navegador y UTC en el backend (±1 día cerca de
medianoche, aceptado).

## Asistente

`AssistantPanel` (panel lateral no modal / bottom sheet) conoce la pregunta en pantalla vía
`AssistantQuestionContext` (`ReportAssistantQuestion` en `QuizPhase`/`AdaptiveAssessment`). En modo examen
el backend nunca recibe la clave de respuesta. «Mis preguntas» vive en `/preguntas`.

## Visuales por pasos

`VisualPlayer` (desde `LessonBlocks`) reproduce los estímulos `explainer`, `equation_steps` y `function_plot`
([contrato](../../backend/generacion-planes/contenido-adaptativo-v2.md#visuales-por-pasos)): `purpose`, el
dibujo, «Paso n de m» con su `caption` en `aria-live="polite"`, pista de teclado y `text_alternative` visible.
En preguntas (`AdaptiveAssessment`), `StimulusCard` usa `mode="schema"` y `hidden={question.stimulus_hidden}`:
estado final estático, sin `caption`, controles ni alternativa textual, y con «?» o series excluidas para las
partes ocultas sin llevar su texto al DOM.

- Controles «Paso anterior», «Paso siguiente», puntos clicables de progreso (≥ 44 px) y, cuando el movimiento está
  permitido, «Animar paso» (repite solo la entrada del paso actual sin remontar) y «Animar todo» / «Pausa» (~2 s
  por paso).
- Teclado y táctil: figura enfocable (`tabIndex={0}`, `aria-keyshortcuts`); flechas izquierda/derecha (respetando
  modificadores y fórmulas con scroll horizontal), `Inicio`/`Fin`, teclas `1`–`6` y deslizar horizontal con
  `motion` (`onPanEnd`, `touch-action: pan-y`). Con `prefers-reduced-motion` no hay botones de animación ni
  transiciones.
- `DiagramExplainer`: mide el contenedor con `ResizeObserver` (`viewBox` 1:1 en px), ajusta la fuente de 16 a 13 px
  para no partir palabras, pasa a una columna si dos columnas no caben y solo en último recurso habilita scroll
  horizontal; oculta con «?» cualquier nodo incluido en `hidden`.
- `EquationSteps`: `list-none` frente a `.prose-study ol` y numeración `(n)` a la derecha cuando hay ≥ 2 líneas
  visibles sin `\tag`; cada fórmula tiene scroll horizontal enfocable y si KaTeX falla (`throwOnError: true`)
  muestra el texto en monoespaciado legible.
- `FunctionPlot` (Recharts): `connectNulls={false}` para cortar en asíntotas (`y: null`), dominio `[y_min, y_max]`
  del servidor (con fallback finito), ticks compactos en español (`exponencial` fuera de `1e-3..1e12`), ancho del
  eje Y medido con `lib/textWidth.ts` y exclusión de series ocultas en gráfica y leyenda.

## Movimiento (solo entradas)

Con `useEnterAnimation` (WAAPI), salvo los visuales por pasos (`motion` y Recharts); nunca hay salidas, ni dos
fases o preguntas en el DOM a la vez.

- **Fase** (`PhaseEnter` en `SessionPage`, ambos flujos): estudio, descanso, test y resultado entran con `phase` al cambiar de fase.
- **Estudio** (`StudyPhase`): la intro se desmonta al pulsar «Empezar»; cabecera compacta y material entran con `phase`. Sin animar `min-height` ni escalar el temporizador. El foco pasa a «Terminé».
- **Pregunta** (`StepEnter`, `AdaptiveAssessment`): `stepForward`/`stepBack` según la dirección, con `trigger = índice` y sin `key` nuevo. En `QuizPhase` y `PracticePage` solo `stepForward`.
- **Revelar** respuesta de flashcard: `reveal`. Icono ✓/✗ de `ChoiceOptions` y nota de `SessionResult`: `pop` una vez (texto final desde el principio).
- **Presión**: opciones y botones de valoración `motion-safe:active:scale-press active:duration-press` (patrón de presión).
- **Carga**: `SessionSkeleton` (cabecera + bloque de lectura) sustituye a la cadena de spinners; el texto de cada etapa queda en `role=status`.
