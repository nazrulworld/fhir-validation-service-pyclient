"""Feature 003: package profile listing scenarios on sync and async clients."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

from fvs_client import (
    APIError,
    AuthenticationError,
    Client,
    InputError,
    NotFoundError,
    PackageProfiles,
    PermissionDeniedError,
    ProblemType,
    RawResponse,
    ServerError,
    ServiceUnavailableError,
)
from tests.conftest import ClientFactory, MockRouter
from tests.fixtures import load, load_json

PATH = "/igs/hl7.fhir.uv.ips/1.1.0/profiles"
IPS = "http://hl7.org/fhir/uv/ips/StructureDefinition/"
PROBLEM = "application/problem+json"


def _ok(router: MockRouter, fixture: str = "admin/profiles.json", path: str = PATH) -> None:
    router.add("GET", path, content=load(fixture), content_type="application/json")


def _problem(router: MockRouter, path: str, status: int, name: str) -> None:
    router.add("GET", path, status, content=load(f"problems/{name}.json"), content_type=PROBLEM)


# --------------------------------------------------------------------------- US1 list profiles


def test_us1_1_lists_every_profile(client: Client, mock_router: MockRouter) -> None:
    _ok(mock_router)
    result = client.packages.profiles("hl7.fhir.uv.ips", "1.1.0")
    assert isinstance(result, PackageProfiles)
    assert (result.name, result.version) == ("hl7.fhir.uv.ips", "1.1.0")
    assert len(result) == 3
    assert [p.url for p in result] == [
        IPS + "Bundle-uv-ips",
        IPS + "Patient-uv-ips",
        IPS + "abstract-thing",
    ]
    patient = result.profiles[1]
    assert (patient.version, patient.name, patient.type) == ("1.1.0", "PatientUvIps", "Patient")
    assert (patient.kind, patient.derivation, patient.abstract) == (
        "resource",
        "constraint",
        False,
    )
    assert result.unreadable == ("package/broken.json", "package/not-an-object.json")
    assert result.meta.request_id == "req-1"
    request = mock_router.last
    assert (request.method, request.url.path) == ("GET", PATH)


def test_us1_2_empty_listing(client: Client, mock_router: MockRouter) -> None:
    _ok(mock_router, "admin/profiles_empty.json")
    result = client.packages.profiles("hl7.fhir.uv.ips", "1.1.0")
    assert len(result) == 0
    assert result.unreadable == ()


def test_us1_3_url_only_entry(client: Client, mock_router: MockRouter) -> None:
    _ok(mock_router)
    entry = client.packages.profiles("hl7.fhir.uv.ips", "1.1.0").profiles[2]
    assert entry.url == IPS + "abstract-thing"
    assert (entry.version, entry.name, entry.type) == (None, None, None)
    assert (entry.kind, entry.derivation, entry.abstract) == (None, None, None)


def test_us1_4_per_call_options(client: Client, mock_router: MockRouter) -> None:
    _ok(mock_router)
    client.packages.profiles(
        "hl7.fhir.uv.ips", "1.1.0", extra_headers={"X-Trace": "t"}, timeout=5.0
    )
    assert mock_router.last.headers["X-Trace"] == "t"


def test_us1_5_path_segments_are_encoded(client: Client, mock_router: MockRouter) -> None:
    _ok(mock_router, path="/igs/a b/1.0.0+x/profiles")  # the router matches decoded paths
    client.packages.profiles("a b", "1.0.0+x")
    assert mock_router.last.url.raw_path == b"/igs/a%20b/1.0.0%2Bx/profiles"


def test_us1_6_feature_detection(client: Client) -> None:
    assert callable(getattr(client.packages, "profiles", None))


def test_us1_7_empty_version_is_rejected_locally(client: Client, mock_router: MockRouter) -> None:
    with pytest.raises(InputError):
        client.packages.profiles("hl7.fhir.uv.ips", "")
    assert mock_router.requests == []


# --------------------------------------------------------------------------- US2 provides()


def test_us2_1_provides(client: Client, mock_router: MockRouter) -> None:
    _ok(mock_router)
    listing = client.packages.profiles("hl7.fhir.uv.ips", "1.1.0")
    assert listing.provides(IPS + "Patient-uv-ips|1.1.0") is True
    assert listing.provides("http://example.org/StructureDefinition/nope") is False


# --------------------------------------------------------------------------- US3 errors


def test_us3_1_package_not_found(client: Client, mock_router: MockRouter) -> None:
    _problem(mock_router, PATH, 404, "package-not-found")
    with pytest.raises(NotFoundError) as info:
        client.packages.profiles("hl7.fhir.uv.ips", "1.1.0")
    assert info.value.problem_type == ProblemType.PACKAGE_NOT_FOUND
    assert info.value.problem is not None
    assert info.value.problem.detail == "IG package no.such.ig#1.0.0 is not stored"


def test_us3_2_service_older_than_1_2(client: Client, mock_router: MockRouter) -> None:
    # FVS 1.1.0 has no such route: 404 not-found (checked against the 1.1.0 image).
    _problem(mock_router, PATH, 404, "not-found")
    with pytest.raises(NotFoundError) as info:
        client.packages.profiles("hl7.fhir.uv.ips", "1.1.0")
    assert info.value.problem_type == ProblemType.NOT_FOUND


Call = Callable[[Client], Any]
PROFILES: tuple[str, Call] = (PATH, lambda c: c.packages.profiles("hl7.fhir.uv.ips", "1.1.0"))
DEPENDENCIES: tuple[str, Call] = (
    "/igs/hl7.fhir.uv.ips/1.1.0/dependencies",
    lambda c: c.packages.dependencies("hl7.fhir.uv.ips", "1.1.0"),
)


@pytest.mark.parametrize(("path", "call"), [PROFILES, DEPENDENCIES], ids=["profiles", "deps"])
@pytest.mark.parametrize(
    ("status", "name", "cls"),
    [
        (404, "package-not-found", NotFoundError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", PermissionDeniedError),
        (500, "internal-error", ServerError),
    ],
)
def test_us3_3_errors_match_dependencies(  # noqa: PLR0917 - parametrised
    make_client: ClientFactory,
    mock_router: MockRouter,
    status: int,
    name: str,
    cls: type[APIError],
    path: str,
    call: Call,
) -> None:
    _problem(mock_router, path, status, name)
    with pytest.raises(APIError) as info:
        call(make_client(retries=0))
    assert type(info.value) is cls


def test_us3_4_unavailable_without_retries(
    make_client: ClientFactory, mock_router: MockRouter
) -> None:
    _problem(mock_router, PATH, 503, "not-ready")
    with pytest.raises(ServiceUnavailableError):
        make_client(retries=0).packages.profiles("hl7.fhir.uv.ips", "1.1.0")
    assert len(mock_router.requests) == 1


def test_us3_5_unavailable_is_retried_like_other_reads(
    make_client: ClientFactory, mock_router: MockRouter, sleeps: list[float]
) -> None:
    _problem(mock_router, PATH, 503, "not-ready")
    _ok(mock_router)
    result = make_client(retries=1).packages.profiles("hl7.fhir.uv.ips", "1.1.0")
    assert len(result) == 3
    assert result.meta.attempts == 2
    assert len(sleeps) == 1


# --------------------------------------------------------------------------- US4 raw mode


def test_us4_1_raw(client: Client, mock_router: MockRouter) -> None:
    _ok(mock_router)
    raw = client.packages.profiles("hl7.fhir.uv.ips", "1.1.0", raw=True)
    assert isinstance(raw, RawResponse)
    assert not isinstance(raw, PackageProfiles)
    assert raw.status_code == 200
    assert json.loads(raw.content) == load_json("admin/profiles.json")
    assert raw.json()["futureField"] == 1
