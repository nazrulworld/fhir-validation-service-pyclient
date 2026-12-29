"""Static checks of the package admin overloads (features 002, 003), evaluated by mypy/pyright.

At runtime the functions are never called; importing the module is enough for pytest.
"""

from __future__ import annotations

from typing import assert_type

from fvs_client import AsyncClient, Client, ContextInfo, PackageList, PackageProfiles, RawResponse


def _check_sync(c: Client) -> None:  # pragma: no cover - type-checked only
    assert_type(c.packages.list(), PackageList)
    assert_type(c.packages.list(raw=True), RawResponse)
    assert_type(c.contexts.get("R4"), ContextInfo)
    assert_type(c.contexts.get("R4", raw=True), RawResponse)
    # The raw=False delete returns None; mypy forbids using that value ([func-returns-value]).
    assert_type(c.packages.delete("a", "1.0.0", raw=True), RawResponse)
    assert_type(c.packages.profiles("a", "1.0.0"), PackageProfiles)
    assert_type(c.packages.profiles("a", "1.0.0", raw=True), RawResponse)


async def _check_async(c: AsyncClient) -> None:  # pragma: no cover - type-checked only
    assert_type(await c.packages.list(), PackageList)
    assert_type(await c.packages.list(raw=True), RawResponse)
    assert_type(await c.contexts.get("R4"), ContextInfo)
    assert_type(await c.contexts.get("R4", raw=True), RawResponse)
    assert_type(await c.packages.delete("a", "1.0.0", raw=True), RawResponse)
    assert_type(await c.packages.profiles("a", "1.0.0"), PackageProfiles)
    assert_type(await c.packages.profiles("a", "1.0.0", raw=True), RawResponse)


def test_module_imports() -> None:
    assert callable(_check_sync)
    assert callable(_check_async)
