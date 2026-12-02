import copy

import pytest

from app.modules.openapi.parser import SpecError, parse_spec
from tests.openapi.specs import OPENAPI3, SWAGGER2_YAML, as_bytes


def _ops(parsed):
    return {(o.method, o.path): o.auth_required for o in parsed.operations}


def test_openapi3_json():
    p = parse_spec(as_bytes(OPENAPI3))
    assert (p.spec_version, p.title, p.version) == ("3.0.3", "Shop API", "1.2.0")
    assert p.servers == ["https://api.shop.io/v1"]
    assert p.security_schemes == {"bearerAuth": "http"}
    assert _ops(p) == {
        ("GET", "/users/{id}/orders"): True,  # inherits global security
        ("POST", "/users/{id}/orders"): True,
        ("GET", "/health"): False,  # security: [] overrides global
        ("GET", "/maybe"): False,  # {} entry = anonymous allowed
    }


def test_path_level_parameters_are_not_operations():
    assert len(parse_spec(as_bytes(OPENAPI3)).operations) == 4


def test_swagger2_yaml():
    p = parse_spec(SWAGGER2_YAML)
    assert p.spec_version == "2.0"
    assert p.servers == ["https://legacy.example.com/api"]
    assert p.security_schemes == {"key": "apiKey"}
    assert _ops(p) == {("GET", "/items"): True, ("DELETE", "/items"): False}


def test_no_global_security_means_public():
    doc = copy.deepcopy(OPENAPI3)
    del doc["security"]
    assert _ops(parse_spec(as_bytes(doc)))[("GET", "/users/{id}/orders")] is False


def test_invalid_paths_are_skipped_not_fatal():
    doc = copy.deepcopy(OPENAPI3)
    doc["paths"]["no-slash"] = {"get": {}}
    doc["paths"]["/q?x=1"] = {"get": {}}
    p = parse_spec(as_bytes(doc))
    assert len(p.skipped) == 2
    assert len(p.operations) == 4


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"\xff\xfe\x00",
        b"[1, 2]",
        b"just text: [unclosed",
        b'{"info": {}}',  # no openapi/swagger field
        b'{"openapi": "2.5", "paths": {}}',
        b'{"openapi": "3.0.0", "info": {}}',  # no paths
        b'{"openapi": "3.0.0", "paths": {}}',  # no operations
    ],
)
def test_rejects_invalid_documents(raw):
    with pytest.raises(SpecError):
        parse_spec(raw)
