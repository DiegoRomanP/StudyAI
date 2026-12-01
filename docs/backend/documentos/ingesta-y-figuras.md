# Ingesta de documentos, figuras y estímulos ricos

> **Leer antes de** tocar `app/processors/`, `app/rag/`, `document_service.py`,
> `document_asset_service.py`, `app/pedagogy/svg_sanitizer.py` o `app/pedagogy/stimuli.py`.

## Pipeline de ingesta

Background task with its own DB session: Validate → Parse (`DocumentProcessorFactory`) → Describe →
Chunk → Embed → Store (`app/processors/pipeline.py`). Cada paso pesado tiene fallback puro (ver
[../arquitectura/capas-y-patrones.md](../arquitectura/capas-y-patrones.md#dual-implementation-with-fallback-invariante-del-modo-demo)).

## Almacenamiento y validación de subidas

- `app/storage/file_storage.py`: `FileStorage` (`save`, `local_copy`, `delete`, `delete_prefix`) con
  `LocalFileStorage` (raíz `UPLOAD_DIR`) y `S3FileStorage` (boto3 perezoso, endpoint genérico: R2/S3),
  elegido por `get_file_storage()` según `STORAGE_BACKEND`. Con `s3` sin variables o sin boto3 cae a local
  con un warning. Las claves son `users/{user_id}/documents/{uuid}.{ext}` (`Document.storage_path`) y
  `assets/{document_id}/{sha256}.png` (figuras); una ruta absoluta antigua en local se usa tal cual.
  Una clave relativa que sale de la raíz se rechaza (path traversal).
- El pipeline siempre lee y extrae en un directorio temporal (`local_copy` + `TemporaryDirectory`); las
  figuras conservadas se guardan después en el storage y la ruta las sirve leyendo de él.
- `DocumentService.create_upload` valida: extensión, tamaño (`MAX_UPLOAD_MB`), no vacío, `%PDF-` al inicio
  para PDF, UTF-8 válido para `.md`; el nombre se sanea (`sanitize_filename`: sin directorios ni caracteres
  de control, 255 caracteres máx. conservando la extensión). El nombre es solo informativo: el archivo se
  guarda bajo una clave generada. Errores: `ValidationError` (400).
- PDF: `inspect_pdf` rechaza el cifrado («El PDF está protegido con contraseña.») y más de `MAX_PDF_PAGES`
  (200 por defecto, `config.py`) con 400. En `saas`, además, el límite de documentos del nivel (403
  `PLAN_LIMIT_REACHED`): ver [../pagos/creditos-y-cobros.md](../pagos/creditos-y-cobros.md).

## Figuras del documento

- **Describe step** (`app/services/document_asset_service.py::FigureDescriber`): each extracted image
  ≥ 64 px, deduplicated by hash, capped at `PDF_MAX_IMAGES`, becomes a `DocumentAsset` row and an indexed
  marker `[figura:N] description`. Only a provider with `supports_images` (the agent CLIs) describes it, one
  `image_description` call per figure (budget 512); the first failure stops the rest and a description
  failure never fails the document. The bundled free AI and the mock never get these calls. Without the hook
  the pipeline strips image references (`drop_images`), so no server path reaches RAG.
- `GET /documents/figures/{asset_id}` serves the PNG after checking the owning document (404 otherwise);
  `delete_document` removes the rows and the folder explicitly (FK cascade inert on SQLite).

## Estímulos v2 (`svg`, `figure`)

- `svg` (generated_example): `app/pedagogy/svg_sanitizer.py` rebuilds it from an element/attribute
  allowlist, idempotent because stored payloads revalidate. Animation is limited to `animate`,
  `animateTransform` and `animateMotion`, with an allowlisted `attributeName` and numeric `begin`/`dur`/
  `repeatCount` (no events, `indefinite`, `href`, `mpath` or `set`; a value with a backslash is dropped).
- `figure` (derived): `asset_id` must appear as `[figura:N]` in the cited fragment, so only the plan's own
  figures. Offered only to providers with `rich_content` (the agent CLIs).
- Both go in the one `session_content` call.
- Frontend: SVG only as an `<img>` data URI; figure URL built from the numeric ID (ver
  [../../frontend/seguridad.md](../../frontend/seguridad.md)).

## Visuales de la lección (todos los proveedores)

- **Quién dibuja**: las primeras `VISUALS_PER_PLAN` (4; `0` apaga) sesiones `NEW` por `order_index` y cada
  refuerzo v2. Solo entonces el prompt incluye `_VISUAL_GUIDE`. Depende de la posición, no del progreso:
  reanudar un plan ofrece el visual a las mismas sesiones. Máximo uno por sesión.
- **Criterios de la IA**: dibujar solo si verlo ayuda (partes y relaciones o geometría → estático; proceso,
  ciclo, algoritmo → animado); un concepto, `purpose`, y `steps` (2–5, `{group_id, caption}`) si es animado.
- **Criterios del servidor** (`check_lesson_visual`, solo al generar; si falla, se descarta el visual y la
  lección se publica):

| Límite | Estático | Animado (con `steps`) |
|---|---|---|
| Caracteres | 8 000 | 12 000 |
| Formas dibujadas / textos | 40 / 12 | 60 / 12 |
| Pasos | — | 2 a 5, cada `group_id` es un `<g id>` único y sin anidar |
| Animación | no admitida | `dur` ≤ 8 s, `repeatCount` ≤ 3 |

- Estilo: `viewBox` `0 0 400 H` (H 200–300); el servidor añade el fondo blanco y sustituye el color de texto
  fuera de la paleta oscura y el `font-size` menor de 12.
- Si ningún bloque enlaza el visual, se enlaza al primero que comparta objetivo (si no, no se vería).
- Los límites no se aplican al leer: las lecciones guardadas (hasta 20 000 caracteres, sin `steps`) siguen
  abriendo.
- **Coste**: los tokens del dibujo salen del presupuesto de `session_content` (4096, con un reintento al
  doble). Sin medir con un modelo real.
