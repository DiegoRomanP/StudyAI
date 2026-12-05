"""xAI Grok provider contract and reasoning request profile."""

from __future__ import annotations

from types import MappingProxyType

from app.llm.providers.base import ModelOption, ProviderMeta
from app.llm.providers.openai_compatible import StandardChatDefinition
from app.llm.request_profiles import RequestProfile, STANDARD_CHAT_PROFILE
from app.models.llm_credential import LLMProviderName

XAI_NON_REASONING_PROFILE = STANDARD_CHAT_PROFILE

XAI_REASONING_PROFILE = RequestProfile(
    identifier="xai-reasoning",
    version="v1",
    token_limit_parameter="max_tokens",
    test_max_tokens=256,
    extra_parameters=MappingProxyType({"reasoning_effort": "low"}),
)


class XAIDefinition(StandardChatDefinition):
    """xAI Grok provider definition backed by the standard chat endpoint."""

    meta = ProviderMeta(
        provider=LLMProviderName.XAI,
        label="xAI (Grok)",
        default_base_url="https://api.x.ai/v1",
        requires_model_selection=True,
        default_model="grok-4.20-0309-non-reasoning",
        common_models=(
            ModelOption("grok-4.20-0309-non-reasoning"),
            ModelOption("grok-4.3"),
            ModelOption("grok-4.7"),
        ),
        requires_api_key=True,
        supports_model_discovery=False,
        supports_custom_base_url=False,
        allows_custom_model=True,
        key_placeholder="xai-...",
    )

    def request_profile(self, model: str) -> RequestProfile:
        if model.strip().casefold().endswith("-non-reasoning"):
            return XAI_NON_REASONING_PROFILE
        return XAI_REASONING_PROFILE


definition = XAIDefinition()
