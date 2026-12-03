# Seguridad en el frontend (no regresar)

> **Leer antes de** pintar cualquier cosa generada por el LLM (texto, enlaces, imágenes, SVG, recursos).

- **YouTube**: los enlaces se construyen siempre como *URL de búsqueda* a partir de las keywords del LLM
  (`src/lib/youtube.ts`). Nunca se renderiza una URL generada por el LLM.
- **Markdown**: `SafeMarkdown` renderiza tablas GFM y fórmulas KaTeX (`$...$`, `trust: false`). Imágenes y
  enlaces del LLM siguen **bloqueados**.
- **SVG guardado** (`kind: svg`, ya no se genera): solo como `<img>` con data URI (`SvgFigure` en
  `LessonBlocks.tsx`), nunca inline en el DOM. El backend lo sanea (ver
  [../backend/documentos/ingesta-y-figuras.md](../backend/documentos/ingesta-y-figuras.md)).
- **Visuales por pasos** (`VisualPlayer` y `components/session/explainers/`): llega JSON, nunca marcado ni
  código. Los textos son nodos de texto de React (el SVG del diagrama es nuestro) y los iconos salen de un mapa
  cerrado de `lucide` (uno desconocido pinta un círculo). El LaTeX pasa por `katex.renderToString` con
  `trust: false`, `throwOnError: true`, `maxSize` y `maxExpand` acotados y fallback a texto plano monoespaciado
  sin inyectar HTML. En modo `schema` (preguntas), los elementos de `stimulus_hidden` no llegan al DOM (huecos
  «?» o series excluidas). La gráfica pinta puntos calculados por el servidor: el navegador no evalúa expresiones.
  No uses `dangerouslySetInnerHTML` con marcado no confiable (solo se admite para el HTML devuelto por
  `katex.renderToString` con `trust: false`).
- **Figuras del documento**: se piden por el ID numérico (`DocumentFigure` → `useDocumentFigure`) con
  `apiClient`, que envía el token, y se muestran como object URL (`img-src blob:` de la CSP). Nunca se usa
  texto del LLM como URL.
- **401 de autenticación**: `apiClient` cierra la sesión local de Supabase antes de ir a `/login`, para que
  una sesión que la API rechaza no vuelva a redirigir en bucle.
- **Ayuda de IA**: comandos de Ollama y fuentes de claves viven en `lib/aiSetupHelp.ts` como texto y URLs
  fijos, nunca generados por el LLM.
- **Claves**: el navegador nunca recibe una clave; solo `key_preview`.
- **Redirección tras login** (`?next=`): solo pasa por `safeNext` (`lib/authErrors.ts`), que resuelve contra
  `window.location.origin` y descarta otro origin, `\` y caracteres de control (open redirect como
  `/\evil.com`). No navegues a un `next` sin pasar por él.
