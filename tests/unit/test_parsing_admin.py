"""Parsing of administrative and package responses (T070)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from fvs_client import (
    ContextAccessResult,
    ContextEntry,
    ContextInfo,
    ExcludeResult,
    IgPackageResult,
    IncludedIg,
    IncludeResult,
    PackageAccessResult,
    PackageDependencies,
    PackageFiles,
    PackageInfo,
    PackageList,
    PackageProfile,
    PackageProfiles,
    PackageSource,
    ServerError,
    TerminologyMode,
    TerminologySettings,
)
from fvs_client._parsing import (
    build_meta,
    build_raw,
    parse_context_access,
    parse_context_info,
    parse_dependencies,
    parse_empty,
    parse_exclude,
    parse_files,
    parse_ig_package,
    parse_include,
    parse_package_access,
    parse_package_list,
    parse_profiles,
)
from fvs_client.models import RawResponse
from tests.fixtures import load, load_json


def _raw(path: str) -> RawResponse:
    h = {"content-type": "application/json", "x-request-id": "r-1"}
    return build_raw(200, h, load(path), build_meta(200, h, 0.0, 1))


def test_include_single() -> None:
    r = parse_include(_raw("admin/include_single.json"))
    assert isinstance(r, IncludeResult)
    assert r.fhir_version == "R4"
    assert r.key == "hl7.fhir.uv.ips#1.1.0"
    assert r.ig_packages == (
        IncludedIg(ig_package_id="hl7.fhir.uv.ips", ig_package_version="1.1.0"),
    )
    assert r.aliases == ()
    assert r.requested_version == "1.1.x"
    assert r.revision == 42
    assert r.included == ("hl7.fhir.uv.ips#1.1.0",)
    assert r.resolved[0] == "hl7.fhir.uv.ips#1.1.0"
    assert r.terminology is not None
    assert r.terminology.mode is TerminologyMode.SERVER
    assert r.terminology.server == "https://tx.fhir.org/r4"
    assert (r.owner, r.shareable, r.warnings) == ("acme", True, ())
    assert r.meta.request_id == "r-1"
    assert r.raw == load_json("admin/include_single.json")


def test_include_two() -> None:
    r = parse_include(_raw("admin/include_two.json"))
    assert r.key == "a.ig#1.0.0|b.ig#2.0.0"
    assert [i.requested_version for i in r.ig_packages] == ["1.0.0", "latest"]
    assert r.aliases == ("b.ig#2.0.0|a.ig#1.0.0", "a.ig#1.0.0")
    assert r.requested_version is None
    assert r.terminology is not None
    assert r.terminology.mode is TerminologyMode.NONE
    assert r.shareable is False
    assert len(r.warnings) == 1


def test_exclude() -> None:
    r = parse_exclude(_raw("admin/exclude.json"))
    assert isinstance(r, ExcludeResult)
    assert (r.fhir_version, r.revision, r.excluded, r.included, r.warnings) == (
        "R4",
        44,
        "hl7.fhir.uv.ips#1.1.0",
        (),
        (),
    )


def test_context_access() -> None:
    r = parse_context_access(_raw("admin/context_access.json"))
    assert isinstance(r, ContextAccessResult)
    assert (r.fhir_version, r.ig_package, r.revision, r.owner, r.shareable) == (
        "R4",
        "hl7.fhir.uv.ips#1.1.0",
        45,
        "acme",
        True,
    )
    assert r.terminology is not None


def test_ig_package() -> None:
    r = parse_ig_package(_raw("admin/ig_registration.json"))
    assert isinstance(r, IgPackageResult)
    assert (r.name, r.version, r.requested_version, r.downloaded, r.owner, r.shareable) == (
        "hl7.fhir.uv.ips",
        "1.1.0",
        "latest",
        True,
        "acme",
        True,
    )


def test_package_access() -> None:
    r = parse_package_access(_raw("admin/ig_access.json"))
    assert isinstance(r, PackageAccessResult)
    assert (r.name, r.version, r.owner, r.shareable, r.warnings) == (
        "hl7.fhir.uv.ips",
        "1.1.0",
        "acme",
        False,
        (),
    )


def test_dependencies_and_files() -> None:
    d = parse_dependencies(_raw("admin/dependencies.json"))
    assert isinstance(d, PackageDependencies)
    assert d.dependencies == ("hl7.fhir.r4.core#4.0.1", "hl7.terminology.r4#5.0.0")
    f = parse_files(_raw("admin/files.json"))
    assert isinstance(f, PackageFiles)
    assert f.files[0] == "package/package.json"


def test_to_dict_and_missing_fields() -> None:
    h = {"content-type": "application/json"}
    raw = build_raw(200, h, b'{"status":"success"}', build_meta(200, h, 0.0, 1))
    r = parse_include(raw)
    assert (r.key, r.ig_packages, r.terminology, r.owner) == ("", (), None, None)
    d = parse_include(_raw("admin/include_two.json")).to_dict()
    assert d["ig_packages"][1]["requested_version"] == "latest"
    assert d["terminology"] == {"mode": "none", "server": None}
    json.dumps(d)


# --------------------------------------------------------------------------- 002 package admin


def _raw_json(body: Any) -> RawResponse:
    h = {"content-type": "application/json", "x-request-id": "r-2"}
    return build_raw(200, h, json.dumps(body).encode(), build_meta(200, h, 0.0, 1))


def test_package_list() -> None:
    r = parse_package_list(_raw("admin/package_list.json"))
    assert isinstance(r, PackageList)
    assert r.packages == (
        PackageInfo(
            name="hl7.fhir.uv.ips",
            version="1.1.0",
            source=PackageSource.DOWNLOADED,
            size=1048576,
            owner="acme",
            shareable=True,
        ),
        PackageInfo(
            name="my.ig",
            version="1.9.0",
            source=PackageSource.UPLOADED,
            size=2048,
            owner="acme",
            shareable=False,
        ),
        PackageInfo(
            name="my.ig",
            version="1.10.0",
            source=PackageSource.UNKNOWN,
            size=4096,
            owner="system",
            shareable=True,
        ),
    )
    assert len(r) == 3
    assert list(r) == list(r.packages)
    assert r.meta.request_id == "r-1"
    assert r.raw == load_json("admin/package_list.json")
    assert r.to_dict()["packages"][0]["source"] == "downloaded"


def test_package_list_keeps_service_order() -> None:
    r = parse_package_list(_raw("admin/package_list.json"))
    assert [p.version for p in r if p.name == "my.ig"] == ["1.9.0", "1.10.0"]


def test_package_list_lenient_items() -> None:
    body = {
        "packages": [
            {"name": "a", "version": "1.0.0", "source": "mirrored", "size": "12"},
            {"size": 1.5, "shareable": "yes"},
            {"name": "b", "version": "2.0.0", "size": True},
            "not-an-object",
            None,
        ]
    }
    r = parse_package_list(_raw_json(body))
    assert len(r) == 3
    first, second, third = r.packages
    assert first.source == "mirrored"
    assert not isinstance(first.source, PackageSource)
    assert first.size is None
    assert (first.owner, first.shareable) == (None, None)
    assert (second.name, second.version, second.size, second.shareable) == ("", "", None, None)
    assert second.source is None
    assert third.size is None


@pytest.mark.parametrize("body", [{"packages": []}, {}, {"packages": "nope"}])
def test_package_list_empty(body: Any) -> None:
    r = parse_package_list(_raw_json(body))
    assert len(r) == 0
    assert not r
    assert list(r) == []


def test_package_list_rejects_non_object_body() -> None:
    with pytest.raises(ServerError):
        parse_package_list(_raw_json([{"name": "a"}]))


def test_context_info() -> None:
    r = parse_context_info(_raw("admin/context_set.json"))
    assert isinstance(r, ContextInfo)
    assert (r.fhir_version, r.revision, r.active) == ("R4", 7, True)
    assert r.included == ("hl7.fhir.uv.ips#1.1.0", "a.ig#1.0.0|b.ig#2.0.0")
    assert r.contexts == (
        ContextEntry(
            key="hl7.fhir.uv.ips#1.1.0",
            aliases=(),
            active=True,
            inactive_reason=None,
            owner="acme",
            shareable=True,
            terminology=TerminologySettings(mode="server", server="https://tx.fhir.org/r4"),
        ),
        ContextEntry(
            key="a.ig#1.0.0|b.ig#2.0.0",
            aliases=("a.ig#1.0.0|b.ig#2.0",),
            active=True,
            inactive_reason=None,
            owner=None,
            shareable=None,
            terminology=None,
        ),
    )
    assert r.meta.request_id == "r-1"
    assert r.raw == load_json("admin/context_set.json")


def test_context_info_inactive_version() -> None:
    r = parse_context_info(_raw("admin/context_set_inactive.json"))
    assert r.active is False
    assert r.contexts[0].active is False
    assert r.contexts[0].inactive_reason == "fhir-version-disabled"


def test_context_info_lenient() -> None:
    body = {
        "fhirVersion": "R4",
        "revision": "7",
        "active": "yes",
        "contexts": [{"aliases": "x", "terminology": "none"}, "skip", None],
    }
    r = parse_context_info(_raw_json(body))
    assert (r.revision, r.active, r.included) == (None, None, ())
    assert r.contexts == (
        ContextEntry(
            key="",
            aliases=(),
            active=None,
            inactive_reason=None,
            owner=None,
            shareable=None,
            terminology=None,
        ),
    )


def test_context_info_empty() -> None:
    r = parse_context_info(_raw_json({"fhirVersion": "R4", "revision": 0, "active": True}))
    assert (r.included, r.contexts) == ((), ())


def test_context_info_rejects_non_object_body() -> None:
    with pytest.raises(ServerError):
        parse_context_info(_raw_json(["R4"]))


def test_parse_empty_ignores_any_body() -> None:
    h: dict[str, str] = {}
    # Returns None (mypy forbids using that value); the point is that no body raises.
    parse_empty(build_raw(204, h, b"", build_meta(204, h, 0.0, 1)))
    parse_empty(_raw_json({"deleted": True}))
    parse_empty(_raw_json(["not", "an", "object"]))


# --------------------------------------------------------------------------- 003 package profiles

IPS = "http://hl7.org/fhir/uv/ips/StructureDefinition/"


def test_profiles() -> None:
    r = parse_profiles(_raw("admin/profiles.json"))
    assert isinstance(r, PackageProfiles)
    assert (r.name, r.version) == ("hl7.fhir.uv.ips", "1.1.0")
    assert r.profiles == (
        PackageProfile(
            url=IPS + "Bundle-uv-ips",
            version="1.1.0",
            name="BundleUvIps",
            type="Bundle",
            kind="resource",
            derivation="constraint",
            abstract=False,
        ),
        PackageProfile(
            url=IPS + "Patient-uv-ips",
            version="1.1.0",
            name="PatientUvIps",
            type="Patient",
            kind="resource",
            derivation="constraint",
            abstract=False,
        ),
        PackageProfile(
            url=IPS + "abstract-thing",
            version=None,
            name=None,
            type=None,
            kind=None,
            derivation=None,
            abstract=None,
        ),
    )
    assert r.unreadable == ("package/broken.json", "package/not-an-object.json")
    assert r.meta.request_id == "r-1"


def test_profiles_unknown_fields_stay_in_raw() -> None:
    r = parse_profiles(_raw("admin/profiles.json"))
    assert not hasattr(r, "futureField")
    assert not hasattr(r.profiles[1], "futureItemField")
    assert r.raw["futureField"] == 1
    assert r.raw["profiles"][1]["futureItemField"] == "x"


def test_profiles_lenient_items() -> None:
    body = {
        "profiles": [
            {"name": "NoUrl"},
            "not-an-object",
            1,
            None,
            {"url": "http://e.org/P", "abstract": "yes", "kind": 5, "version": 2},
        ],
        "unreadable": ["a.json", 3],
    }
    r = parse_profiles(_raw_json(body))
    assert len(r) == 2
    no_url, odd = r.profiles
    assert (no_url.url, no_url.name) == ("", "NoUrl")
    assert odd.url == "http://e.org/P"
    assert (odd.abstract, odd.kind, odd.version) == (None, None, None)
    assert r.unreadable == ("a.json", "3")
    assert (r.name, r.version) == (None, None)


@pytest.mark.parametrize("body", [{}, {"profiles": "nope", "unreadable": None}])
def test_profiles_missing_lists(body: Any) -> None:
    r = parse_profiles(_raw_json(body))
    assert (r.profiles, r.unreadable) == ((), ())
    assert len(r) == 0


def test_profiles_empty_fixture() -> None:
    r = parse_profiles(_raw("admin/profiles_empty.json"))
    assert (r.name, r.version, r.profiles, r.unreadable) == ("hl7.fhir.uv.ips", "1.1.0", (), ())


def test_profiles_rejects_non_object_body() -> None:
    with pytest.raises(ServerError):
        parse_profiles(_raw_json([{"url": "http://e.org/P"}]))


def test_profiles_iterates_and_to_dict() -> None:
    r = parse_profiles(_raw("admin/profiles.json"))
    assert list(r) == list(r.profiles)
    d = r.to_dict()
    assert d["profiles"][0]["url"] == IPS + "Bundle-uv-ips"
    assert d["profiles"][2]["abstract"] is None
    assert d["unreadable"] == ["package/broken.json", "package/not-an-object.json"]
