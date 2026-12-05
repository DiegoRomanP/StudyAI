"""PDF extraction: Markdown with images via pymupdf4llm, plain text via PyMuPDF otherwise.

Both libraries are imported lazily so the application boots without them; the
import error only surfaces when a PDF is actually processed. Parsing a user PDF
runs in a short-lived spawned process with a timeout and an address-space limit.
"""

from __future__ import annotations

import contextlib
import io
import multiprocessing
import re

from app.core.config import get_settings
from app.core.exceptions import ProcessingError
from app.core.logging import get_logger
from app.processors.base import BaseProcessor, ExtractedDocument

logger = get_logger(__name__)

# Images are always written as PNG; matching up to ".png)" keeps spaces and parentheses in the path.
IMAGE_REF = re.compile(r"!\[[^\]]*\]\((.+?\.png)\)")

# Virtual, not resident: pymupdf4llm loads onnxruntime, whose per-core thread pools reserve ~2 GB of address space.
PARSE_MEMORY_LIMIT_BYTES = 4 * 1024**3
PARSE_TIMEOUT_MESSAGE = "El PDF tardó demasiado en procesarse o es demasiado complejo."
PARSE_FAILED_MESSAGE = "No se pudo leer el PDF."


def _limit_memory() -> None:
    with contextlib.suppress(ImportError, ValueError, OSError):
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (PARSE_MEMORY_LIMIT_BYTES, PARSE_MEMORY_LIMIT_BYTES))


def _child(sender, fn, args) -> None:
    _limit_memory()
    try:
        sender.send((True, fn(*args)))
    except Exception as exc:
        sender.send((False, exc))


def run_isolated(fn, *args):
    """Run ``fn(*args)`` in a fresh process; child exceptions re-raise here, a timeout is a ProcessingError."""
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=_child, args=(sender, fn, args), daemon=True)
    try:
        process.start()
        sender.close()
        if not receiver.poll(get_settings().PDF_PARSE_TIMEOUT_SECONDS):
            logger.warning("PDF parsing exceeded %ss; worker terminated.", get_settings().PDF_PARSE_TIMEOUT_SECONDS)
            raise ProcessingError(PARSE_TIMEOUT_MESSAGE)
        succeeded, value = receiver.recv()
    finally:
        sender.close()
        receiver.close()
        if process.pid is not None:
            process.kill()
            process.join()
    if not succeeded:
        raise value
    return value


def _inspect(content: bytes) -> tuple[bool, int | None]:
    import fitz

    try:
        with fitz.open(stream=content, filetype="pdf") as pdf:
            return bool(pdf.needs_pass), None if pdf.needs_pass else pdf.page_count
    except Exception:  # noqa: BLE001 - corrupt PDFs are the indexer's problem
        return False, None


def _read_text(file_path: str) -> str:
    import fitz

    with fitz.open(file_path) as pdf:
        return "\n".join(page.get_text("text") for page in pdf).strip()


def _to_markdown(file_path: str, assets_dir: str) -> str:
    # The library prints parser notes to stdout (also on import); keep them out of the log.
    with contextlib.redirect_stdout(io.StringIO()):
        import pymupdf4llm

        return pymupdf4llm.to_markdown(file_path, write_images=True, image_path=assets_dir, image_format="png")


def inspect_pdf(content: bytes) -> tuple[bool, int | None]:
    """``(password_protected, page_count)`` of an uploaded PDF; ``page_count`` is None when unknown.

    PyMuPDF is optional (fallback dual): without it only the ``/Encrypt`` marker is checked.
    An unreadable file is not rejected here: indexing marks it FAILED with its own message.
    """
    try:
        import fitz  # noqa: F401 - PyMuPDF
    except ImportError:
        return b"/Encrypt" in content[-4096:], None
    try:
        return run_isolated(_inspect, content)
    except ProcessingError:
        raise
    except Exception:  # noqa: BLE001 - e.g. MemoryError under the child's limit
        logger.warning("PDF inspection failed in the parser process.", exc_info=True)
        raise ProcessingError(PARSE_FAILED_MESSAGE) from None


class PDFProcessor(BaseProcessor):
    def extract_text(self, file_path: str) -> str:
        try:
            import fitz  # noqa: F401 - PyMuPDF
        except ImportError as exc:  # pragma: no cover - env dependent
            raise ProcessingError(
                "PyMuPDF (pymupdf) is required to process PDF files. "
                "Install it with `pip install pymupdf`."
            ) from exc
        try:
            return run_isolated(_read_text, file_path)
        except ProcessingError:
            raise
        except Exception:  # noqa: BLE001 - normalise to domain error; detail only in the log
            logger.warning("PyMuPDF could not read the PDF.", exc_info=True)
            raise ProcessingError(PARSE_FAILED_MESSAGE) from None

    def extract(self, file_path: str, assets_dir: str) -> ExtractedDocument:
        """Markdown (headings, tables, formulas as text) with each image saved apart."""
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                import pymupdf4llm  # noqa: F401
        except ImportError:
            logger.info("pymupdf4llm not installed; indexing the PDF as plain text without images.")
            return ExtractedDocument(self.extract_text(file_path))
        try:
            markdown = run_isolated(_to_markdown, file_path, assets_dir)
        except ProcessingError:
            raise
        except Exception:  # noqa: BLE001 - degrade to the plain-text path
            logger.warning("pymupdf4llm failed; falling back to plain text.", exc_info=True)
            return ExtractedDocument(self.extract_text(file_path))
        return ExtractedDocument(markdown.strip(), IMAGE_REF.findall(markdown))
