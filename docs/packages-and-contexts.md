# IG packages & validator contexts

Validation against an Implementation Guide needs two things on the service:

1. the IG **package** is *stored* (uploaded, or registered from the package registry);
2. a **validator context** for it is *included* for the FHIR version (pre-built on every instance).

These are administrative operations: they need an **ADMIN** API key (and, if the operator set an
admin network allowlist, a call from an allowed network). A VALIDATE key gets
`PermissionDeniedError`.

```python
from fvs_client import AccessChange, Client, IgRef, TerminologySettings

with Client("https://fvs.example.org", api_key="<ADMIN key>") as admin:
    reg = admin.packages.register("hl7.fhir.uv.ips", "1.1.x")  # → concrete version
    deps = admin.packages.dependencies(reg.name, reg.version)
    inc = admin.contexts.include(
        "R4",
        IgRef(reg.name, reg.version),
        terminology=TerminologySettings(mode="server", server="https://tx.fhir.org/r4"),
    )
    print(inc.key, inc.resolved)  # hl7.fhir.uv.ips#1.1.0 [...]

    admin.contexts.update("R4", inc.key, AccessChange(shareable=False))
    admin.contexts.exclude("R4", inc.key)  # the package stays stored
```

## Packages: `client.packages`

| Method | Service operation | Notes |
|--------|-------------------|-------|
| `upload(archive, shareable=True)` | `POST /igs/upload` | path or binary file; streamed |
| `register(name, version="latest", download_url=None, include_dependencies=True, shareable=True)` | `POST /igs/register` | exactly one of `name` / `download_url`; version exact, `latest` or a series (`1.2.x`) |
| `update(name, version, AccessChange(...))` | `PATCH /igs/{name}/{version}` | `shareable` and/or `owner` |
| `list()` | `GET /igs` | **needs service 1.1**; your organisation's packages plus every shareable one, as a `PackageList` of `PackageInfo` (name, version, `source`, size, owner, shareable) |
| `delete(name, version)` | `DELETE /igs/{name}/{version}` | **needs service 1.1**; exact version only; raises `PackageInUseError` while a context uses it; dependencies and other versions stay stored |
| `dependencies(name, version)` | `GET …/dependencies` | VALIDATE key is enough |
| `profiles(name, version)` | `GET …/profiles` | **needs service 1.2**; VALIDATE key is enough; the package's StructureDefinitions as `PackageProfiles` of `PackageProfile` (url, version, name, type, kind, derivation, abstract), with `provides(url)` |
| `files(name, version)` | `GET …/conformance` | **deprecated** by the service; emits `DeprecationWarning`; use `profiles()` instead |

## Validator contexts: `client.contexts`

| Method | Service operation | `ig` accepts |
|--------|-------------------|--------------|
| `include(fhir_version, ig, shareable=None, terminology=None)` | `POST /{version}/validator` | `name`, `name#1.2.0`, `name#latest`, `name#1.2.x`, or two IGs (`IgRef` tuple or `"a#1|b#2"`) |
| `exclude(fhir_version, ig)` | `DELETE /{version}/validator` | exact `name#version` or a two-IG key |
| `update(fhir_version, ig, AccessChange(...))` | `PATCH /{version}/validator` | exact `name#version` or a two-IG key |
| `get(fhir_version)` | `GET /{version}/validator` | (no `ig`) **needs service 1.1**; the committed state as a `ContextInfo`: `revision`, `active`, the `included` keys and one `ContextEntry` per context |

`ContextInfo.included` holds the same `name#version` (or `A#a|B#b`) strings as
`IncludeResult.included` and `ExcludeResult.included`, so keys can be compared directly. A
`ContextEntry` has `owner`, `shareable` and `terminology` only for contexts you may use.
`ContextInfo` is not `ValidationContextInfo`: the latter describes the context one validation
used.

`AccessChange` needs at least one of `shareable`, `owner` (an organisation's short name,
`^[A-Za-z0-9_-]{2,32}$`; ownership transfers are for system-organisation administrators only) and
`terminology` (contexts only).

## Which profiles does a package provide?

`packages.profiles()` lists the StructureDefinitions in the package's own conformance content,
read from the resources rather than from file names (dependencies and examples are not listed).
It needs FHIR Validation Service 1.2.0 or later; older services answer `NotFoundError`
(`ProblemType.NOT_FOUND`), while a package that is not stored, or that your organisation may not
read, gives `NotFoundError` with `ProblemType.PACKAGE_NOT_FOUND`.

```python
from fvs_client import Client

with Client("https://fvs.example.org", api_key="<VALIDATE key>") as fvs:
    listing = fvs.packages.profiles("hl7.fhir.uv.ips", "1.1.0")
    for profile in listing:
        print(profile.url, profile.type, profile.derivation)

    patient = "http://hl7.org/fhir/uv/ips/StructureDefinition/Patient-uv-ips|1.1.0"
    if not listing.provides(patient) and listing.unreadable:
        print("the listing may be incomplete:", listing.unreadable)
```

`provides(url)` compares canonical URLs exactly (case-sensitive, no normalisation) and ignores a
`|version` suffix on `url` as well as the profiles' own versions. `unreadable` lists files the
service could not read as JSON; when it is not empty, `profiles` may be incomplete and a `False`
from `provides()` may be wrong.

Replacing the deprecated `packages.files()`:

```python
# before: guessing from file names
files = fvs.packages.files("hl7.fhir.uv.ips", "1.1.0").files
looks_present = any("Patient-uv-ips" in f for f in files)
# after: the canonical URL
present = fvs.packages.profiles("hl7.fhir.uv.ips", "1.1.0").provides(
    "http://hl7.org/fhir/uv/ips/StructureDefinition/Patient-uv-ips"
)
```

## Purge a package safely

`packages.list()`, `contexts.get()` and `packages.delete()` need FHIR Validation Service 1.1.0
or later (`packages.profiles()` needs 1.2.0); a 1.0 service answers `list()` with `NotFoundError` and the other two with
`BadRequestError` (`ProblemType.METHOD_NOT_ALLOWED`). Code that must also run against older SDK
releases can check for support with `callable(getattr(client.packages, "list", None))`.

```python
from fvs_client import Client, PackageInUseError

with Client("https://fvs.example.org", api_key="<ADMIN key>") as admin:
    for package in admin.packages.list():
        print(package.name, package.version, package.source, package.size)

    key = "hl7.fhir.uv.ips#1.1.0"
    if key in admin.contexts.get("R4").included:
        admin.contexts.exclude("R4", key)
    try:
        admin.packages.delete("hl7.fhir.uv.ips", "1.1.0")
    except PackageInUseError as e:  # another FHIR version (or a two-IG context) still uses it
        for user in e.used_by:
            print("still used by", user.fhir_version, user.context)
```

A context counts as using the package when it includes it, has it as one of its two IGs, or has
it among its resolved dependencies, whether active or not.

## Retries

Administrative operations change state, so they are **not** retried by default. Pass
`retries=N` to a call (or set `RetryConfig(admin_max_retries=N)`) to retry 429/503 answers,
where the service did not perform the change. A connection failure or timeout is never retried
for these operations, including `packages.delete`. The reads `packages.list()`,
`packages.profiles()` and `contexts.get()` change nothing, so they retry like validation
(`max_retries`).
