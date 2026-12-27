"""Registering IGs from the public FHIR package registries, which are sometimes unavailable.

A registry failure is retried and then, only if the registries really are unhealthy, reported as
a skip; set ``FVS_IT_STRICT_REGISTRY=1`` to fail instead.
"""

from __future__ import annotations

import os
import time

import httpx
import pytest

from fvs_client import APIError, Client, FVSTimeoutError, IgPackageResult, IgRef, ProblemType

# Package metadata URLs of the service's default sources (FV_PACKAGE_SOURCES in FVS 1.0 and 1.1).
REGISTRIES = ("https://packages.fhir.org", "https://packages2.fhir.org/packages")
REGISTRY_PROBLEMS = {ProblemType.PACKAGE_NOT_FOUND, ProblemType.DEPENDENCY_NOT_FOUND}
ATTEMPTS = 3
PAUSE_SECONDS = 15.0


def _registry_failure(exc: Exception) -> bool:
    """Whether ``exc`` is how the service reports a registry it could not use."""
    if isinstance(exc, FVSTimeoutError):
        return True
    return isinstance(exc, APIError) and exc.problem_type in REGISTRY_PROBLEMS


def _unhealthy_registries(name: str, version: str) -> list[str]:
    """Registries that cannot serve ``name#version`` right now (each with the reason)."""
    unhealthy = []
    for base in REGISTRIES:
        try:
            response = httpx.get(f"{base}/{name}", timeout=15.0, follow_redirects=True)
            if response.status_code != 200:
                unhealthy.append(f"{base}: HTTP {response.status_code}")
            elif version not in response.json().get("versions", {}):
                unhealthy.append(f"{base}: {version} not listed")
        except (httpx.HTTPError, ValueError) as exc:
            unhealthy.append(f"{base}: {type(exc).__name__}: {exc}")
    return unhealthy


def register_with_retry(admin: Client, ig: IgRef) -> IgPackageResult:
    """Register ``ig``, retrying registry failures; skip only during a real registry outage."""
    assert ig.version is not None
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return admin.packages.register(ig.name, ig.version)
        except (APIError, FVSTimeoutError) as exc:
            if not _registry_failure(exc):
                raise
            if attempt < ATTEMPTS:
                time.sleep(PAUSE_SECONDS)
                continue
            unhealthy = _unhealthy_registries(ig.name, ig.version)
            if not unhealthy or os.environ.get("FVS_IT_STRICT_REGISTRY") == "1":
                raise  # the registries are fine (or strict mode): this is a real failure
            pytest.skip(
                f"FHIR package registry outage after {ATTEMPTS} attempts ({exc}); "
                + "; ".join(unhealthy)
            )
    raise AssertionError("unreachable")
