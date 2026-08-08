# Engineering Rules

This document owns repository-wide, project-specific engineering constraints for **A Healthy DNS**. General agent workflow and documentation policy remain solely in [`AGENTS.md`](../AGENTS.md); Python syntax and layout conventions are in [Python conventions](implementation/python-conventions.md).

## Architectural change boundary

The invariants listed in [architecture](architecture.md#durable-architectural-invariants) are repository design contracts. A change that alters one of them is an architecture change even if its code diff is local.

Such a change must update, in the same coherent change:

- the component and flow model in `architecture.md`;
- affected observable requirements;
- decision rationale when the accepted choice or trade-off changes;
- focused implementation references;
- automated evidence; and
- affected configuration or operational documentation.

Implementation may change without an architecture update when the documented boundary, flow, lifecycle, concurrency property, and invariant remain true.

## Changing established patterns

- Determine whether the affected shape is an architectural invariant, repository rule, current implementation pattern, or example.
- Change an invariant only when the task explicitly changes that contract.
- A current pattern may be replaced within scope when the replacement preserves higher-level requirements and is simpler, clearer, or more maintainable.
- Keep a pattern change separate from unrelated cleanup, reformatting, dependency upgrades, or behaviour changes.
- Record the rationale in the narrowest canonical owner and update tests that demonstrate the preserved or changed contract.

## Sources of truth

| Concern | Canonical implementation or metadata owner | Canonical documentation owner |
|---|---|---|
| Package version | `pyproject.toml:[project].version` | [Release](release.md) |
| Python floor and dependencies | `pyproject.toml` | [Package and module layout](implementation/package-and-module-layout.md) |
| CLI option names and parser defaults | `indisoluble/a_healthy_dns/main.py` | [Configuration reference](configuration-reference.md) |
| DNS configuration validation and assembly | `dns_server_config_factory.py` | [Configuration reference](configuration-reference.md) |
| Runtime components, flows, concurrency, and lifecycle | Composition and service modules | [Architecture](architecture.md) |
| Publication and query algorithms | Zone updater and UDP handler modules | [Zone update and query processing](implementation/zone-update-and-query-processing.md) |
| DNS timing formulas | `records/time.py` and `_calculate_max_interval()` | [Timing and DNSSEC](implementation/timing-and-dnssec.md) |
| DNS wire contract | UDP handler plus RFC tests | [RFC conformance](RFC-conformance.md) |
| Test taxonomy and commands | `pyproject.toml`, tests, and workflow definitions | [Testing](testing.md) |
| CI gates | `.github/workflows/` | [Workflow](workflow.md) |
| Release automation | Release workflow files and `pyproject.toml` | [Release](release.md) |
| Container image contract | `Dockerfile` | [Docker deployment](docker.md) |

Code and metadata remain authoritative for exact executable values. Documentation explains their durable meaning, interactions, and change procedures without creating a second editable definition.

## Dependency and placement rules

- Follow the top-down dependency direction in [architecture](architecture.md#package-dependency-direction).
- Place new code at the lowest layer that can own it without importing upward.
- Keep DNS wire classification out of `tools/`.
- Keep networking, threading, CLI parsing, and process lifecycle out of `records/`.
- Keep configuration validation at the boundary where untrusted input becomes domain state; do not scatter equivalent validation among consumers.
- Use [package and module layout](implementation/package-and-module-layout.md#placement-guide) for current file placement and extension procedures.
- Declare Python-level build-system requirements and Python runtime or test dependencies only through `pyproject.toml`; do not introduce a parallel Python dependency file. Container build tools and base-image packages remain owned by `Dockerfile` and the container build rules below.

The one-writer zone model, read-only query path, immutable health snapshots, alias-state sharing, and signing boundary are owned as architecture invariants rather than duplicated here.

## Validation and documentation synchronization

- Behaviour changes require evidence at the lowest level that can observe the contract, with broader tests added when packaging, real I/O, or protocol integration is part of the behaviour.
- Time and network dependencies remain isolated in unit tests. Use [testing](testing.md) for category boundaries, placement, and commands.
- Update the canonical documentation owner whenever behaviour, configuration, architecture, operations, CI, release, or an implementation extension procedure changes.
- Keep secondary mentions contextual and link to the detailed owner instead of copying its rules or algorithms.
- A source/document conflict must be resolved using the repository precedence in [`AGENTS.md`](../AGENTS.md#7-repository-source-precedence-and-conflicts), with the stale source corrected rather than silently blended.

## Container build rules

These rules govern repository-side `Dockerfile`, Compose, and container-workflow changes. Operator procedures remain in [Docker deployment](docker.md).

- Keep the accepted two-stage Chainguard Python strategy from [D006](decisions.md#d006---use-docker-as-a-first-class-runtime-target): the `latest-dev` builder supplies build tooling and the minimal `latest` image supplies the runtime.
- Keep package build and installation tools in the builder stage. The production virtual environment contains only the application and its runtime dependencies.
- Keep the final process on the Chainguard default non-root uid `65532`; do not introduce a root runtime user.
- Keep `/app/keys` as the DNSSEC mount point with image content owned by uid `65532` and restrictive permissions.
- Keep `a-healthy-dns` as the direct image entry point; container configuration remains ordinary CLI arguments.
- Do not bake `setcap`, `libcap`, or a file capability into the image for port `53`. Prefer host `53` to container `53053` publishing; when the process must bind `53`, preserve the strategy in [D008](decisions.md#d008---use-network-namespace-sysctl-as-the-canonical-privileged-port-binding-strategy).
- Keep `no-new-privileges` in repository deployment examples. Do not add `NET_BIND_SERVICE` to baseline examples that use a non-privileged container listener.
- Keep Docker end-to-end validation on an isolated bridge network with a real backend so packaged TCP health transitions remain covered.

Changing the base-image strategy, runtime uid, key path, entry point, privileged-port strategy, or packaged integration boundary is a security/deployment contract change and must synchronize requirements, decisions, Docker guidance, examples, tests, and workflows.
