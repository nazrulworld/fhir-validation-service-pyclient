"""Feature 002 (issue #22): package admin scenarios on sync and async clients.

``packages.list()``, ``contexts.get()`` and ``packages.delete()`` need FHIR Validation Service
1.1. Every test runs on ``Client`` and ``AsyncClient`` through the parametrized ``client``
fixture.
"""

from __future__ import annotations

import json

import httpx
import pytest

from fvs_client import (
    APIError,
    AuthenticationError,
    BadRequestError,
    Client,
    ConflictError,
    ContextInfo,
    FhirVersion,
    FVSConnectionError,
    InputError,
    NotFoundError,
    PackageInUseError,
    PackageList,
    PackageSource,
    PermissionDeniedError,
    ProblemType,
    RawResponse,
    ServerError,
    ServiceUnavailableError,
)
from tests.conftest import MockRouter
from tests.fixtures import load, load_json

PROBLEM = "application/problem+json"


def _problem(router: MockRouter, method: str, path: str, status: int, name: str) -> None:
    router.add(method, path, status, content=load(f"problems/{name}.json"), content_type=PROBLEM)


# --------------------------------------------------------------------------- US1 packages.list


def test_us1_1_list_returns_every_package(client: Client, mock_router: MockRouter) -> None:
    mock_router.add("GET", "/igs", json=load_json("admin/package_list.json"))
    result = client.packages.list()
    assert isinstance(result, PackageList)
    assert [(p.name, p.version, p.source, p.size, p.owner, p.shareable) for p in result] == [
        ("hl7.fhir.uv.ips", "1.1.0", PackageSource.DOWNLOADED, 1048576, "acme", True),
        ("my.ig", "1.9.0", PackageSource.UPLOADED, 2048, "acme", False),
        ("my.ig", "1.10.0", PackageSource.UNKNOWN, 4096, "system", True),
    ]
    assert result.meta.request_id == "req-1"
    request = mock_router.last
    assert (request.method, request.url.path) == ("GET", "/igs")


def test_us1_2_unknown_source_is_kept(client: Client, mock_router: MockRouter) -> None:
    body = {"packages": [{"name": "a", "version": "1.0.0", "source": "mirrored", "size": 1}]}
    mock_router.add("GET", "/igs", json=body)
    (only,) = client.packages.list()
    assert only.source == "mirrored"


def test_us1_3_empty_list(client: Client, mock_router: MockRouter) -> None:
    mock_router.add("GET", "/igs", json={"packages": []})
    result = client.packages.list()
    assert len(result) == 0
    assert not result


def test_us1_4_raw(client: Client, mock_router: MockRouter) -> None:
    mock_router.add(
        "GET", "/igs", content=load("admin/package_list.json"), content_type="application/json"
    )
    raw = client.packages.list(raw=True)
    assert isinstance(raw, RawResponse)
    assert raw.status_code == 200
    assert json.loads(raw.content) == load_json("admin/package_list.json")


def test_us1_5_validate_key_is_forbidden(client: Client, mock_router: MockRouter) -> None:
    _problem(mock_router, "GET", "/igs", 403, "forbidden")
    with pytest.raises(PermissionDeniedError):
        client.packages.list()


def test_us1_6_old_service_answers_not_found(client: Client, mock_router: MockRouter) -> None:
    _problem(mock_router, "GET", "/igs", 404, "not-found")
    with pytest.raises(NotFoundError) as info:
        client.packages.list()
    assert info.value.problem_type == ProblemType.NOT_FOUND


def test_us1_7_per_call_options(client: Client, mock_router: MockRouter) -> None:
    mock_router.add("GET", "/igs", json={"packages": []})
    client.packages.list(extra_headers={"X-Trace": "t"}, timeout=5.0)
    assert mock_router.last.headers["X-Trace"] == "t"


