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
