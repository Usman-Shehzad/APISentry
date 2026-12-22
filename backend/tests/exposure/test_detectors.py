import json

import pytest

from app.modules.exposure import detectors as d

JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2lnbmF0dXJlLXBhcnQ"


def kinds(body):
    return {k for k, _ in d.scan_body(body).hits}


@pytest.mark.parametrize("n,ok", [("4111111111111111", True), ("5500005555555559", True), ("378282246310005", True),
                                  ("4111111111111112", False), ("1234567812345678", False), ("0000000000000000", False)])  # fmt: skip
def test_luhn(n, ok):
    assert d.luhn_ok(n) is ok


def test_masks_every_kind_and_never_keeps_the_raw_value():
    body = json.dumps({
        "user": {"email": "jane.doe@example.com", "mobile": "+1 415 555 0132", "phone": "0044 7911 123456"},
        "card": "4111 1111 1111 1111", "key": "AKIAIOSFODNN7EXAMPLE", "pw": "x", "password": "hunter2hunter2",
        "session": JWT, "note": "see -----BEGIN RSA PRIVATE KEY-----\nMIIEow\n-----END RSA PRIVATE KEY-----",
    })  # fmt: skip
    r = d.scan_body(body)
    assert {"email", "phone", "card_number", "cloud_key", "password_field", "jwt", "private_key"} <= set(r.kinds)
    for raw in ["jane.doe", "415 555 0132", "7911 123456", "4111 1111 1111 1111", "AKIAIOSFODNN7EXAMPLE", "hunter2hunter2",
                JWT, "MIIEow"]:  # fmt: skip
        assert raw not in r.masked, raw
    assert "j***@example.com" in r.masked and "1111" in r.masked  # card keeps its last four digits


def test_reports_field_paths_not_values():
    r = d.scan_body(json.dumps({"items": [{"owner": {"email": "a@b.co"}}, {"owner": {"email": "c@d.co"}}]}))
    assert d.dedupe_paths(r.hits) == {"email": ["items[].owner.email"]} and r.kinds == {"email": 2}


@pytest.mark.parametrize(
    "body",
    [
        {"id": 4111111111111112, "created": 1735689600, "count": 1234567890123},
        {"version": "1.2.3.4", "ip": "10.0.0.1", "ratio": "3.14159265358979"},
        {"token_type": "Bearer", "expires_in": 3600, "password_policy": "min 12 chars", "password_required": True},
        {"order": "2024-05-06T10:11:12Z", "phone_verified": True, "uuid": "123e4567-e89b-12d3-a456-426614174000"},
        {"password": ""},
    ],
)
def test_ordinary_values_are_not_flagged(body):
    assert kinds(json.dumps(body)) == set()


def test_phone_needs_a_phone_field_or_international_format():
    assert kinds(json.dumps({"order_no": "4155550132"})) == set()  # bare digits, not a phone field
    assert kinds(json.dumps({"phone": "4155550132"})) == {"phone"}
    assert kinds(json.dumps({"note": "call +44 7911 123456 now"})) == {"phone"}


def test_non_json_bodies_are_scanned_as_text():
    r = d.scan_body("Contact admin@corp.example or use key AKIAIOSFODNN7EXAMPLE")
    assert set(r.kinds) == {"email", "cloud_key"} and "admin@corp" not in r.masked and "AKIAIOSFODNN7" not in r.masked


def test_deep_or_huge_structures_do_not_crash():
    deep = "[" * 500 + "1" + "]" * 500
    d.scan_body(deep)
    many = json.dumps({"emails": [f"u{i}@example.com" for i in range(2000)]})
    assert len(d.scan_body(many).hits) == d.MAX_HITS  # scanning stops at the cap


def test_a_secret_named_field_holding_a_live_key_is_classified_by_its_value():
    r = d.scan_body(json.dumps({"api_key": "sk_live_abcdefghijklmnop1234", "password": "hunter2hunter2"}))
    assert sorted(r.kinds) == ["cloud_key", "password_field"] and "sk_live" not in r.masked and "hunter2" not in r.masked
