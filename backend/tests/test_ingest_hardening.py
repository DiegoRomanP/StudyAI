"""Upload off the event loop, PDF parsing in a bounded subprocess and safe error messages."""

from __future__ import annotations

import inspect
import io
import multiprocessing.synchronize
import time

import pytest
from fastapi.testclient import TestClient

import main
from app.api.v1.routes.documents import upload_document
from app.core.config import get_settings
from app.core.exceptions import ProcessingError
from app.processors import pdf_processor
from app.processors.pipeline import IngestionPipeline
from app.services import document_service

MARKDOWN = b"# T\n\n" + b"texto de prueba " * 40


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def _upload(client, name="a.md", content=MARKDOWN, mime="text/markdown"):
    return client.post("/documents/upload", files={"file": (name, io.BytesIO(content), mime)})


def _sleepy(*_args):
    time.sleep(5)
    return ""


def test_upload_route_runs_in_the_threadpool(client):
    assert not inspect.iscoroutinefunction(upload_document)
    assert _upload(client).status_code == 201


def test_oversized_upload_is_still_rejected(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "MAX_UPLOAD_MB", 0)

    response = _upload(client)

    assert response.status_code == 400
    assert "0 MB" in response.json()["detail"]


def test_internal_exception_is_not_exposed(client, monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("/srv/studyai/storage/users/1/secret.md exploded")

    monkeypatch.setattr(document_service.IngestionPipeline, "run", boom)

    doc = _upload(client).json()
    body = client.get(f"/documents/{doc['id']}").json()

    assert body["status"] == "FAILED"
    assert body["error_message"] == document_service.INDEX_FAILED_MESSAGE


def test_missing_file_error_has_no_path():
    with pytest.raises(ProcessingError) as info:
        IngestionPipeline().run(1, "/srv/private/secret-file.pdf", "pdf")

    assert "secret-file" not in str(info.value)
    assert "/srv" not in str(info.value)


def test_parser_timeout_marks_document_failed_with_fixed_message(client, monkeypatch):
    pytest.importorskip("pymupdf4llm")
    monkeypatch.setattr(document_service, "inspect_pdf", lambda _content: (False, 1))
    monkeypatch.setattr(get_settings(), "PDF_PARSE_TIMEOUT_SECONDS", 0.1)
    monkeypatch.setattr(pdf_processor, "_to_markdown", _sleepy)

    started = time.monotonic()
    doc = _upload(client, "x.pdf", b"%PDF-1.4\n" + b"0" * 64, "application/pdf").json()
    body = client.get(f"/documents/{doc['id']}").json()

    assert time.monotonic() - started < 4
    assert body["status"] == "FAILED"
    assert body["error_message"] == pdf_processor.PARSE_TIMEOUT_MESSAGE


def test_pdf_parsing_works_without_posix_semaphores_like_in_lambda(monkeypatch):
    fitz = pytest.importorskip("fitz")

    def no_dev_shm(*_args, **_kwargs):
        raise OSError(38, "Function not implemented")

    monkeypatch.setattr(multiprocessing.synchronize.SemLock, "__init__", no_dev_shm)
    document = fitz.open()
    document.new_page()

    assert pdf_processor.inspect_pdf(document.tobytes()) == (False, 1)
