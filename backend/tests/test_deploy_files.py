"""deploy.sh must upload every package the API imports."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(shutil.which("rsync") is None, reason="rsync is not installed")
def test_deploy_uploads_the_storage_package_but_not_local_files(tmp_path):
    script = (ROOT / "deploy" / "deploy.sh").read_text(encoding="utf-8")
    excludes = [f"--exclude={pattern}" for pattern in re.findall(r"--exclude '([^']+)'", script)]

    listing = subprocess.run(
        ["rsync", "-an", "--out-format=%n", *excludes, f"{ROOT}/", f"{tmp_path}/"],
        check=True, capture_output=True, text=True,
    ).stdout.splitlines()

    assert "backend/app/storage/file_storage.py" in listing
    assert not [path for path in listing if path.startswith(("backend/storage/", "storage/"))]


def test_compose_pins_production_env_and_image_digests():
    compose = (ROOT / "deploy" / "docker-compose.yml").read_text(encoding="utf-8")
    assert re.search(r"^\s+APP_ENV: production$", compose, re.M)
    assert re.search(r"image: caddy:2@sha256:[0-9a-f]{64}", compose)
    assert re.search(r"^FROM python:3\.14-slim@sha256:[0-9a-f]{64}$", (ROOT / "backend" / "Dockerfile").read_text(), re.M)


def test_deploy_skips_sqlite_sidecars_and_pulls_fresh_bases():
    script = (ROOT / "deploy" / "deploy.sh").read_text(encoding="utf-8")
    assert "--exclude '*.db*'" in script
    assert "build --pull" in script


def test_image_installs_only_the_hashed_lock():
    dockerfile = (ROOT / "backend" / "Dockerfile").read_text(encoding="utf-8")
    assert "--require-hashes --no-deps -r requirements.lock" in dockerfile
    assert "--hash=sha256:" in (ROOT / "backend" / "requirements.lock").read_text(encoding="utf-8")


def test_deploy_guards_tree_validates_env_and_waits_for_health():
    script = (ROOT / "deploy" / "deploy.sh").read_text(encoding="utf-8")
    assert "--allow-dirty" in script
    assert "status --porcelain" in script
    assert "studyai-api:rollback" in script
    assert "from app.core.config import get_settings; get_settings()" in script
    assert "--env-file /opt/studyai/.env" in script
    assert script.index("build --pull") < script.index("get_settings()") < script.index("up -d\n")
    assert "docker inspect" in script and "healthy" in script


def test_deploy_excludes_tooling_and_documentation_dirs():
    script = (ROOT / "deploy" / "deploy.sh").read_text(encoding="utf-8")
    excluded = set(re.findall(r"--exclude '([^']+)'", script))
    required = {
        ".agents", ".opencode", ".playwright-mcp", ".pytest_cache", ".serena", ".codex", ".pi",
        ".superpowers", "plans", "docs", "scp", ".claude", ".venv", "node_modules",
    }
    assert required <= excluded


def test_rollback_starts_the_previous_image_without_migrating():
    override = (ROOT / "deploy" / "docker-compose.rollback.yml").read_text(encoding="utf-8")
    assert "image: studyai-api:rollback" in override
    assert 'command: ["uvicorn", "main:app"' in override
    assert "alembic" not in override
    assert re.search(r"^\s+PAYMENT_GATEWAY: none$", override, re.M)
    assert "-f deploy/docker-compose.rollback.yml up -d --no-build api" in (ROOT / "deploy" / "deploy.sh").read_text()
