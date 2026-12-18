from datetime import timedelta

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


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

    try:
        decode_token(access, expected_type="refresh")
        raise AssertionError("Access token should not validate as refresh token")
    except ValueError:
        pass

    try:
        decode_token(refresh, expected_type="access")
        raise AssertionError("Refresh token should not validate as access token")
    except ValueError:
        pass


def test_expired_jwt_token_is_rejected() -> None:
    expired = create_access_token("user-1", expires_delta=timedelta(seconds=-5))
    try:
        decode_token(expired, expected_type="access")
        raise AssertionError("Expired token must be rejected")
    except ValueError:
        pass
