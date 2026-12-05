"""Contract tests for the xAI Grok provider."""

from __future__ import annotations

import json
import traceback

import httpx
import pytest
import respx

from app.core.config import LLMCallPolicy
from app.core.exceptions import LLMError, ValidationError
from app.llm.openai_compatible_provider import OpenAICompatibleProvider
from app.llm.provider_registry import get_provider_definition
from app.llm.providers.xai import (
    XAI_NON_REASONING_PROFILE,
    XAI_REASONING_PROFILE,
    definition as xai_definition,
)
from app.models.llm_credential import LLMCredential, LLMProviderName

BASE_URL = "https://api.x.ai/v1"
CHAT_URL = f"{BASE_URL}/chat/completions"


def _credential(*, model: str = "grok-4.20-0309-non-reasoning", base_url: str = "") -> LLMCredential:
    return LLMCredential(
        user_id=1,
        provider=LLMProviderName.XAI,
        encrypted_api_key="unused",
        model=model,
        base_url=base_url,
    )


def _success(content: str = "ok") -> dict:
    return {
        "choices": [{"finish_reason": "stop", "message": {"content": content}}],
        "usage": {"prompt_tokens": 4, "completion_tokens": 2, "total_tokens": 6},
    }


def _policy() -> LLMCallPolicy:
    return LLMCallPolicy(
        connect_timeout_seconds=1.0,
        read_timeout_seconds=1.0,
        total_budget_seconds=2.0,
        max_attempts=1,
        max_rate_limit_retries=0,
    )


def test_xai_metadata_and_fixed_endpoint_contract():
    definition = get_provider_definition(LLMProviderName.XAI)
    meta = definition.meta

    assert meta.provider == LLMProviderName.XAI
    assert meta.label == "xAI (Grok)"
    assert meta.default_base_url == BASE_URL
    assert meta.supports_custom_base_url is False
    assert meta.requires_api_key is True
    assert meta.supports_model_discovery is False
    assert meta.allows_custom_model is True
    assert meta.key_placeholder == "xai-..."
    assert meta.default_model == "grok-4.20-0309-non-reasoning"
    assert [m.id for m in meta.common_models] == [
        "grok-4.20-0309-non-reasoning",
        "grok-4.3",
        "grok-4.7",
    ]
    assert definition.effective_base_url(_credential(base_url="https://attacker.example/v1")) == BASE_URL
    with pytest.raises(ValidationError):
        definition.validate_base_url("https://attacker.example/v1")


def test_xai_selects_profile_based_on_non_reasoning_suffix():
    non_reasoning = xai_definition.request_profile("grok-4.20-0309-non-reasoning")
    assert non_reasoning == XAI_NON_REASONING_PROFILE
    assert non_reasoning.test_max_tokens == 32
    assert non_reasoning.payload_parameters("quiz", 120) == {"max_tokens": 120}

    for model in ("grok-4.3", "grok-4.7", "grok-custom"):
        reasoning = xai_definition.request_profile(model)
        assert reasoning == XAI_REASONING_PROFILE
        assert reasoning.test_max_tokens == 256
        assert reasoning.payload_parameters("quiz", 120) == {
            "reasoning_effort": "low",
            "max_tokens": 120,
        }


@respx.mock
def test_xai_provider_sends_expected_payloads_for_non_reasoning_and_reasoning():
    route = respx.post(CHAT_URL).mock(return_value=httpx.Response(200, json=_success("respuesta")))

    non_reasoning_provider = xai_definition.build_provider(
        _credential(model="grok-4.20-0309-non-reasoning"),
        api_key="xai-secret-key",
        model="grok-4.20-0309-non-reasoning",
    )
    reasoning_provider = xai_definition.build_provider(
        _credential(model="grok-4.3"),
        api_key="xai-secret-key",
        model="grok-4.3",
    )
    try:
        assert isinstance(non_reasoning_provider, OpenAICompatibleProvider)
        assert non_reasoning_provider.complete(kind="quiz", system="sys", prompt="hi", max_tokens=200) == "respuesta"
        non_reasoning_provider.test_connection()
        reasoning_provider.complete(kind="quiz", system="sys", prompt="hi", max_tokens=200)
        reasoning_provider.test_connection()
    finally:
        non_reasoning_provider.close()
        reasoning_provider.close()

    assert route.calls[0].request.headers["Authorization"] == "Bearer xai-secret-key"
    p0 = json.loads(route.calls[0].request.content)
    p1 = json.loads(route.calls[1].request.content)
    p2 = json.loads(route.calls[2].request.content)
    p3 = json.loads(route.calls[3].request.content)

    assert p0["max_tokens"] == 200
    assert "reasoning_effort" not in p0
    assert p1["max_tokens"] == 32
    assert "reasoning_effort" not in p1
    assert p2["max_tokens"] == 200
    assert p2["reasoning_effort"] == "low"
    assert p3["max_tokens"] == 256
    assert p3["reasoning_effort"] == "low"


@pytest.mark.parametrize(
    ("status", "body", "expected_code"),
    [
        (401, {"error": {"message": "bad xai-secret-key"}}, "LLM_AUTHENTICATION_FAILED"),
        (402, {"error": {"message": "billing needed"}}, "LLM_QUOTA_EXHAUSTED"),
        (429, {"error": {"code": "insufficient_quota"}}, "LLM_QUOTA_EXHAUSTED"),
        (429, {"error": {"message": "slow down"}}, "LLM_RATE_LIMITED"),
        (503, {"error": {"message": "overloaded"}}, "LLM_PROVIDER_UNAVAILABLE"),
    ],
)
@respx.mock
def test_xai_maps_upstream_errors_without_leaking_bodies_or_keys(status, body, expected_code):
    respx.post(CHAT_URL).mock(return_value=httpx.Response(status, json=body))
    provider = OpenAICompatibleProvider(
        base_url=BASE_URL,
        api_key="xai-secret-key",
        model="grok-4.3",
        request_profile=xai_definition.request_profile("grok-4.3"),
        generation_policy=_policy(),
        test_policy=_policy(),
        provider="XAI",
    )
    try:
        with pytest.raises(LLMError) as exc_info:
            provider.complete(kind="quiz", system="sys", prompt="secret-prompt")
    finally:
        provider.close()

    rendered = "".join(traceback.format_exception(exc_info.value))
    assert exc_info.value.code == expected_code
    assert exc_info.value.provider == "XAI"
    assert "xai-secret-key" not in rendered
    assert "billing needed" not in rendered
    assert "overloaded" not in rendered
