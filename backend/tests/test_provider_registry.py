"""Provider contracts must remain independently owned and fully registered."""

import pytest

from app.core.exceptions import ValidationError
from app.llm.provider_registry import PROVIDER_REGISTRY, get_provider_definition, provider_catalog
from app.models.llm_credential import LLMCredential, LLMProviderName


def test_registry_covers_exact_five_byok_providers():
    expected = {
        LLMProviderName.ANTHROPIC,
        LLMProviderName.OPENAI,
        LLMProviderName.GEMINI,
        LLMProviderName.DEEPSEEK,
        LLMProviderName.XAI,
    }
    assert set(PROVIDER_REGISTRY) == expected
    assert set(LLMProviderName) == expected
    assert all(definition.meta.provider == provider for provider, definition in PROVIDER_REGISTRY.items())


def test_catalog_is_derived_from_provider_owned_metadata():
    catalog = provider_catalog()

    assert len(catalog) == 5
    for meta in catalog.values():
        assert meta.supports_custom_base_url is False
        assert meta.requires_api_key is True

    assert catalog[LLMProviderName.ANTHROPIC].key_placeholder == "sk-ant-..."
    assert catalog[LLMProviderName.XAI].key_placeholder == "xai-..."
    assert catalog[LLMProviderName.GEMINI].key_placeholder == "AIza..."


def test_each_provider_resolves_its_own_request_contract():
    openai_def = get_provider_definition(LLMProviderName.OPENAI)
    assert openai_def.request_profile("o4-mini").token_limit_parameter == "max_completion_tokens"
    assert openai_def.request_profile("gpt-5").token_limit_parameter == "max_completion_tokens"
    assert openai_def.request_profile("gpt-5-mini").token_limit_parameter == "max_completion_tokens"
    assert openai_def.request_profile("gpt-4o-mini").token_limit_parameter == "max_tokens"

    xai_def = get_provider_definition(LLMProviderName.XAI)
    assert "reasoning_effort" not in xai_def.request_profile("grok-4.20-0309-non-reasoning").extra_parameters
    assert xai_def.request_profile("grok-4.3").extra_parameters["reasoning_effort"] == "low"
    assert xai_def.request_profile("grok-4.7").extra_parameters["reasoning_effort"] == "low"

    deepseek_def = get_provider_definition(LLMProviderName.DEEPSEEK)
    assert deepseek_def.request_profile("deepseek-flash").extra_parameters["thinking"] == {"type": "disabled"}


@pytest.mark.parametrize(
    ("provider", "expected_url"),
    [
        (LLMProviderName.ANTHROPIC, ""),
        (LLMProviderName.OPENAI, "https://api.openai.com/v1"),
        (LLMProviderName.GEMINI, "https://generativelanguage.googleapis.com/v1beta"),
        (LLMProviderName.DEEPSEEK, "https://api.deepseek.com"),
        (LLMProviderName.XAI, "https://api.x.ai/v1"),
    ],
)
def test_fixed_endpoint_provider_never_derives_its_runtime_url_from_a_draft(
    provider: LLMProviderName, expected_url: str
):
    definition = get_provider_definition(provider)
    credential = LLMCredential(
        user_id=1,
        provider=provider,
        encrypted_api_key="unused",
        base_url="https://untrusted.example/v1",
    )

    assert definition.effective_base_url(credential) == expected_url
    with pytest.raises(ValidationError):
        definition.validate_base_url("https://untrusted.example/v1")


def test_gemini_owns_a_native_fixed_endpoint_contract():
    definition = get_provider_definition(LLMProviderName.GEMINI)
    meta = definition.meta

    assert meta.default_base_url == "https://generativelanguage.googleapis.com/v1beta"
    assert meta.default_model == "gemini-3.8-flash"
    assert [(model.id, model.free) for model in meta.common_models] == [
        ("gemini-3.8-flash", True),
        ("gemini-4-hydrogen", False),
    ]
    assert meta.requires_api_key is True
    assert meta.supports_custom_base_url is False
    assert meta.supports_model_discovery is False
    assert meta.allows_custom_model is True

    profile = definition.request_profile(meta.default_model)
    assert profile.identifier == "gemini-3-generate-content"
    assert profile.token_limit_parameter == "maxOutputTokens"
    assert profile.requires_usage is False
    assert profile.json_response_kinds == frozenset(
        {"topic_analysis", "session_plan", "session_content", "assessment_grading"}
    )
    assert profile.payload_parameters("topic_analysis", 80) == {
        "thinkingConfig": {"thinkingLevel": "low"},
        "maxOutputTokens": 1104,
        "response_format": {"type": "json_object"},
    }
    assert definition.request_profile("gemini-3.1-pro-preview").identifier == (
        "gemini-3-pro-generate-content"
    )
    for base_model in ("gemma-4-26b-a4b-it", "gemini-2.5-flash", "tunedModels/biology-v2"):
        base_profile = definition.request_profile(base_model)
        assert base_profile.identifier == "gemini-generate-content"
        assert base_profile.payload_parameters("topic_analysis", 80) == {
            "maxOutputTokens": 80,
            "response_format": {"type": "json_object"},
        }
    definition.validate_model("tunedModels/biology-v2")


def test_existing_openai_profile_payload_shapes_remain_unchanged():
    definition = get_provider_definition(LLMProviderName.OPENAI)

    standard = definition.request_profile("gpt-4o-mini")
    assert standard.payload_parameters("quiz", 91) == {"max_tokens": 91}

    reasoning = definition.request_profile("o4-mini")
    assert reasoning.payload_parameters("quiz", 91) == {"max_completion_tokens": 91}

    gpt5 = definition.request_profile("gpt-5")
    assert gpt5.payload_parameters("quiz", 91) == {"max_completion_tokens": 91}
