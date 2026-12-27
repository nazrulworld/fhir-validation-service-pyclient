"""Static checks of the package admin overloads (feature 002), evaluated by mypy/pyright.

At runtime the functions are never called; importing the module is enough for pytest.
"""

from __future__ import annotations

from typing import assert_type

from fvs_client import AsyncClient, Client, PackageList, RawResponse


def _check_sync(c: Client) -> None:  # pragma: no cover - type-checked only
    assert_type(c.packages.list(), PackageList)
    assert_type(c.packages.list(raw=True), RawResponse)


async def _check_async(c: AsyncClient) -> None:  # pragma: no cover - type-checked only
    assert_type(await c.packages.list(), PackageList)
    assert_type(await c.packages.list(raw=True), RawResponse)


def test_module_imports() -> None:
    assert callable(_check_sync)
    assert callable(_check_async)
