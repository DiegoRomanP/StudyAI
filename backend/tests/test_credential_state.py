"""Verification evidence must track the exact request profile in use."""

from dataclasses import replace
from datetime import UTC, datetime

from app.llm.credential_state import is_verified, verification_fingerprint
from app.llm.provider_registry import get_provider_definition
from app.llm.providers.openai import OPENAI_O_SERIES_PROFILE
from app.models.llm_credential import LLMCredential, LLMProviderName


def test_request_profile_version_change_invalidates_verification(monkeypatch):
    credential = LLMCredential(
        user_id=1,
        provider=LLMProviderName.OPENAI,
        encrypted_api_key="unused",
        model="o4-mini",
        config_revision=1,
        verified_revision=1,
        verified_at=datetime.now(UTC),
    )
    credential.verified_fingerprint = verification_fingerprint(credential)

    assert is_verified(credential) is True

    monkeypatch.setattr(
        "app.llm.providers.openai.OPENAI_O_SERIES_PROFILE",
        replace(OPENAI_O_SERIES_PROFILE, version="v3"),
    )

    assert is_verified(credential) is False


def test_gemma_verification_contract_survives_the_gemini_3_profiles():
    definition = get_provider_definition(LLMProviderName.GEMINI)

    assert definition.verification_contract("gemma-4-26b-a4b-it") == (
        "v1",
        "gemini-generate-content",
        "v1",
    )
    assert "gemini-generate-content" not in definition.verification_contract("gemini-3.8-flash")
