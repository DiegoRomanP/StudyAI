# Ingesta de documentos, figuras y estímulos ricos

> **Leer antes de** tocar `app/processors/`, `app/rag/`, `document_service.py`,
> `document_asset_service.py`, `app/pedagogy/svg_sanitizer.py` o `app/pedagogy/stimuli.py`.

## Pipeline de ingesta

Background task with its own DB session: Validate → Parse (`DocumentProcessorFactory`) → Describe →
Chunk → Embed → Store (`app/processors/pipeline.py`). Cada paso pesado tiene fallback puro (ver
[../arquitectura/capas-y-patrones.md](../arquitectura/capas-y-patrones.md#dual-implementation-with-fallback-invariante-del-modo-demo)).

- Parseo aislado: todo uso de PyMuPDF sobre un PDF del usuario (`inspect_pdf`, texto plano y `pymupdf4llm`)
  corre en un subproceso `spawn` de vida corta (`run_isolated`, `pdf_processor.py`; `Process` + `Pipe`, nunca
  `Pool`/`Queue`: AWS Lambda no tiene `/dev/shm` para semáforos) con
  `PDF_PARSE_TIMEOUT_SECONDS` (120 s por defecto) y `RLIMIT_AS` de 4 GiB (espacio de direcciones virtual, no memoria residente;
  holgado a propósito porque las librerías nativas reservan mucho espacio sin usarlo). Al vencer el plazo se mata el
  proceso y es `ProcessingError` («El PDF tardó demasiado en procesarse o es demasiado complejo.»).
- `Document.error_message` solo copia el texto de un `ProcessingError` (mensajes fijos, sin rutas ni el texto
  de la excepción original; dos del pipeline, texto/fragmentos vacíos, siguen en inglés); cualquier otra
  excepción guarda «No se pudo procesar el documento.» y el detalle queda en el log.
- RAG: `VectorStore.query` con `filter_document_ids` vacío o `None` devuelve `[]` (nunca busca en todo el
  índice). Plan, refuerzo y asistente filtran antes `plan.document_ids` con
  `DocumentRepository.find_for_user` (solo documentos del dueño del plan).

## Almacenamiento y validación de subidas

- `app/storage/file_storage.py`: `FileStorage` (`save`, `local_copy`, `delete`, `delete_prefix`) con
  `LocalFileStorage` (raíz `UPLOAD_DIR`) y `S3FileStorage` (boto3 perezoso, endpoint genérico: R2/S3),
  elegido por `get_file_storage()` según `STORAGE_BACKEND`. Con `s3` sin variables o sin boto3 cae a local
  con un warning. Las claves son `users/{user_id}/documents/{uuid}.{ext}` (`Document.storage_path`) y
  `assets/{document_id}/{sha256}.png` (figuras). Una ruta antigua (absoluta o relativa a `UPLOAD_DIR`) solo
  se acepta si resuelve dentro de `UPLOAD_DIR`; cualquier clave que salga de la raíz se rechaza (path
  traversal).
- El pipeline siempre lee y extrae en un directorio temporal (`local_copy` + `TemporaryDirectory`); las
  figuras conservadas se guardan después en el storage y la ruta las sirve leyendo de él.
- `POST /documents/upload` es síncrona (FastAPI la corre en el threadpool) y lee como mucho
  `MAX_UPLOAD_MB` + 1 byte, así un archivo enorme no llega entero a memoria.
- `DocumentService.create_upload` valida: extensión, tamaño (`MAX_UPLOAD_MB`), no vacío, `%PDF-` al inicio
  para PDF, UTF-8 válido para `.md`; el nombre se sanea (`sanitize_filename`: sin directorios ni caracteres
  de control, 255 caracteres máx. conservando la extensión). El nombre es solo informativo: el archivo se
  guarda bajo una clave generada. Errores: `ValidationError` (400).
- PDF: `inspect_pdf` rechaza el cifrado («El PDF está protegido con contraseña.») y más de `MAX_PDF_PAGES`
  (200 por defecto, `config.py`) con 400. En `saas`, además, `FREE_MAX_DOCUMENTS_PER_USER` (403
  `PLAN_LIMIT_REACHED`).

## Figuras del documento

- **Describe step** (`app/services/document_asset_service.py::FigureDescriber`): each extracted image
  ≥ 64 px, deduplicated by hash, capped at `PDF_MAX_IMAGES`, becomes a `DocumentAsset` row and an indexed
  marker `[figura:N] description`. Only a provider with `supports_images` (the agent CLIs) describes it, one
  `image_description` call per figure (budget 512); the first failure stops the rest and a description
  failure never fails the document. The bundled free AI and the mock never get these calls. Without the hook
  the pipeline strips image references (`drop_images`), so no server path reaches RAG. `FigureDescriber` only
  reads images that resolve inside the scratch dir it was given (`assets_dir`): the PDF's own text can forge
  image references, which are skipped.
- `GET /documents/figures/{asset_id}` serves the PNG after checking the owning document (404 otherwise);
  `find_asset` also answers 404 unless `storage_path` starts with `assets/{document_id}/` and has no `..`;
  `delete_document` removes the rows and the folder explicitly (FK cascade inert on SQLite).

## Estímulos v2 (`svg`, `figure`)

- `svg` ya no se genera: el prompt no lo pide y `adaptive_content_builder.py` descarta uno nuevo. Sigue en el
  esquema para abrir las lecciones guardadas. Al validar, `app/pedagogy/svg_sanitizer.py` lo reconstruye desde
  una lista blanca de elementos y atributos (sin animación), idempotente porque lo guardado se revalida;
  descarta los valores con barra invertida o con un `url()` que no sea `url(#id)`, y rechaza más de 64 niveles
  de anidación.
- `figure` (derived): `asset_id` must appear as `[figura:N]` in the cited fragment, so only the plan's own
  figures. El prompt la ofrece solo a proveedores con `rich_content` (hoy ninguno lo activa) y cuando algún fragmento
  trae un marcador; va en la misma llamada `session_content`.
- Frontend: SVG only as an `<img>` data URI; figure URL built from the numeric ID (ver
  [../../frontend/seguridad.md](../../frontend/seguridad.md)).
- Visuales por pasos de la lección (`explainer`, `equation_steps`, `function_plot`):
  [../generacion-planes/contenido-adaptativo-v2.md](../generacion-planes/contenido-adaptativo-v2.md#visuales-por-pasos).
