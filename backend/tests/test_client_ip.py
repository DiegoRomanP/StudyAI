"""Behind Cloudflare the visitor's IP comes in a header that only a verified edge request may set."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import pytest
from starlette.requests import Request

from app.api import deps
from app.core import rate_limit
from app.core.config import get_settings

WORKER = Path(__file__).resolve().parents[2] / "deploy" / "cloudflare-worker" / "api-proxy.js"
SECRET = "s" * 32


def _request(**headers: str) -> Request:
    raw = [(name.replace("_", "-").lower().encode(), value.encode()) for name, value in headers.items()]
    return Request({"type": "http", "headers": raw, "client": ("172.64.0.1", 443)})


def _seen_hosts(monkeypatch, secret: str, request: Request) -> list[str]:
    monkeypatch.setattr(get_settings(), "ORIGIN_VERIFY_SECRET", secret)
    monkeypatch.setattr(get_settings(), "AUTH_MODE", "supabase")
    seen: list[str] = []
    monkeypatch.setattr(rate_limit, "limit_ip", lambda bucket, host, limit, window: seen.append(host))
    monkeypatch.setattr(deps, "get_or_create_supabase_user", lambda db, claims, client_host: seen.append(client_host))
    rate_limit.rate_limit_by_ip("complaints", 5, 3600)(request)
    deps.get_current_user(request, SimpleNamespace(credentials="t"), None, SimpleNamespace(verify=lambda token: None))
    return seen


@pytest.mark.parametrize(
    ("secret", "headers", "expected"),
    [
        (SECRET, {"x_origin_verify": SECRET, "x_edge_client_ip": "203.0.113.7"}, "203.0.113.7"),
        (SECRET, {"x_origin_verify": "wrong", "x_edge_client_ip": "203.0.113.7"}, "172.64.0.1"),
        (SECRET, {"x_edge_client_ip": "203.0.113.7"}, "172.64.0.1"),
        ("", {"x_origin_verify": "", "x_edge_client_ip": "203.0.113.7"}, "172.64.0.1"),
        (SECRET, {"x_origin_verify": SECRET}, "172.64.0.1"),
    ],
)
def test_edge_client_ip_is_trusted_only_with_a_valid_origin_secret(monkeypatch, secret, headers, expected):
    assert _seen_hosts(monkeypatch, secret, _request(**headers)) == [expected, expected]


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
@pytest.mark.parametrize(("visitor", "expected"), [("203.0.113.7", "203.0.113.7"), (None, None)])
def test_worker_overwrites_the_client_ip_header(tmp_path, visitor, expected):
    module = tmp_path / "api-proxy.mjs"
    module.write_text(WORKER.read_text(encoding="utf-8"), encoding="utf-8")
    incoming = {"X-Edge-Client-IP": "6.6.6.6", **({"CF-Connecting-IP": visitor} if visitor else {})}
    script = f"""
    const worker = (await import({json.dumps(module.as_uri())})).default;
    globalThis.fetch = async (url, init) => new Response(JSON.stringify(init.headers.get("x-edge-client-ip")));
    const request = new Request("https://api.example/x", {{ headers: {json.dumps(incoming)} }});
    const response = await worker.fetch(request, {{ LAMBDA_FUNCTION_URL: "https://l.example/", ORIGIN_VERIFY_SECRET: "s" }});
    console.log(await response.text());
    """
    result = subprocess.run(["node", "--input-type=module", "-e", script], check=True, capture_output=True, text=True)
    assert json.loads(result.stdout) == expected
