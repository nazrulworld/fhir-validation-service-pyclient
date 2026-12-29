# fhir-validation-service-pyclient

[![PyPI](https://img.shields.io/pypi/v/fhir-validation-service-pyclient.svg)](https://pypi.org/project/fhir-validation-service-pyclient/)
[![Python versions](https://img.shields.io/pypi/pyversions/fhir-validation-service-pyclient.svg)](https://pypi.org/project/fhir-validation-service-pyclient/)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![CI](https://github.com/nazrulworld/fhir-validation-service-pyclient/actions/workflows/ci.yml/badge.svg)](https://github.com/nazrulworld/fhir-validation-service-pyclient/actions/workflows/ci.yml)
[![Docs](https://img.shields.io/badge/docs-GitHub%20Pages-blue.svg)](https://nazrulworld.github.io/fhir-validation-service-pyclient/)

Typed Python SDK, sync and async, for the
[FHIR Validation Service](https://github.com/nazrulworld/fhir-validation-service) (FVS): an HTTP
service that validates FHIR resources (STU3, R4, R4B, R5) against the core specification and
Implementation Guide (IG) packages. See the service's
[wiki](https://github.com/nazrulworld/fhir-validation-service/wiki) for deployment and API details.

## Features

- **Validate** a resource given as a `dict`, JSON/XML text, or a file streamed from disk,
  optionally against an IG, extra profiles and a per-request terminology setting
- **Typed, immutable results**, or the FHIR `OperationOutcome` (JSON/XML) or raw response on
  request
- **One exception per failure kind**, carrying the service's RFC 9457 problem details and the
  request id
- **Bounded retries** that honour `Retry-After` for 429 and 503
- **Administration** of IG packages and validator contexts; health and readiness checks
- **Same API** for `Client` and `AsyncClient`, plus concurrent `validate_many`
- **Small footprint**: the only runtime dependencies are `httpx` and `anyio`

## Installation

The package is published on PyPI as `fhir-validation-service-pyclient` and imported as
`fvs_client`:

```bash
pip install fhir-validation-service-pyclient
# or
uv add fhir-validation-service-pyclient
```

Requires Python 3.11 or newer (tested on 3.11–3.15).

## Quick start

```python
from fvs_client import Client

with Client("http://127.0.0.1:8880", api_key="…") as fvs:
    ok = fvs.validate({"resourceType": "Patient", "active": True}, fhir_version="R4")
    bad = fvs.validate(
        {"resourceType": "Patient", "gender": "unknown-value", "birthDate": "2020-13-45"},
        fhir_version="r4",
    )
    print(ok.valid, ok.context.key)  # True base
    print(bad.valid, [i.message for i in bad.errors])
```

An invalid resource is a **result** (`valid=False`), not an exception.

### Implementation Guides and profiles

```python
from pathlib import Path

result = fvs.validate(
    Path("patient.json"),  # streamed from disk
    fhir_version="R4",
    ig="hl7.fhir.uv.ips#1.1.0",
    profiles=["http://hl7.org/fhir/uv/ips/StructureDefinition/Patient-uv-ips"],
)
print(result.ig_package, result.context.key)
```

### Async and batches

```python
import anyio
from fvs_client import AsyncClient


async def main() -> None:
    async with AsyncClient() as fvs:  # FVS_BASE_URL / FVS_API_KEY
        results = await fvs.validate_many(resources, fhir_version="R4", concurrency=10)
        for outcome in results:  # input order; a failure is returned in its slot
            print(outcome if isinstance(outcome, Exception) else outcome.valid)


anyio.run(main)
```

### Errors

```python
from fvs_client import APIError, Client, RateLimitError, UnknownProfileError

with Client() as fvs:  # FVS_BASE_URL / FVS_API_KEY
    try:
        fvs.validate(resource, fhir_version="R4", profiles=["http://example.org/P"])
    except UnknownProfileError as e:
        print("unknown profiles:", e.unresolved_profiles)
    except RateLimitError as e:
        print(f"slow down: retry in {e.retry_after}s ({e.scope} limit {e.limit}/min)")
    except APIError as e:
        print(e.status_code, e.problem_type, e.request_id)
```

### Administration

Package and context calls need an **ADMIN** API key:

```python
from fvs_client import Client, IgRef

with Client("https://fvs.example.org", api_key="<ADMIN key>") as admin:
    reg = admin.packages.register("hl7.fhir.uv.ips", "1.1.x")  # resolves to a concrete version
    admin.contexts.include("R4", IgRef(reg.name, reg.version))
    for pkg in admin.packages.list():  # service 1.1+
        print(pkg.name, pkg.version, pkg.source)
    profiles = admin.packages.profiles(reg.name, reg.version)  # service 1.2+
    print(profiles.provides("http://hl7.org/fhir/uv/ips/StructureDefinition/Patient-uv-ips"))
```

Health checks need no key: `fvs.health.liveness()`, `fvs.health.readiness()`, `fvs.health.check()`.

## Configuration

| Argument | Environment variable | Default |
|----------|----------------------|---------|
| `base_url` | `FVS_BASE_URL` | required |
| `api_key` | `FVS_API_KEY` | none (health checks and public-mode deployments need no key) |
| `timeout` | | 60 s (10 s to connect); `None` is not allowed |
| `retries` | | 2 retries for safe operations, 0 for administrative ones |

Pass `http_client=httpx.Client(...)` (or `httpx.AsyncClient(...)`) to use your own proxies, TLS
settings or transport. The API key is sent as a bearer token and never appears in `repr()`,
error messages or logs.

## Compatibility and stability

- Supported service API: **FHIR Validation Service 1.0.x, 1.1.x and 1.2.x** (`fvs_client.SUPPORTED_API`).
  `packages.list()`, `packages.delete()` and `contexts.get()` need 1.1.0 or later;
  `packages.profiles()` needs 1.2.0 or later.
- The SDK follows [Semantic Versioning](https://semver.org/). While it is **0.x**, breaking
  changes can happen in minor releases and are flagged **BREAKING** in the
  [changelog](CHANGELOG.md).

## Documentation

Full guides and the API reference: <https://nazrulworld.github.io/fhir-validation-service-pyclient/>

- [Installation](https://nazrulworld.github.io/fhir-validation-service-pyclient/installation/)
  and [Quick start](https://nazrulworld.github.io/fhir-validation-service-pyclient/quickstart/)
- [Validation](https://nazrulworld.github.io/fhir-validation-service-pyclient/validation/)
- [IG packages & contexts](https://nazrulworld.github.io/fhir-validation-service-pyclient/packages-and-contexts/)
- [Errors & retries](https://nazrulworld.github.io/fhir-validation-service-pyclient/errors-and-retries/)
- [Async & batch](https://nazrulworld.github.io/fhir-validation-service-pyclient/async-and-batch/)

## License

[Apache License 2.0](LICENSE). FHIR® and HL7® are registered trademarks of Health Level Seven
International; this project is not affiliated with HL7.
