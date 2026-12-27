"""Helpers validating SDK requests and fixture responses against the pinned OpenAPI contract."""

from __future__ import annotations

import json
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Any

import httpx
import yaml
from openapi_core import Config, OpenAPI
from openapi_core.testing import MockRequest, MockResponse

SNAPSHOT = Path(__file__).with_name("fvs-openapi-v1.1.0.yaml")
HOST = "http://localhost:8880"  # the contract's server URL


def _json(value: bytes) -> Any:
    return json.loads(value)


def _text(value: bytes) -> str:
    return value.decode()


# The contract uses FHIR and RFC 9457 media types openapi-core doesn't decode by default.
_DESERIALIZERS: dict[str, Callable[[bytes], Any]] = {
    "application/fhir+json": _json,
    "application/problem+json": _json,
    "application/fhir+xml": _text,
    "application/xml": _text,
    "text/xml": _text,
}


@cache
def openapi() -> OpenAPI:
    config = Config(extra_media_type_deserializers=_DESERIALIZERS)
    return OpenAPI.from_file_path(str(SNAPSHOT), config=config)


def to_mock_request(request: httpx.Request) -> MockRequest:
    """Convert an ``httpx.Request`` built by the SDK into an openapi-core request."""
    content = request.read()
    return MockRequest(
        HOST,
        request.method.lower(),
        request.url.path,
        args=dict(request.url.params),
        headers=dict(request.headers),
        data=content or None,
        content_type=request.headers.get("content-type", "application/json"),
    )


def check_request(request: httpx.Request) -> None:
    """Raise if ``request`` does not match the contract."""
    openapi().validate_request(to_mock_request(request))


def check_response(
    request: httpx.Request,
    status: int,
    body: bytes,
    content_type: str,
    headers: dict[str, str] | None = None,
) -> None:
    """Raise if a response with ``status``/``body`` is not allowed for ``request``."""
    response = MockResponse(
        body, status_code=status, headers=headers or {}, content_type=content_type
    )
    openapi().validate_response(to_mock_request(request), response)


@cache
def _document() -> dict[str, Any]:
    loaded: dict[str, Any] = yaml.safe_load(SNAPSHOT.read_text(encoding="utf-8"))
    return loaded


def response_media_types(operation_id: str) -> frozenset[str]:
    """Every media type any response of ``operation_id`` may carry (``$ref``s resolved)."""
    doc = _document()
    shared: dict[str, Any] = doc["components"]["responses"]
    for item in doc["paths"].values():
        for operation in item.values():
            if not isinstance(operation, dict) or operation.get("operationId") != operation_id:
                continue
            types: set[str] = set()
            for response in operation["responses"].values():
                ref = response.get("$ref")
                resolved = shared[ref.rsplit("/", 1)[-1]] if ref else response
                types.update(resolved.get("content", {}))
            return frozenset(types)
    raise KeyError(operation_id)


def check_accept(request: httpx.Request, operation_id: str) -> None:
    """Raise if the request's ``Accept`` matches none of the operation's documented media types.

    A server that negotiates strictly answers 406 otherwise (FVS 1.1 does for ``DELETE /igs``).
    """
    accepted = {part.split(";")[0].strip() for part in request.headers["accept"].split(",")}
    if "*/*" in accepted:
        return
    documented = response_media_types(operation_id)
    if not accepted & documented:
        raise AssertionError(
            f"{operation_id}: Accept {sorted(accepted)} matches none of {sorted(documented)}"
        )
