"""Ingestion pipeline: Validate -> Parse -> Describe -> Chunk -> Embed -> Store.

Implements the Pipeline Pattern as an ordered list of steps operating on a
mutable context. Kept intentionally small; each step has a single job so new
stages (OCR, language detection, ...) can be inserted without touching others.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from app.core.exceptions import ProcessingError
from app.core.logging import get_logger
from app.processors.base import ExtractedDocument
from app.processors.factory import DocumentProcessorFactory
from app.processors.pdf_processor import IMAGE_REF
from app.rag.chunker import chunk_text
from app.rag.embedder import Embedder
from app.rag.vector_store import VectorStore

logger = get_logger(__name__)


@dataclass
class IngestionContext:
    document_id: int
    file_path: str
    file_type: str
    text: str = ""
    chunks: list[str] = field(default_factory=list)
    embeddings: list[list[float]] = field(default_factory=list)


@dataclass
class IngestionResult:
    document_id: int
    chunk_count: int


# Turns the extracted images into indexable text (figure markers + descriptions).
Describer = Callable[[ExtractedDocument], str]


def drop_images(extracted: ExtractedDocument) -> str:
    """Default Describe step: remove image references so no server path reaches RAG."""
    return IMAGE_REF.sub("", extracted.text)


class IngestionPipeline:
    def __init__(
        self,
        vector_store: VectorStore | None = None,
        embedder: Embedder | None = None,
    ) -> None:
        self._store = vector_store or VectorStore()
        self._embedder = embedder or Embedder.instance()

    def run(
        self,
        document_id: int,
        file_path: str,
        file_type: str,
        *,
        assets_dir: str | None = None,
        describe: Describer = drop_images,
    ) -> IngestionResult:
        ctx = IngestionContext(document_id=document_id, file_path=file_path, file_type=file_type)
        self._validate(ctx)
        if assets_dir is None:
            with tempfile.TemporaryDirectory(prefix="studyai-assets-") as scratch:
                self._parse(ctx, scratch, describe)
        else:
            self._parse(ctx, assets_dir, describe)
        self._chunk(ctx)
        self._embed(ctx)
        self._store_chunks(ctx)
        logger.info("Indexed document %s into %d chunks", document_id, len(ctx.chunks))
        return IngestionResult(document_id=document_id, chunk_count=len(ctx.chunks))

    # --- steps ---------------------------------------------------------------
    @staticmethod
    def _validate(ctx: IngestionContext) -> None:
        if not Path(ctx.file_path).is_file():
            logger.warning("Stored file missing for document %s", ctx.document_id)
            raise ProcessingError("El archivo del documento no está disponible.")

    @staticmethod
    def _parse(ctx: IngestionContext, assets_dir: str, describe: Describer) -> None:
        processor = DocumentProcessorFactory.create(ctx.file_type)
        ctx.text = describe(processor.extract(ctx.file_path, assets_dir))
        if not ctx.text.strip():
            raise ProcessingError("Extracted text is empty; nothing to index.")

    @staticmethod
    def _chunk(ctx: IngestionContext) -> None:
        ctx.chunks = chunk_text(ctx.text)
        if not ctx.chunks:
            raise ProcessingError("Chunking produced no chunks.")

    def _embed(self, ctx: IngestionContext) -> None:
        ctx.embeddings = self._embedder.embed(ctx.chunks)

    def _store_chunks(self, ctx: IngestionContext) -> None:
        self._store.delete_by_document_id(ctx.document_id)  # idempotent re-index
        self._store.add(ctx.document_id, ctx.chunks, ctx.embeddings)