def test_us1_7_no_retry_when_retries_is_zero(client: Client, mock_router: MockRouter) -> None:
    _problem(mock_router, "GET", "/igs", 503, "not-ready")
    with pytest.raises(ServiceUnavailableError):
        client.packages.list(retries=0)
    assert len(mock_router.requests) == 1


@pytest.mark.parametrize(
    ("status", "name", "cls"),
    [(401, "unauthorized", AuthenticationError), (500, "internal-error", ServerError)],
)
def test_us1_8_errors(
    client: Client, mock_router: MockRouter, status: int, name: str, cls: type[APIError]
) -> None:
    _problem(mock_router, "GET", "/igs", status, name)
    with pytest.raises(cls):
        client.packages.list(retries=0)


def test_us1_9_feature_detection(client: Client) -> None:
    assert callable(getattr(client.packages, "list", None))


# --------------------------------------------------------------------------- US2 contexts.get


@pytest.mark.parametrize("version", ["R4", FhirVersion.R4])
def test_us2_1_get_returns_the_committed_state(
    client: Client, mock_router: MockRouter, version: FhirVersion | str
) -> None:
    mock_router.add("GET", "/R4/validator", json=load_json("admin/context_set.json"))
    info = client.contexts.get(version)
    assert isinstance(info, ContextInfo)
    assert (info.fhir_version, info.revision, info.active) == ("R4", 7, True)
    assert info.included == ("hl7.fhir.uv.ips#1.1.0", "a.ig#1.0.0|b.ig#2.0.0")
    first = info.contexts[0]
    assert (first.key, first.owner, first.shareable, first.active) == (
        "hl7.fhir.uv.ips#1.1.0",
        "acme",
        True,
        True,
    )
    assert first.terminology is not None
    assert first.terminology.server == "https://tx.fhir.org/r4"
    assert (mock_router.last.method, mock_router.last.url.path) == ("GET", "/R4/validator")


def test_us2_2_include_key_matches_included(client: Client, mock_router: MockRouter) -> None:
    mock_router.add("POST", "/R4/validator", json=load_json("admin/include_single.json"))
    mock_router.add("GET", "/R4/validator", json=load_json("admin/context_set.json"))
    inc = client.contexts.include("R4", "hl7.fhir.uv.ips#1.1.0")
    assert inc.key in client.contexts.get("R4").included


def test_us2_3_context_the_caller_may_not_use(client: Client, mock_router: MockRouter) -> None:
    mock_router.add("GET", "/R4/validator", json=load_json("admin/context_set.json"))
    other = client.contexts.get("R4").contexts[1]
    assert other.key == "a.ig#1.0.0|b.ig#2.0.0"
    assert other.aliases == ("a.ig#1.0.0|b.ig#2.0",)
    assert (other.owner, other.shareable, other.terminology) == (None, None, None)


def test_us2_4_disabled_version_is_a_result(client: Client, mock_router: MockRouter) -> None:
    mock_router.add("GET", "/R5/validator", json=load_json("admin/context_set_inactive.json"))
    info = client.contexts.get("R5")
    assert info.active is False
    assert info.contexts[0].inactive_reason == "fhir-version-disabled"


def test_us2_5_unknown_version_is_rejected_locally(client: Client, mock_router: MockRouter) -> None:
    with pytest.raises(InputError):
        client.contexts.get("R6")
    assert mock_router.requests == []


def test_us2_6_old_service_answers_method_not_allowed(
    client: Client, mock_router: MockRouter
) -> None:
    _problem(mock_router, "GET", "/R4/validator", 405, "method-not-allowed")
    with pytest.raises(BadRequestError) as info:
        client.contexts.get("R4")
    assert info.value.problem_type == ProblemType.METHOD_NOT_ALLOWED


def test_us2_7_raw(client: Client, mock_router: MockRouter) -> None:
    mock_router.add("GET", "/R4/validator", json=load_json("admin/context_set.json"))
    raw = client.contexts.get("R4", raw=True)
    assert isinstance(raw, RawResponse)
    assert raw.json() == load_json("admin/context_set.json")


