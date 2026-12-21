import json
from datetime import timedelta

import httpx
import pytest

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_verification_code,
    hash_password,
    hash_verification_code,
    verify_password,
    verify_verification_code,
)
from app.services.email_service import send_verification_email


def test_argon2_password_hashing_and_verification() -> None:
    hashed = hash_password("SuperSecret123!")
    assert hashed.startswith("$argon2")
    assert verify_password("SuperSecret123!", hashed) is True
    assert verify_password("WrongPassword", hashed) is False
    assert verify_password("SuperSecret123!", "not-a-valid-hash") is False


def test_jwt_access_and_refresh_tokens_enforced_by_type() -> None:
    user_id = "11111111-1111-1111-1111-111111111111"
    access = create_access_token(user_id)
    refresh = create_refresh_token(user_id)

    access_claims = decode_token(access, expected_type="access")
    assert access_claims["sub"] == user_id

    refresh_claims = decode_token(refresh, expected_type="refresh")
    assert refresh_claims["sub"] == user_id

    with pytest.raises(ValueError):
        decode_token(access, expected_type="refresh")

    with pytest.raises(ValueError):
        decode_token(refresh, expected_type="access")


def test_expired_jwt_token_is_rejected() -> None:
    expired = create_access_token("user-1", expires_delta=timedelta(seconds=-5))
    with pytest.raises(ValueError):
        decode_token(expired, expected_type="access")


async def test_verification_code_hashing_and_resend_email_delivery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    code = generate_verification_code()
    assert len(code) == 6
    assert code.isdigit()

    digest = hash_verification_code("User@Example.com", code)
    assert verify_verification_code("user@example.com", code, digest) is True
    assert verify_verification_code("other@example.com", code, digest) is False
    assert verify_verification_code("user@example.com", "000000", digest) is False

    sent_payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent_payloads.append(json.loads(request.content.decode("utf-8")))
        assert request.headers["authorization"] == "Bearer re_test_key"
        return httpx.Response(200, json={"id": "email_123"})

    monkeypatch.setenv("EMAIL_PROVIDER", "resend")
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    get_settings.cache_clear()
    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await send_verification_email(
                to_email="user@example.com",
                full_name="Test Candidate",
                code=code,
                language="es",
                http_client=client,
            )
    finally:
        get_settings.cache_clear()

    assert len(sent_payloads) == 1
    assert sent_payloads[0]["to"] == ["user@example.com"]
    assert code in sent_payloads[0]["subject"]


async def test_brevo_email_delivery_parses_sender_and_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent_payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent_payloads.append(json.loads(request.content.decode("utf-8")))
        assert request.headers["api-key"] == "xkeysib-test"
        return httpx.Response(201, json={"messageId": "<msg@brevo>"})

    monkeypatch.setenv("EMAIL_PROVIDER", "brevo")
    monkeypatch.setenv("BREVO_API_KEY", "xkeysib-test")
    monkeypatch.setenv("EMAIL_FROM", "Internship Radar <sender@gmail.com>")
    get_settings.cache_clear()
    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await send_verification_email(
                to_email="candidate@example.com",
                full_name="Candidate One",
                code="123456",
                language="en",
                http_client=client,
            )
    finally:
        get_settings.cache_clear()

    assert len(sent_payloads) == 1
    assert sent_payloads[0]["sender"] == {
        "name": "Internship Radar",
        "email": "sender@gmail.com",
    }
    assert sent_payloads[0]["to"] == [{"email": "candidate@example.com", "name": "Candidate One"}]
    assert "123456" in sent_payloads[0]["subject"]
