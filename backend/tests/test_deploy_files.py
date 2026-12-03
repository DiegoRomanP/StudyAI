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
