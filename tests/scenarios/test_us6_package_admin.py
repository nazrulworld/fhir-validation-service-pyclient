"""Feature 002 (issue #22): package admin scenarios on sync and async clients.

``packages.list()``, ``contexts.get()`` and ``packages.delete()`` need FHIR Validation Service
1.1. Every test runs on ``Client`` and ``AsyncClient`` through the parametrized ``client``
fixture.
"""

from __future__ import annotations

import json

import pytest

from fvs_client import (
    APIError,
    AuthenticationError,
    Client,
    NotFoundError,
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
