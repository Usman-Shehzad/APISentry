import pytest

from app.modules.fuzz import engine


def run(spec, target, **kw):
    kw.setdefault("examples", 8)  # the production default of 20 only makes the tests slower
    return engine.run(spec, target.url, **kw)


def by_kind(result):
    out = {}
    for d in result.drafts:
        out.setdefault(d.check_id, []).append(d)
    return out


def test_server_error_for_valid_input_is_reported_with_a_reproducible_request(spec, target):
    r = run(spec, target)
    errs = by_kind(r)[engine.SERVER_ERROR]
    assert len(errs) == 1 and errs[0].path == "/crash" and errs[0].method == "GET"
    ev = errs[0].evidence[0]
    assert ev.response_status == 500 and "/crash?limit=" in ev.request_url and ev.request_url.startswith(target.url)
    assert "curl -i" in ev.note
    limit = int(ev.request_url.split("limit=")[1])
    assert limit < 50  # the logged request really does fail against the server


def test_schema_violation_is_reported_once_per_operation(spec, target):
    r = run(spec, target)
    viol = by_kind(r)[engine.SCHEMA_VIOLATION]
    assert len(viol) == 1 and viol[0].path == "/shape" and viol[0].severity == "low"
    assert "oops" not in viol[0].title


def test_a_healthy_server_yields_no_findings(spec, target):
    target.crash = target.bad_shape = False
    assert run(spec, target).drafts == []


def test_only_get_and_head_are_ever_sent(spec, target):
    run(spec, target)
    assert {m for m, _, _ in target.log} <= {"GET", "HEAD"} and target.log


def test_volume_is_hard_capped_and_the_cap_is_reported(spec, target):
    target.crash = target.bad_shape = False
    r = run(spec, target, examples=5)
    cap = 2 * 5 * engine.REQUESTS_PER_EXAMPLE  # two operations
    assert 0 < r.requests <= cap + 20  # a scenario in flight when the cap is hit may add a few
    assert len(target.log) <= cap + 25 and (r.stopped == "request cap" or r.requests < cap)


def test_budget_stops_a_long_run(spec, target, monkeypatch):
    target.crash = target.bad_shape = False
    monkeypatch.setattr(engine, "MIN_BUDGET", 1)
    monkeypatch.setattr(engine, "REQUESTS_PER_EXAMPLE", 10_000)  # take the request cap out of the picture
    import time

    t = time.monotonic()
    r = run(spec, target, examples=50, budget=1)
    assert time.monotonic() - t < 15 and r.requests > 0


def test_header_is_sent_and_redirects_are_not_followed(make_spec, target):
    spec = make_spec({"/redirect": {"get": {"responses": {"302": {"description": "r"}}}}})
    run(spec, target, header=("Authorization", "Bearer tok-1"), who="as A")
    assert {a for _, _, a in target.log} == {"Bearer tok-1"}
    assert target.trap_log == []  # the redirect target was never contacted


def test_external_refs_are_refused_before_anything_is_loaded(spec, target):
    spec["paths"]["/shape"]["get"]["responses"]["200"]["content"]["application/json"]["schema"] = {"$ref": f"{target.trap_url}/schema.json"}
    with pytest.raises(engine.ExternalRefError):
        run(spec, target)
    assert target.trap_log == [] and target.log == []


def test_operation_cap_and_method_filter(make_spec):
    many = {f"/p{i:03d}": {"get": {"responses": {"200": {"description": "ok"}}}, "post": {"responses": {"200": {"description": "ok"}}}} for i in range(80)}
    labels = engine.operation_labels(make_spec(many))
    assert len(labels) == engine.MAX_OPERATIONS and all(label.startswith(("GET ", "HEAD ")) for label in labels)


def test_limits_are_clamped_and_empty_specs_do_nothing():
    r = engine.run({"openapi": "3.0.0", "info": {"title": "t", "version": "1"}, "paths": {}}, "http://127.0.0.1:9", examples=10_000, budget=10_000)
    assert r.operations == 0 and r.drafts == []