@pytest.mark.parametrize(
    ("status", "name", "cls"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", PermissionDeniedError),
        (500, "internal-error", ServerError),
        (503, "not-ready", ServiceUnavailableError),
    ],
)
def test_us2_8_errors(
    client: Client, mock_router: MockRouter, status: int, name: str, cls: type[APIError]
) -> None:
    _problem(mock_router, "GET", "/R4/validator", status, name)
    with pytest.raises(cls):
        client.contexts.get("R4", retries=0)


# --------------------------------------------------------------------------- US3 packages.delete

DELETE_PATH = "/igs/hl7.fhir.uv.ips/1.1.0"


def _delete(client: Client, **kwargs: object) -> object:
    return client.packages.delete("hl7.fhir.uv.ips", "1.1.0", **kwargs)  # type: ignore[call-overload]


def test_us3_1_delete_returns_none(client: Client, mock_router: MockRouter) -> None:
    mock_router.add("DELETE", DELETE_PATH, 204)
    assert client.packages.delete("hl7.fhir.uv.ips", "1.1.0") is None
    assert (mock_router.last.method, mock_router.last.url.path) == ("DELETE", DELETE_PATH)


def test_us3_2_package_in_use(client: Client, mock_router: MockRouter) -> None:
    _problem(mock_router, "DELETE", DELETE_PATH, 409, "package-in-use")
    with pytest.raises(PackageInUseError) as info:
        _delete(client)
    assert [(u.fhir_version, u.context) for u in info.value.used_by] == [
        ("R4", "hl7.fhir.uv.ips#1.1.0"),
        ("R5", "a.ig#1.0.0|hl7.fhir.uv.ips#1.1.0"),
    ]
    with pytest.raises(ConflictError):  # existing handlers still catch it
        _delete(client)


def test_us3_3_other_conflict_is_plain(client: Client, mock_router: MockRouter) -> None:
    _problem(mock_router, "DELETE", DELETE_PATH, 409, "conflict")
    with pytest.raises(ConflictError) as info:
        _delete(client)
    assert not isinstance(info.value, PackageInUseError)


def test_us3_4_not_stored(client: Client, mock_router: MockRouter) -> None:
    _problem(mock_router, "DELETE", DELETE_PATH, 404, "package-not-found")
    with pytest.raises(NotFoundError):
        _delete(client)


def test_us3_5_service_rejects_version(client: Client, mock_router: MockRouter) -> None:
    _problem(mock_router, "DELETE", DELETE_PATH, 400, "invalid-request")
    with pytest.raises(BadRequestError):
        _delete(client)


@pytest.mark.parametrize("version", ["latest", "1.2.x"])
def test_us3_6_non_exact_version_rejected_locally(
    client: Client, mock_router: MockRouter, version: str
) -> None:
    with pytest.raises(InputError):
        client.packages.delete("x", version)
    assert mock_router.requests == []


def test_us3_7_old_service_answers_method_not_allowed(
    client: Client, mock_router: MockRouter
) -> None:
    _problem(mock_router, "DELETE", DELETE_PATH, 405, "method-not-allowed")
    with pytest.raises(BadRequestError) as info:
        _delete(client)
    assert info.value.problem_type == ProblemType.METHOD_NOT_ALLOWED


def test_us3_8_never_repeated_after_connection_failure(
    client: Client, mock_router: MockRouter
) -> None:
    mock_router.add("DELETE", DELETE_PATH, exc=httpx.ConnectError("refused"))
    with pytest.raises(FVSConnectionError):
        _delete(client, retries=3)
    assert len(mock_router.requests) == 1


def test_us3_9_retried_after_503(
    client: Client, mock_router: MockRouter, sleeps: list[float]
) -> None:
    _problem(mock_router, "DELETE", DELETE_PATH, 503, "not-ready")
    mock_router.add("DELETE", DELETE_PATH, 204)
    assert _delete(client, retries=1) is None
    assert len(mock_router.requests) == 2
    assert len(sleeps) == 1


