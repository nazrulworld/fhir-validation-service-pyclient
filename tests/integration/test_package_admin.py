"""Package admin round trip against a live FHIR Validation Service (issue #22, feature 002).

``packages.list()``, ``contexts.get()`` and ``packages.delete()`` need service 1.1.0. Against a
1.0 service the same calls must fail with the "too old" errors. The service version comes from
``FVS_IT_SERVICE_API`` (set by CI) or is probed (fixture ``it_service_api``).

The round trip uses ``hl7.fhir.uv.ipa#1.0.0``: no other integration test includes it and it is
not a resolved dependency of the IPS context ``test_us4_admin.py`` uses, so deleting it can't
break other tests.
"""

from __future__ import annotations

import os

import pytest

from fvs_client import (
    AsyncClient,
    BadRequestError,
    Client,
    ContextInfo,
    IgRef,
    NotFoundError,
    PackageInUseError,
    PackageList,
    PackageSource,
    PermissionDeniedError,
    ProblemType,
)
from tests.integration._registry import register_with_retry

pytestmark = pytest.mark.integration

IG = IgRef("hl7.fhir.uv.ipa", "1.0.0")
KEY = "hl7.fhir.uv.ipa#1.0.0"
FHIR = "R4"


def _stored(admin: Client) -> bool:
    return any((p.name, p.version) == (IG.name, IG.version) for p in admin.packages.list())


def _clean_up(admin: Client) -> None:
    """Undo what an earlier, interrupted run may have left behind."""
    if KEY in admin.contexts.get(FHIR).included:
        admin.contexts.exclude(FHIR, KEY)
    if _stored(admin):
        admin.packages.delete(IG.name, str(IG.version))


def _api(version: str) -> tuple[int, ...]:
    """``"1.1"`` → ``(1, 1)``, so service API versions compare in order."""
    return tuple(int(part) for part in version.split("."))


@pytest.fixture
def needs_1_1(it_service_api: str) -> None:
    if _api(it_service_api) < (1, 1):
        pytest.skip(f"needs FHIR Validation Service 1.1 (service API is {it_service_api})")


@pytest.mark.usefixtures("needs_1_1")
def test_round_trip(it_admin_client: Client) -> None:
    admin = it_admin_client
    _clean_up(admin)

    reg = register_with_retry(admin, IG)  # 1. register
    assert (reg.name, reg.version) == (IG.name, IG.version)
    try:
        inc = admin.contexts.include(FHIR, IG)  # 2. include
        assert inc.key == KEY

        listed = {(p.name, p.version): p for p in admin.packages.list()}  # 3. list shows it
        assert listed[IG.name, str(IG.version)].source == PackageSource.DOWNLOADED

        assert KEY in admin.contexts.get(FHIR).included  # 4. get includes it

        with pytest.raises(PackageInUseError) as info:  # 5. delete refused
            admin.packages.delete(IG.name, str(IG.version))
        assert (FHIR, KEY) in [(u.fhir_version, u.context) for u in info.value.used_by]
    finally:
        if KEY in admin.contexts.get(FHIR).included:
            admin.contexts.exclude(FHIR, KEY)  # 6. exclude

    assert KEY not in admin.contexts.get(FHIR).included  # 7. get no longer includes it
    assert admin.packages.delete(IG.name, str(IG.version)) is None  # 8. delete succeeds
    assert not _stored(admin)  # 9. list no longer shows it

    with pytest.raises(NotFoundError):  # deleting again: not stored
        admin.packages.delete(IG.name, str(IG.version))


@pytest.mark.usefixtures("needs_1_1")
@pytest.mark.anyio
async def test_async_reads(it_base_url: str) -> None:
    key = os.environ.get("FVS_IT_ADMIN_API_KEY")
    if not key:
        pytest.skip("FVS_IT_ADMIN_API_KEY is not set")
    async with AsyncClient(it_base_url, api_key=key) as admin:
        packages = await admin.packages.list()
        info = await admin.contexts.get(FHIR)
    assert isinstance(packages, PackageList)
    assert isinstance(info, ContextInfo)
    assert info.fhir_version == FHIR
    assert len(info.contexts) == len(info.included)


@pytest.mark.usefixtures("needs_1_1")
def test_validate_key_cannot_list(it_client: Client) -> None:
    if not os.environ.get("FVS_IT_API_KEY"):
        pytest.skip("FVS_IT_API_KEY is not set")
    with pytest.raises(PermissionDeniedError):
        it_client.packages.list()


def test_too_old_service(it_admin_client: Client, it_service_api: str) -> None:
    if it_service_api != "1.0":
        pytest.skip(f"checks a 1.0 service (service API is {it_service_api})")
    with pytest.raises(NotFoundError):
        it_admin_client.packages.list()
    for call in (
        lambda: it_admin_client.packages.delete("hl7.fhir.uv.ips", "1.1.0"),
        lambda: it_admin_client.contexts.get(FHIR),
    ):
        with pytest.raises(BadRequestError) as info:
            call()
        assert info.value.problem_type == ProblemType.METHOD_NOT_ALLOWED


# --------------------------------------------------------------------------- 003 package profiles


@pytest.fixture
def needs_1_2(it_service_api: str) -> None:
    if _api(it_service_api) < (1, 2):
        pytest.skip(f"needs FHIR Validation Service 1.2 (service API is {it_service_api})")


@pytest.mark.usefixtures("needs_1_2")
@pytest.mark.anyio
async def test_profiles_round_trip(
    it_admin_client: Client, it_client: Client, it_base_url: str
) -> None:
    validate_key = os.environ.get("FVS_IT_API_KEY")
    if not validate_key:
        pytest.skip("FVS_IT_API_KEY is not set")
    admin = it_admin_client
    _clean_up(admin)
    register_with_retry(admin, IG)
    try:
        result = it_client.packages.profiles(IG.name, str(IG.version))  # a VALIDATE key is enough
        assert (result.name, result.version) == (IG.name, str(IG.version))
        assert len(result) > 0
        assert result.unreadable == ()
        assert all(p.url for p in result)
        first = result.profiles[0].url
        assert result.provides(first)
        assert result.provides(first + "|x")
        assert not result.provides(first + "/")
        # Checked against FVS 1.2.0: IPA 1.0.0 lists 12 profiles, ipa-patient among them.
        assert result.provides("http://hl7.org/fhir/uv/ipa/StructureDefinition/ipa-patient|1.0.0")

        async with AsyncClient(it_base_url, api_key=validate_key) as client:
            again = await client.packages.profiles(IG.name, str(IG.version))
        assert (again.profiles, again.unreadable) == (result.profiles, result.unreadable)
    finally:
        _clean_up(admin)


def test_profiles_package_not_stored(it_client: Client, it_service_api: str) -> None:
    """1.2+: 404 package-not-found. Older services have no such route: 404 not-found."""
    if not os.environ.get("FVS_IT_API_KEY"):
        pytest.skip("FVS_IT_API_KEY is not set")
    with pytest.raises(NotFoundError) as info:
        it_client.packages.profiles("fvs-client.no-such-package", "0.0.0")
    new_enough = _api(it_service_api) >= (1, 2)
    expected = ProblemType.PACKAGE_NOT_FOUND if new_enough else ProblemType.NOT_FOUND
    assert info.value.problem_type == expected
