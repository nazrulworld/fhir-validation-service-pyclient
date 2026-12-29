"""``PackageProfiles`` behaviour: ``provides()``, iteration and immutability (feature 003)."""

from __future__ import annotations

import dataclasses

import pytest

from fvs_client import PackageProfile, PackageProfiles
from fvs_client._async.client import AsyncPackages
from fvs_client._parsing import build_meta, build_raw, parse_profiles
from fvs_client._sync.client import Packages
from tests.fixtures import load

IPS = "http://hl7.org/fhir/uv/ips/StructureDefinition/"


def _listing(fixture: str = "admin/profiles.json") -> PackageProfiles:
    h = {"content-type": "application/json"}
    return parse_profiles(build_raw(200, h, load(fixture), build_meta(200, h, 0.0, 1)))


def _profile(url: str, version: str | None = None) -> PackageProfile:
    return PackageProfile(
        url=url, version=version, name=None, type=None, kind=None, derivation=None, abstract=None
    )


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (IPS + "Patient-uv-ips", True),
        (IPS + "Patient-uv-ips|1.1.0", True),
        (IPS + "Patient-uv-ips|9.9.9", True),  # the version suffix is ignored
        (IPS + "Patient-uv-ips|1.1.0|x", True),  # only the text before the first | counts
        (IPS + "abstract-thing", True),  # a URL-only entry
        (IPS + "patient-uv-ips", False),  # case-sensitive
        (IPS + "Patient-uv-ips/", False),  # no trailing-slash normalisation
        ("https://hl7.org/fhir/uv/ips/StructureDefinition/Patient-uv-ips", False),  # scheme
        (" " + IPS + "Patient-uv-ips", False),  # no stripping
        (IPS + "Patient-uv-ips ", False),
        (IPS + "Patient", False),  # no prefix match
        ("", False),
        ("|1.1.0", False),
        ("http://example.org/StructureDefinition/nope", False),
    ],
)
def test_provides(url: str, expected: bool) -> None:
    assert _listing().provides(url) is expected


def test_provides_on_empty_listing() -> None:
    assert _listing("admin/profiles_empty.json").provides(IPS + "Patient-uv-ips") is False


def test_provides_with_repeated_url() -> None:
    listing = dataclasses.replace(
        _listing("admin/profiles_empty.json"),
        profiles=(_profile("http://e.org/P", "1.0.0"), _profile("http://e.org/P", "2.0.0")),
    )
    assert listing.provides("http://e.org/P")
    assert listing.provides("http://e.org/P|3.0.0")


def test_provides_ignores_unreadable() -> None:
    listing = _listing()
    assert listing.unreadable  # the answer covers only the listed profiles
    assert listing.provides(IPS + "Bundle-uv-ips")


def test_iteration_and_len() -> None:
    listing = _listing()
    assert len(listing) == 3
    assert list(listing) == list(listing.profiles)


def test_models_are_immutable_and_compare_by_value() -> None:
    listing = _listing()
    with pytest.raises(dataclasses.FrozenInstanceError):
        listing.profiles = ()  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        listing.profiles[0].url = "x"  # type: ignore[misc]
    assert _profile("http://e.org/P") == _profile("http://e.org/P")
    assert hash(_profile("http://e.org/P")) == hash(_profile("http://e.org/P"))


@pytest.mark.parametrize(
    "doc", [Packages.files.__doc__, AsyncPackages.files.__doc__], ids=["sync", "async"]
)
def test_files_docstring_names_the_replacement(doc: str | None) -> None:
    doc = doc or ""
    assert ":meth:`profiles`" in doc
    assert "1.2.0" in doc