def test_us3_10_raw(client: Client, mock_router: MockRouter) -> None:
    mock_router.add("DELETE", DELETE_PATH, 204)
    raw = client.packages.delete("hl7.fhir.uv.ips", "1.1.0", raw=True)
    assert isinstance(raw, RawResponse)
    assert raw.status_code == 204


@pytest.mark.parametrize(
    ("status", "name", "cls"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", PermissionDeniedError),
        (500, "internal-error", ServerError),
        (503, "not-ready", ServiceUnavailableError),
    ],
)
def test_us3_11_errors(
    client: Client, mock_router: MockRouter, status: int, name: str, cls: type[APIError]
) -> None:
    _problem(mock_router, "DELETE", DELETE_PATH, status, name)
    with pytest.raises(cls):
        _delete(client, retries=0)


def test_us3_12_path_is_encoded_on_the_wire(client: Client, mock_router: MockRouter) -> None:
    mock_router.add("DELETE", "/igs/a/b/1.0.0", 204)  # MockRouter matches the decoded path
    client.packages.delete("a/b", "1.0.0", raw=True)
    assert mock_router.last.url.raw_path == b"/igs/a%2Fb/1.0.0"


# --------------------------------------------------------------------------- US4 round trip


def test_us4_round_trip(client: Client, mock_router: MockRouter) -> None:
    """Issue #22 acceptance: register → … → delete succeeds → list no longer shows it."""
    key = "hl7.fhir.uv.ips#1.1.0"
    listed = load_json("admin/package_list.json")
    unlisted = {"packages": [p for p in listed["packages"] if p["name"] != "hl7.fhir.uv.ips"]}
    included = load_json("admin/context_set.json")
    excluded = {
        **included,
        "revision": 8,
        "included": [k for k in included["included"] if k != key],
        "contexts": [c for c in included["contexts"] if c["key"] != key],
    }
    mock_router.add("POST", "/igs/register", json=load_json("admin/ig_registration.json"))
    mock_router.add("POST", "/R4/validator", json=load_json("admin/include_single.json"))
    mock_router.add("GET", "/igs", json=listed).add("GET", "/igs", json=unlisted)
    mock_router.add("GET", "/R4/validator", json=included)
    mock_router.add("GET", "/R4/validator", json=excluded)
    _problem(mock_router, "DELETE", DELETE_PATH, 409, "package-in-use")
    mock_router.add("DELETE", DELETE_PATH, 204)
    mock_router.add("DELETE", "/R4/validator", json=load_json("admin/exclude.json"))

    reg = client.packages.register("hl7.fhir.uv.ips", "1.1.0")
    assert (reg.name, reg.version) == ("hl7.fhir.uv.ips", "1.1.0")
    inc = client.contexts.include("R4", key)
    assert inc.key == key
    assert ("hl7.fhir.uv.ips", "1.1.0") in [(p.name, p.version) for p in client.packages.list()]
    assert key in client.contexts.get("R4").included
    with pytest.raises(PackageInUseError) as info:
        client.packages.delete("hl7.fhir.uv.ips", "1.1.0")
    assert ("R4", key) in [(u.fhir_version, u.context) for u in info.value.used_by]
    client.contexts.exclude("R4", key)
    assert key not in client.contexts.get("R4").included
    assert client.packages.delete("hl7.fhir.uv.ips", "1.1.0") is None
    assert "hl7.fhir.uv.ips" not in [p.name for p in client.packages.list()]

    assert [(r.method, r.url.path) for r in mock_router.requests] == [
        ("POST", "/igs/register"),
        ("POST", "/R4/validator"),
        ("GET", "/igs"),
        ("GET", "/R4/validator"),
        ("DELETE", DELETE_PATH),
        ("DELETE", "/R4/validator"),
        ("GET", "/R4/validator"),
        ("DELETE", DELETE_PATH),
        ("GET", "/igs"),
    ]
