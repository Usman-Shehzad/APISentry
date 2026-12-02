from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import settings
from app.modules.accounts import security


def test_password_hash_roundtrip_and_salting():
    h1, h2 = security.hash_password("a-long-password"), security.hash_password("a-long-password")
    assert h1 != h2 and h1.startswith("$argon2")
    assert security.verify_password("a-long-password", h1)
    assert not security.verify_password("wrong-password", h1)


def test_verify_password_with_unknown_user_is_false_even_for_dummy_password():
    assert security.verify_password("anything", None) is False
    assert security.verify_password("not-a-real-password", None) is False


def test_verify_password_garbage_hash_is_false():
    assert security.verify_password("x", "not-a-hash") is False


def test_access_token_roundtrip():
    token, lifetime = security.create_access_token(42)
    assert security.decode_access_token(token) == 42
    assert lifetime == settings.access_token_minutes * 60


def test_expired_token_rejected():
    token, _ = security.create_access_token(1, now=datetime.now(UTC) - timedelta(hours=1))
    assert security.decode_access_token(token) is None


def test_tampered_wrong_key_and_alg_none_rejected():
    token, _ = security.create_access_token(1)
    assert security.decode_access_token(token[:-2] + "xx") is None
    forged = jwt.encode({"sub": "1", "typ": "access", "iat": 1, "exp": 9999999999}, "other-key", algorithm="HS256")
    assert security.decode_access_token(forged) is None
    unsigned = jwt.encode({"sub": "1", "typ": "access", "iat": 1, "exp": 9999999999}, None, algorithm="none")
    assert security.decode_access_token(unsigned) is None


def test_non_access_and_malformed_tokens_rejected():
    other = jwt.encode(
        {"sub": "1", "typ": "refresh", "iat": 1, "exp": 9999999999}, settings.secret_key, algorithm="HS256"
    )
    missing_exp = jwt.encode({"sub": "1", "typ": "access"}, settings.secret_key, algorithm="HS256")
    for bad in [other, missing_exp, "", "abc", "a.b.c"]:
        assert security.decode_access_token(bad) is None


def test_refresh_tokens_are_random_and_hashed():
    t1, h1 = security.new_refresh_token()
    t2, _ = security.new_refresh_token()
    assert t1 != t2 and h1 == security.hash_token(t1) and t1 not in h1 and len(h1) == 64
