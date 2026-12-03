# Contenido adaptativo por perfil (v2)

> **Leer antes de** tocar `app/pedagogy/`, `adaptive_content_builder.py`, `adaptive_session_content.py`,
> `AdaptiveLearningService`/`AdaptiveQuizService` o los endpoints `learning-mode`/`assessment`.
> Piloto y revisión pedagógica: [piloto-perfiles.md](piloto-perfiles.md).

`POST /plans/generate` opts in with `content_version=2` and accepts an optional `profile_hint`. Topic
analysis resolves a profile and learning objectives for each topic in the first LLM call. The topic
checkpoint stores the snapshot and the plan stores the generation goal type. Resuming uses those persisted
values. The merged content call validates lesson and assessment together before writing a session.

Real models rarely return a fully valid v2 payload, so optional or per-item parts **degrade instead of
failing the session** (`adaptive_content_builder.py`, logged as warnings): unverifiable citations, feedback
and stimuli are dropped, and invalid questions are dropped (up to `multiple_choice` published). Coverage of
every objective, one objective question, and the profile's lesson kinds stay mandatory. V2 sessions replace
self-rated flashcards with open-text questions (`short_answer`, `essay`, `step_by_step`, `rubric` con
`rubric_criteria` y `exemplar`) generadas dentro de la misma llamada `2 + N`. Legacy `FLASHCARD` rows in v2
sessions se proyectan en `_legacy_question_projection` como `short_answer` con `grading_mode="formative"`.
Other v2 questions and their keys live in the versioned adaptive payload. Las preguntas se anclan en el
material de la misma llamada.

The client reads `/sessions/{id}/learning-mode` before choosing a lesson or quiz endpoint. V2 assessment
reads project public DTOs and **omit answer keys, `exemplar`, and grounded feedback**. Submission validates
the revision and applies an atomic state guard `open -> grading -> submitted` (`claim_adaptive_grading` /
`claim_adaptive_submission` en `QuizRepository`): if open answers are present, it claims `grading` (returning
409 `ASSESSMENT_GRADING_IN_PROGRESS` on concurrent submits), grades all open answers in one batch via
`AssessmentAIGrader.grade_batch` (`assessment_grading`), rolls back to `open` (`rollback_adaptive_grading`)
on error, and persists the result and `session.completed` effects in a single transaction. At startup
(`main.py`), `recover_interrupted_grading()` resets any `grading` rows interrupted by a restart back to
`open`. `POST /quizzes/{quiz_id}/assessment-v2/submit` is rate-limited (`rate_limit("assessment_submit", 30, 3600)`
— 30/h per user in `saas`). An equivalent replay returns the saved result. Objective items and AI-graded
open answers contribute to the v2 score and mastery.

Reinforcement generates a replacement against the stored profile and goal strategy. The v2 job checks its
run token before publishing. Publishing keeps the quiz ID and opens a new assessment revision.
Cancellation and completion invalidate an active token, so a superseded task cannot replace the quiz.

Estímulos ricos (`svg`, `figure`): [../documentos/ingesta-y-figuras.md](../documentos/ingesta-y-figuras.md).

## Visuales por pasos

