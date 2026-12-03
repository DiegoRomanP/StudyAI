import socket

import httpx
import pytest

from app.core.exceptions import LLMError, ValidationError
from app.core.url_safety import assert_safe_outbound_url, is_public_ip
from app.llm.openai_compatible_provider import OpenAICompatibleProvider
from app.llm.request_profiles import STANDARD_CHAT_PROFILE


def _resolving_to(ip: str):
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    return lambda host, port: [(family, socket.SOCK_STREAM, 6, "", (ip, 0))]


@pytest.mark.parametrize(
    "ip",
    [
        "100.64.0.1",
        "64:ff9b::a9fe:a9fe",
        "64:ff9b:1::a00:1",
        "::ffff:10.0.0.1",
        "2002:0a00:0001::",
        "2001:0:4136:e378:8000:63bf:f5ff:fffe",
        "192.0.0.8",
        "fc00::1",
    ],
)
def test_rejects_non_global_addresses(monkeypatch, ip):
    monkeypatch.setattr(socket, "getaddrinfo", _resolving_to(ip))
    with pytest.raises(ValidationError):
        assert_safe_outbound_url("https://llm.example.com")


def test_accepts_global_address(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _resolving_to("8.8.8.8"))
    assert_safe_outbound_url("https://llm.example.com")
    assert is_public_ip("2001:4860:4860::8888")


class _Stream:
    def __init__(self, ip: str) -> None:
        self._ip = ip

    def get_extra_info(self, name: str):
        return (self._ip, 443) if name == "server_addr" else None


class _PeerTransport(httpx.AsyncBaseTransport):
    def __init__(self, ip: str) -> None:
        self.ip = ip

    async def handle_async_request(self, request):
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            },
            extensions={"network_stream": _Stream(self.ip)},
        )


def _provider_with_peer(ip: str, **kwargs) -> OpenAICompatibleProvider:
    provider = OpenAICompatibleProvider(
        base_url="https://llm.example.com/v1",
        api_key="test-key",
        model="m",
        request_profile=STANDARD_CHAT_PROFILE,
        max_retries=1,
        **kwargs,
    )
    hooks = provider._client.event_hooks
    provider._client = httpx.AsyncClient(
        base_url="https://llm.example.com/v1", transport=_PeerTransport(ip), event_hooks=hooks
    )
    return provider


def test_response_hook_rejects_non_global_peer():
    with pytest.raises(LLMError):
        _provider_with_peer("10.0.0.1").complete(kind="test", system="s", prompt="p")


def test_response_hook_allows_global_peer():
    assert _provider_with_peer("8.8.8.8").complete(kind="test", system="s", prompt="p") == "ok"


def test_private_peers_allowed_when_opted_in():
    provider = _provider_with_peer("127.0.0.1", allow_private_peers=True)
    assert provider.complete(kind="test", system="s", prompt="p") == "ok"
