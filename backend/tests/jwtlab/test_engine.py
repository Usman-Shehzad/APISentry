import time

import jwt
import pytest

from app.modules.findings.schemas import Severity
from app.modules.jwtlab import engine

NOW = 1_800_000_000
KEY = "x" * 40  # a strong, non-default secret


def make(claims=None, secret=KEY, alg="HS256", headers=None):
    base = {"sub": "42", "iat": NOW - 60, "exp": NOW + 900}
    return jwt.encode({**base, **(claims or {})}, secret, alg, headers=headers)


def checks(token, now=NOW):
    return {d.check_id: d for d in engine.analyze_token(token, now=now)[1]}


def test_healthy_token_only_has_the_informational_symmetric_note():
    found = checks(make())
    assert set(found) == {"jwt.symmetric_alg"} and found["jwt.symmetric_alg"].severity == Severity.info


def test_alg_none_is_critical():
    unsigned = engine._b64e(b'{"alg":"none","typ":"JWT"}') + "." + engine._b64e(b'{"sub":"1","exp":9999999999}') + "."
    assert checks(unsigned, now=NOW)["jwt.alg_none"].severity == Severity.critical


def test_default_example_secret_detected_but_strong_secret_is_not():
    assert checks(make(secret="secret"))["jwt.default_secret"].severity == Severity.critical
    assert "jwt.default_secret" not in checks(make())


def test_default_secret_check_is_a_tiny_fixed_list_not_a_cracker():
    assert len(engine.COMMON_DEFAULT_SECRETS) <= 10
    assert "jwt.default_secret" not in checks(make(secret="winter2024!"))


def test_expiry_checks():
    assert "jwt.no_expiry" in checks(jwt.encode({"sub": "1"}, KEY, "HS256"))
    assert "jwt.long_expiry" in checks(make({"exp": NOW + 90 * 86400}))
    assert "jwt.already_expired" in checks(make({"exp": NOW - 5}))
    assert "jwt.long_expiry" not in checks(make({"exp": NOW + 3600}))


def test_sensitive_and_pii_claims():
    found = checks(make({"password": "hunter", "email": "a@b.io", "role": "user"}))
    assert found["jwt.sensitive_claims"].severity == Severity.high
    assert "password" in found["jwt.sensitive_claims"].description and "email" not in found["jwt.sensitive_claims"].description
    assert "email" in found["jwt.pii_claims"].description


def test_path_like_kid_flagged_on_asymmetric_tokens_only():
    hdr = engine._b64e(b'{"alg":"RS256","kid":"../../keys/x"}')
    tok = hdr + "." + engine._b64e(b'{"sub":"1","exp":9999999999}') + "." + engine._b64e(b"sig")
    assert "jwt.kid_injection_shape" in checks(tok, now=NOW)
    assert "jwt.kid_injection_shape" not in checks(make(headers={"kid": "key-1"}))


@pytest.mark.parametrize("bad", ["", "abc", "a.b", "a.b.c.d", "!!!.@@@.###", "e30.e30"])
def test_undecodable_tokens_are_rejected(bad):
    with pytest.raises(engine.TokenError):
        engine.decode(bad)


def test_oversized_token_rejected():
    with pytest.raises(engine.TokenError):
        engine.decode("a." + "b" * engine.MAX_TOKEN_BYTES + ".c")


def test_tamper_variants_have_the_expected_shape():
    token = make()
    tok = engine.decode(token)
    none_tok = engine.decode(engine._variant_none_alg(tok))
    assert none_tok.header["alg"] == "none" and none_tok.signature == ""
    tampered = engine.decode(engine._variant_tampered_payload(tok))
    assert tampered.claims["sub"] == "0" and tampered.signature == tok.signature
    assert engine.decode(engine._variant_wrong_signature(tok)).claims == tok.claims


def test_default_secret_forgery_variant_is_only_built_for_default_secrets(monkeypatch):
    token = make(secret="secret")
    tok = engine.decode(token)
    sent = []

    class Client:
        def request(self, method, url, headers):
            sent.append(headers["Authorization"])
            raise engine.httpx.ConnectError("no network in unit test")

    out = engine.run_tamper_tests(Client(), "http://t.test", "GET", "/me", token, tok)
    assert [o.name for o in out][-1] == "forged with default secret" and len(sent) == 4
    out = engine.run_tamper_tests(Client(), "http://t.test", "GET", "/me", make(), engine.decode(make()))
    assert len(out) == 3


def test_tamper_never_runs_for_unsafe_methods_or_paths():
    tok = engine.decode(make())
    assert engine.run_tamper_tests(None, "http://t.test", "POST", "/x", "t", tok) == []
    assert engine.run_tamper_tests(None, "http://t.test", "GET", "/a/../b", "t", tok) == []
    assert time.time() > 0