La IA describe el visual con JSON validado (`pedagogy/stimuli.py`) y los componentes del frontend lo dibujan
([sesión](../../frontend/funcionalidades/sesion-y-test.md#visuales-por-pasos)). Todos son `generated_example`
con `title`, `purpose`, `text_alternative` obligatorio y `steps` (2–6 `{focus, caption}`).

| `kind` | Contenido | `focus` |
|---|---|---|
| `explainer` | `layout` `process`/`cycle`/`parts`/`compare`/`timeline`/`hierarchy`; 2–8 `nodes` (icono opcional de `EXPLAINER_ICONS`) y hasta 10 `edges` | id de nodo |
| `equation_steps` | 2–6 `lines` `{id, latex, explanation}` | id de línea |
| `function_plot` | `expression`, `parameter`, 2–6 `values`, `x_min`/`x_max` (ancho ≤ 1 000), etiquetas de ejes | posición del valor, desde `"0"` |

Textos ≤ 160 caracteres (etiquetas de nodos y relaciones ≤ 60), LaTeX ≤ 200 por línea, expresión ≤ 80.

**Qué sesiones lo piden** (sin llamadas extra: un plan sigue en `2 + N`):

1. `topic_analysis` propone `visual_fit` por tema (`none`, un `layout` o `equation_steps`/`function_plot`); se
   guarda como campo opcional del snapshot (JSON, sin migración). Un valor que el perfil resuelto no permite
   queda sin dato.
2. `_visual_session_ids` (`plan_service.py`) toma `VISUALS_PER_PLAN` sesiones con `visual_fit` distinto de
   `none`: primero las que tienen sugerencia, por relevancia del tema; después las que no tienen dato, por
   `order_index`.
3. Cada refuerzo v2 lo pide si `VISUALS_PER_PLAN > 0` y `visual_fit` no es `none`; no cuenta para el límite.

**Adaptación.** El perfil decide los tipos (`PROFILE_VISUALS`, `pedagogy/registry.py`):

| Perfil | Permitidos |
|---|---|
| `logical_deductive` | `equation_steps`, `function_plot`, `process`, `hierarchy` |
| `critical_argumentative` | `timeline`, `compare`, `process`, `hierarchy` |
| `linguistic_interpretive` | `compare`, `hierarchy`, `parts` |
| `systemic_empirical` | `cycle`, `process`, `parts`, `function_plot` |
| `applied_practical` | `process`, `compare`, `parts` |
| `general` | `equation_steps`, `function_plot` y los seis `layout` |

La meta decide la presentación (`SessionConfig`, fijado por cada estrategia):

| Meta | Nodos / pasos | `caption` |
|---|---|---|
| `EXAM` | 6 / 5 | predicción antes de cada paso y criterio de evaluación del perfil |
| `LEARNING` | 8 / 6 | el porqué de cada relación |
| `MEMORIZATION` | 5 / 4 | etiquetas cortas con icono; el último paso repasa todo |

El prompt (`_visual_guide`) incluye además cuándo no dibujar, la preferencia de tipo según `bloom_target`, la
META y la sugerencia del tema.

**Validación al generar** (`adaptive_content_builder.py`): como máximo un visual por sesión, solo si la sesión
tiene permiso, de un tipo del perfil y dentro de los límites de la meta. Uno inválido se descarta y la lección
se publica. Si ningún bloque lo enlaza, se enlaza al primer bloque libre que comparta objetivo. Los límites de
perfil y meta no se reaplican al leer; el esquema y el LaTeX sí se revalidan. Si la respuesta se trunca
(`LLM_OUTPUT_LIMIT`), el reintento va sin visual.

- **LaTeX y escapes** (`pedagogy/latex.py`): `restore_latex_escapes` recupera comandos KaTeX corruptos por escapes
  JSON válidos (`\f`, `\t`, `\n`, `\b`, `\r`) en `EquationLine.latex` y dentro de spans `$…$`/`$$…$$` de `Body` sin
  alterar saltos de línea legítimos; `normalize_latex` quita delimitadores envolventes y convierte texto mixto con
  fórmulas en `\text{…}` antes de pasar por `check_latex`.
- **Esquema en preguntas** (`stimulus_hidden`): para preguntas enlazadas a un visual, el builder combina las
  partes declaradas por la IA con las que coinciden con la respuesta esperada (`normalize_exact_answer`; en
  `equation_steps` oculta desde la primera línea que contiene la clave). Si no queda nada visible, desvincula el
  estímulo (`stimulus_id=None`, `stimulus_hidden=[]`).

**Seguridad y muestreo** (`pedagogy/function_plot.py`):

- `sample_function` es la única fuente de `series` (se ignora la del modelo): `ast` en lista blanca (números,
  `x`, el parámetro, `+ - * / **`, menos unario, `sin cos tan exp log sqrt abs`), exponente acotado a ±100,
  hasta 80 nodos y 20 niveles; 201 muestras (`PlotPoint`) por valor. Los puntos no finitos o con salto de asíntota
  quedan en `y=None` (corte en el trazo) y solo se rechaza la función si menos del 50 % de los puntos son finitos.
  `robust_y_domain` calcula `[y_min, y_max]` en servidor con percentiles 5–95 ampliados.
- `check_latex` rechaza `\href`, `\url`, `\includegraphics`, `\html…`, definiciones de macros, `\verb`,
  `\char`, `\catcode`, nombres con `@` y `^^`.

**Coste**: sale del presupuesto de `session_content`. Sin medir con un modelo real. **Modo demo**: el mock
sugiere un `visual_fit` por tema y dibuja un tipo permitido por el perfil, alternándolos entre sesiones.
