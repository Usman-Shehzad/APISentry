from app.modules.findings.redaction import (
    REDACTED,
    redact_body,
    redact_headers,
    redact_url,
)

JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2lnbmF0dXJl"


def test_sensitive_headers_redacted_case_insensitively():
    out = redact_headers({"Authorization": f"Bearer {JWT}", "Cookie": "s=1", "Accept": "json", "X-Api-Key": "k"})
    assert out == {"Authorization": REDACTED, "Cookie": REDACTED, "Accept": "json", "X-Api-Key": REDACTED}


def test_none_passthrough():
    assert redact_headers(None) is None
    assert redact_body(None) is None
    assert redact_url(None) is None


def test_json_body_secret_keys_redacted_recursively():
    body = '{"user": {"email": "a@b.io", "password": "hunter2", "profile": {"access_token": "abc"}}, "items": [{"api_key": "k", "id": 5}]}'
    out = redact_body(body)
    assert "hunter2" not in out and "abc" not in out and '"k"' not in out
    assert "a@b.io" in out and '"id": 5' in out
    assert out.count(REDACTED) == 3


def test_jwt_and_bearer_scrubbed_from_values_and_plain_text():
    assert JWT not in redact_body(f'{{"note": "token was {JWT}"}}')
    out = redact_body(f"Authorization: Bearer abcdefghijklmnop and {JWT}")
    assert "abcdefghijklmnop" not in out and JWT not in out


def test_nested_containers_under_sensitive_key_are_still_walked():
    out = redact_body('{"credentials": {"user": "u", "password": "p"}}')
    assert '"p"' not in out and '"u"' in out


def test_large_body_truncated():
    out = redact_body("x" * 50_000)
    assert len(out) < 21_000 and out.endswith("[truncated]")


def test_url_sensitive_query_params_masked():
    out = redact_url("http://x.io/a?id=5&access_token=SECRET&api_key=K#f")
    assert "SECRET" not in out and "=K" not in out and "id=5" in out
