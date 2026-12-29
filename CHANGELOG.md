# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html). While the version is 0.x,
breaking changes can happen in any minor release and are marked **BREAKING**.

## [0.3.0] - 2026-12-29

Adds support for FHIR Validation Service API **1.2** while keeping **1.0.x** and **1.1.x**
supported.

### Added

- `packages.profiles(name, version)` (`GET /igs/{name}/{version}/profiles`): the
  StructureDefinitions of a stored IG package, read from the resources rather than from file
  names, as `PackageProfiles` (iterable, sized, with `unreadable`, `meta`, `raw`) of
  `PackageProfile` (`url`, `version`, `name`, `type`, `kind`, `derivation`, `abstract`). A
  VALIDATE key is enough.
- `PackageProfiles.provides(url)`: an exact canonical-URL check that ignores a `|version` suffix.
- `packages.profiles()` needs service 1.2.0 or later; older services raise `NotFoundError`
  (`ProblemType.NOT_FOUND`).

### Changed

- The `packages.files()` deprecation warning and docstring now name `packages.profiles()` as the
  replacement.
- Supported service API is now 1.0.x, 1.1.x and 1.2.x; `SUPPORTED_API` is `"1.2"` (was `"1.1"`).
- The pinned service contract snapshot used by the contract tests is now 1.2.0; the integration
  tests also run against FVS 1.2.0.

## [0.2.0] - 2026-12-28

Adds support for FHIR Validation Service API **1.1** while keeping **1.0.x** supported
([#22](https://github.com/nazrulworld/fhir-validation-service-pyclient/issues/22)).

### Added

- `packages.list()` (`GET /igs`): the stored IG packages the caller may see, as a
  `PackageList` (iterable, sized, with `meta`/`raw`) of `PackageInfo` with `source`
  (`PackageSource`: `downloaded`, `uploaded`, `unknown`), size, owner and sharing.
- `packages.delete(name, version)` (`DELETE /igs/{name}/{version}`): delete one exact package
  version. Never retried after a connection failure or timeout.
- `contexts.get(fhir_version)` (`GET /{version}/validator`): the committed validator state of a
  FHIR version as a `ContextInfo` (revision, active flag, included keys, one `ContextEntry`
  per context).
- `PackageInUseError` (a `ConflictError`) for the new `ProblemType.PACKAGE_IN_USE`, with
  `used_by` (`PackageUser`: FHIR version and context key); also `Problem.used_by`.
- The three new operations need service 1.1.0 or later; on a 1.0 service they raise
  `NotFoundError` (`list`) or `BadRequestError` with `method-not-allowed` (`delete`, `get`).

### Changed

- Supported service API is now 1.0.x and 1.1.x; `SUPPORTED_API` is `"1.1"` (was `"1.0"`).
- The pinned service contract snapshot used by the contract tests is now 1.1.0.
- The integration tests run against both FVS 1.0.0 and 1.1.0. Before, CI ran the service's
  `latest` image by mistake instead of 1.0.0.

## [0.1.0] - 2026-11-26

First release, supporting FHIR Validation Service API **1.0.x** on Python **3.11–3.15**. Specification:
[`specs/001-fvs-python-sdk/spec.md`](specs/001-fvs-python-sdk/spec.md).

### Added

- `Client.validate()`: validate a resource given as a dict, JSON/XML `str`/`bytes`, or a file
  (streamed), for STU3/R4/R4B/R5, with an optional IG (single or two-IG), extra profiles and a
  per-request terminology server/mode. Returns `ValidationResult`, a FHIR `OperationOutcome`
  (JSON or XML) or the `RawResponse` (`raw=True`).
- Local checks of the service's documented limits (`InputError`, nothing sent).
- Typed errors under `FVSError`, carrying the RFC 9457 problem (all 27 documented problem
  types), request id and rate-limit information.
- Bounded automatic retries for 429/503 (honouring `Retry-After`) and connection failures.
- `AsyncClient`: the same API as `Client` for asyncio and trio applications.
- `validate_many()` on both clients: concurrent batch validation with a concurrency limit, one
  result or error per input in input order.
- `client.contexts` (`include`, `exclude`, `update`) and `client.packages` (`upload`,
  `register`, `update`, `dependencies`, deprecated `files`) for IG administration, with
  `AccessChange` and typed results; administrative calls are not retried unless asked.
- `client.health` (`check`, `liveness`, `readiness`): typed reports, no API key needed; a 503
  with a report is returned (`is_ready`/`is_healthy` false) instead of raised.
- Immutable, typed result models with `to_dict()` and the original body in `raw`.
- Package metadata: Apache-2.0, `py.typed`, PEP 621/639; docs site; release by tag with PyPI
  Trusted Publishing.
