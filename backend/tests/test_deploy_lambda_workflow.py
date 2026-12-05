"""The post-deploy check must hit the new Function URL, not the domain Lightsail may still serve."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "deploy-lambda.yml"
SECRET = "origin-secret-" + "x" * 32


@pytest.mark.parametrize(("without_header", "passes"), [("403", True), ("200", False)])
def test_health_step_checks_the_function_url_with_and_without_the_secret(tmp_path, without_header, passes):
    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["deploy"]["steps"]
    script = next(step for step in steps if step.get("name") == "Verify health endpoint")["run"]
    log = tmp_path / "curl.log"
    fakes = {
        "aws": 'echo "https://fn.lambda-url.us-east-1.on.aws/"',
        "curl": f'''echo "$@" >> {log}
case "$*" in *@-*) grep -qx "X-Origin-Verify: {SECRET}" && printf 200 || printf 403;; *) printf {without_header};; esac''',
    }
    for name, body in fakes.items():
        (tmp_path / name).write_text(f"#!/bin/sh\n{body}\n")
        (tmp_path / name).chmod(0o755)

    result = subprocess.run(
        ["bash", "-eo", "pipefail", "-c", script],
        env={"PATH": f"{tmp_path}:{os.environ['PATH']}", "ORIGIN_VERIFY_SECRET": SECRET, "STACK_NAME": "s"},
        capture_output=True, text=True,
    )

    assert (result.returncode == 0) is passes, result.stderr
    calls = log.read_text()
    assert "https://fn.lambda-url.us-east-1.on.aws/health/db" in calls and "studyinflow" not in calls
    assert SECRET not in calls + result.stdout + result.stderr
