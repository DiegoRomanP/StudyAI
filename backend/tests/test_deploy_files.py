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


@pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("bash", "gpg", "openssl", "python3")),
    reason="bash, gpg, openssl and python3 are required",
)
def test_backup_is_encrypted_leaves_nothing_on_failure_and_keeps_secrets_out_of_argv(tmp_path):
    bin_dir, vm, local = tmp_path / "bin", tmp_path / "vm", tmp_path / "local"
    for directory in (bin_dir, vm, local):
        directory.mkdir()
    (vm / "gnupg").mkdir(mode=0o700)
    env_file = tmp_path / "server.env"
    env_file.write_text("DATABASE_URL=postgresql+psycopg://app:s3cr%40t@db.example:6543/postgres\n")
    stubs = {
        "ssh": f'shift; HOME={vm} GNUPGHOME={vm}/gnupg STUDYAI_ENV_FILE={env_file} exec bash -c "$1"',
        "crontab": f'if [ "$1" = -l ]; then cat {vm}/cron 2>/dev/null; else cat > {vm}/cron.new; mv {vm}/cron.new {vm}/cron; fi',
        "docker": f'echo "$@" > {vm}/argv; echo "$PGPASSWORD" > {vm}/pgpassword; echo PGDMP; exit "$(cat {vm}/status)"',
    }
    for name, body in stubs.items():
        (bin_dir / name).write_text(f"#!/usr/bin/env bash\n{body}\n")
        (bin_dir / name).chmod(0o755)

    def backup(status: int) -> int:
        (vm / "status").write_text(str(status))
        return subprocess.run(
            ["bash", str(ROOT / "deploy" / "backup-db.sh"), "user@host"],
            env={"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(local)}, capture_output=True,
        ).returncode

    backups = vm / "studyai-backups"
    assert backup(1) != 0
    assert list(backups.iterdir()) == []
    assert backup(0) == 0
    assert backup(0) == 0

    stored = list(backups.iterdir())
    passphrase = local / ".config" / "studyai" / "backup.pass"
    assert stored and all(f.name.endswith(".dump.gpg") and b"PGDMP" not in f.read_bytes() for f in stored)
    assert (stored[0].stat().st_mode & 0o777, backups.stat().st_mode & 0o777) == (0o600, 0o700)
    assert passphrase.stat().st_mode & 0o777 == 0o600
    assert "s3cr" not in (vm / "argv").read_text()
    assert (vm / "pgpassword").read_text().strip() == "s3cr@t"
    assert (vm / "cron").read_text().count("-mmin +41760 -delete") == 1
    secret = passphrase.read_text().strip().encode()
    assert not [f for f in vm.rglob("*") if f.is_file() and secret in f.read_bytes()]
