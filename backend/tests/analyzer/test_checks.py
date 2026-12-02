import pytest

from app.modules.analyzer.checks import analyze_spec
from app.modules.findings.schemas import Severity
from app.modules.openapi.parser import parse_spec
from tests.analyzer import specs


def run(doc: dict):
    return analyze_spec(parse_spec(specs.raw(doc)))


def by_check(drafts, check_id):
    return [d for d in drafts if d.check_id == check_id]


@pytest.fixture(scope="module")
def weak():
    return run(specs.VULNERABLE)


def test_clean_spec_has_no_findings():
    assert run(specs.CLEAN) == []


def test_missing_auth_severity_depends_on_the_operation(weak):
    by_path = {(d.method, d.path): d for d in by_check(weak, "spec.no_auth")}
    assert by_path[("DELETE", "/admin/purge")].severity == Severity.high  # destructive and anonymous
    assert by_path[("GET", "/products")].severity == Severity.medium
    # Sign-in and health are expected to be anonymous: informational only.
    assert by_path[("POST", "/login")].severity == Severity.info
    assert by_path[("GET", "/health")].severity == Severity.info
    assert ("GET", "/users/{userId}") not in by_path  # inherits the global requirement


def test_spec_with_no_security_at_all_is_one_api_level_finding():
    drafts = run(specs.NO_SECURITY_AT_ALL)
    (finding,) = by_check(drafts, "spec.no_security_scheme")
    assert finding.severity == Severity.high and finding.method is None
    assert by_check(drafts, "spec.no_auth") == []  # no flood of per-operation findings


def test_plain_http_servers_flagged_but_localhost_is_not(weak):
    (finding,) = by_check(weak, "spec.non_tls_server")
    assert "api.example.com" in finding.title and finding.severity == Severity.high
    assert finding.owasp_category == "API8:2023"


def test_swagger2_schemes_are_checked():
    (finding,) = by_check(run(specs.SWAGGER2), "spec.non_tls_server")
    assert finding.title.startswith("Server http://old.example.com")


def test_sensitive_response_fields_found_through_refs_without_false_matches(weak):
    (finding,) = by_check(weak, "spec.sensitive_response")
    assert finding.path == "/users/{userId}" and finding.severity == Severity.high
    assert "password_hash" in finding.description and "ssn" in finding.description
    assert "classname" not in finding.description  # "ssn" inside a word is not a match
    assert finding.owasp_category == "API3:2023"


def test_token_returned_by_login_is_not_flagged(weak):
    assert all(d.path != "/login" for d in by_check(weak, "spec.sensitive_response"))


def test_token_on_a_non_auth_endpoint_is_flagged():
    doc = {
        "openapi": "3.0.0", "info": {"title": "t", "version": "1"}, "security": [{"b": []}],
        "components": {"securitySchemes": specs.BEARER},
        "paths": {"/profile": {"get": {"responses": specs._ok({"type": "object", "properties": {"apiToken": {"type": "string"}}})}}},
    }  # fmt: skip
    (finding,) = by_check(run(doc), "spec.sensitive_response")
    assert finding.severity == Severity.medium


def test_swagger2_response_schema_is_inspected():
    (finding,) = by_check(run(specs.SWAGGER2), "spec.sensitive_response")
    assert "secret" in finding.description


def test_bola_candidates_only_for_secured_id_operations(weak):
    (finding,) = by_check(weak, "spec.bola_candidate")
    assert (finding.method, finding.path, finding.discriminator) == ("GET", "/users/{userId}", "userId")
    assert finding.severity == Severity.low and finding.owasp_category == "API1:2023"
    assert "not a confirmed vulnerability" in finding.description


def test_bola_candidate_in_swagger2_path_parameter():
    found = by_check(run(specs.SWAGGER2), "spec.bola_candidate")
    assert sorted((d.method, d.discriminator) for d in found) == [("GET", "petId"), ("POST", "petId")]


def test_unbounded_inputs_are_one_aggregated_finding(weak):
    (finding,) = by_check(weak, "spec.unbounded_inputs")
    assert finding.method is None and finding.severity == Severity.low
    assert "POST /orders" in finding.description and "note" in finding.description
    assert "items" in finding.description


def test_swagger2_body_parameters_count_as_request_schemas():
    (finding,) = by_check(run(specs.SWAGGER2), "spec.unbounded_inputs")
    assert "bio" in finding.description


def test_missing_error_responses_are_aggregated(weak):
    (no401,) = by_check(weak, "spec.missing_401")
    assert "GET /users/{userId}" in no401.description and "POST /orders" not in no401.description
    (no403,) = by_check(weak, "spec.missing_403")
    assert "GET /users/{userId}" in no403.description
    (no429,) = by_check(weak, "spec.no_rate_limit_documented")
    assert no429.severity == Severity.low


def test_default_response_covers_error_codes():
    # Swagger fixture: POST declares `default`, which covers 401/403/429 for that operation.
    drafts = run(specs.SWAGGER2)
    assert "POST /pets/{petId}" not in " ".join(d.description for d in by_check(drafts, "spec.missing_401"))


def test_every_finding_is_a_suspicion_not_a_certainty(weak):
    assert all(d.confidence.value in {"low", "medium", "high"} for d in weak)
    assert all(d.check_id.startswith("spec.") and d.owasp_category for d in weak)
    # Heuristic checks never claim high confidence; only the plain-HTTP check is directly observable.
    assert {d.check_id for d in weak if d.confidence.value == "high"} == {"spec.non_tls_server"}


def test_fingerprint_inputs_are_stable_across_runs():
    first = [(d.check_id, d.method, d.path, d.discriminator) for d in run(specs.VULNERABLE)]
    second = [(d.check_id, d.method, d.path, d.discriminator) for d in run(specs.VULNERABLE)]
    assert first == second


def test_deeply_nested_and_cyclic_schemas_do_not_hang_or_crash():
    node: dict = {"type": "string"}
    for _ in range(50):
        node = {"type": "object", "properties": {"n": node}}
    doc = {
        "openapi": "3.0.0", "info": {"title": "t", "version": "1"}, "security": [{"b": []}],
        "components": {"securitySchemes": specs.BEARER, "schemas": {"A": {"properties": {"a": {"$ref": "#/components/schemas/A"}}}}},
        "paths": {"/x": {"post": {"requestBody": {"content": {"application/json": {"schema": node}}}, "responses": specs._ok({"$ref": "#/components/schemas/A"})}}},
    }  # fmt: skip
    assert isinstance(run(doc), list)


def test_broken_references_are_tolerated():
    doc = {
        "openapi": "3.0.0", "info": {"title": "t", "version": "1"}, "security": [{"b": []}],
        "components": {"securitySchemes": specs.BEARER},
        "paths": {"/x": {"get": {"responses": specs._ok({"$ref": "#/components/schemas/Missing"})}}},
    }  # fmt: skip
    assert isinstance(run(doc), list)
