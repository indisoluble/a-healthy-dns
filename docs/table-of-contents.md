# Documentation Index

This index provides human reading paths, maintainer task routing, and canonical topic ownership for **A Healthy DNS**.

The primary returning-maintainer route is:

```text
README -> Project brief -> Architecture
```

That route explains identity, scope, lifecycle, components, flows, concurrency, and invariants without requiring source-level references.

## Start by reader intent

| I need to… | Read |
|---|---|
| Understand what the project is and get one working query | [`README.md`](../README.md) |
| Understand the use case, modes, lifecycle, goals, and non-goals | [Project brief](project-brief.md) |
| Recover the system model and concurrency boundaries | [Architecture](architecture.md) |
| Run locally from source | [`README.md`](../README.md#quick-start-from-source), then [configuration](configuration-reference.md) |
| Deploy or harden with Docker or AWS ECS Anywhere | [Docker deployment](docker.md) |
| Configure records, zones, nameservers, timing, or signing | [Configuration reference](configuration-reference.md) |
| Understand DNS response codes, flags, sections, and supported RFCs | [RFC conformance](RFC-conformance.md) |
| Diagnose a missing, stale, refused, or unexpected answer | [Troubleshooting](troubleshooting.md) |
| Understand durable product, reliability, or security constraints | [Requirements](requirements.md) |
| Understand why a durable design choice exists | [Decisions](decisions.md) |
| Check accepted internal-quality compromises and future-change constraints | [Technical debt](technical-debt.md) |

## Route by maintainer task

| Task | Canonical route |
|---|---|
| Modify query parsing or authoritative response behaviour | [RFC conformance](RFC-conformance.md) -> [query processing](implementation/zone-update-and-query-processing.md#query-processing) -> RFC tests |
| Modify health checks or publication transitions | [Requirements](requirements.md#static-and-health-checked-publication) -> [architecture updater flow](architecture.md#updater-and-publication-flow) -> [publication implementation](implementation/zone-update-and-query-processing.md) |
| Modify TTL, SOA, or DNSSEC timing | [Timing and DNSSEC](implementation/timing-and-dnssec.md) -> timing/updater tests -> [configuration](configuration-reference.md) if inputs change |
| Add or change CLI configuration | [Configuration reference](configuration-reference.md) -> [configuration assembly](implementation/package-and-module-layout.md#configuration-assembly) -> parser/factory tests |
| Change runtime components, concurrency, or shutdown | [Architecture](architecture.md) -> [decisions](decisions.md) when rationale changes -> focused implementation reference |
| Add, move, or layer source code | [Engineering rules](engineering-rules.md) -> [package and module layout](implementation/package-and-module-layout.md) |
| Apply Python naming, imports, typing, or class layout | [Python conventions](implementation/python-conventions.md) |
| Write or run tests | [Testing](testing.md) |
| Change Docker image or Docker/ECS Anywhere deployment behaviour | [Docker deployment](docker.md) plus [container build rules](engineering-rules.md#container-build-rules) |
| Diagnose runtime behaviour | [Troubleshooting](troubleshooting.md), then the owner linked from the relevant symptom |
| Change CI gates or workflow dependencies | [Workflow](workflow.md) and `.github/workflows/` |
| Prepare or correct a release | [Release](release.md) |
| Check known future-change constraints before modifying an affected area | [Technical debt](technical-debt.md) -> the linked canonical owner and repository evidence |
| Restructure documentation or canonical ownership | This index, [`AGENTS.md`](../AGENTS.md#12-documentation-synchronization-and-quality), and every affected topic owner |

## Documentation progression

### Orientation and stable behaviour

- [`README.md`](../README.md) — identity, shortest quick starts, immediate verification, concise behaviour, and navigation.
- [Project brief](project-brief.md) — purpose, intended operators, modes, capabilities, mental model, lifecycle, goals, and non-goals.
- [Requirements](requirements.md) — externally observable behaviour and durable constraints with stable IDs.
- [Architecture](architecture.md) — system context, components, data/control flow, concurrency, lifecycle, dependency direction, and invariants.
- [Decisions](decisions.md) — context, selected choices, rationale, alternatives, and consequences.
- [Technical debt](technical-debt.md) — accepted internal-quality deficiencies and compromises that constrain future changes.

### Engineering and implementation

- [Engineering rules](engineering-rules.md) — repository-wide project-specific constraints, sources of truth, pattern changes, and container build rules.

#### Implementation references

- [Package and module layout](implementation/package-and-module-layout.md) — current modules, configuration assembly, dependency placement, file placement, and extension procedures.
- [Python conventions](implementation/python-conventions.md) — naming, imports, declarations, headers, validators, class layout, logging, and types.
- [Zone update and query processing](implementation/zone-update-and-query-processing.md) — exact publication, transaction, threading, and request-processing algorithms.
- [Timing and DNSSEC](implementation/timing-and-dnssec.md) — workload bound, TTL/SOA formulas, serial generation, key loading, signing, and resign mechanics.
- [Testing](testing.md) — strategy, categories, commands, placement, isolation, coverage, and executable evidence.

### Protocol, operations, and delivery

- [RFC conformance](RFC-conformance.md) — authoritative UDP wire contract, applicable RFCs, exact scope, evidence, and gaps.
- [Configuration reference](configuration-reference.md) — CLI arguments, formats, defaults, validation, interactions, and examples.
- [Docker deployment](docker.md) — container contract, Docker and ECS Anywhere deployment patterns, port 53, keys, hardening, shutdown, verification, and upgrades.
- [Troubleshooting](troubleshooting.md) — symptom-led diagnosis, evidence, interpretation, logs, and incident handoff.
- [Workflow](workflow.md) — development validation, CI gates, documentation synchronization, and review readiness.
- [Release](release.md) — versioning, compatibility, tagging, packaging, Docker publication, verification, and correction.

## Canonical topic owners

The listed document owns the detailed explanation at that abstraction level. Other documents may retain a quick-start example, safety warning, high-level flow summary, diagnostic extract, or link.

| Material topic | Canonical detailed owner | Boundary |
|---|---|---|
| Project identity, intended use, goals, and scope | [Project brief](project-brief.md) | README keeps only public orientation. |
| Static record behaviour | [Requirements](requirements.md#static-and-health-checked-publication) | Configuration owns JSON syntax; implementation owns current mechanism. |
| Health-checked record behaviour | [Requirements](requirements.md#static-and-health-checked-publication) | TCP implementation and tests remain lower-level evidence. |
| Active-zone publication model | [Architecture](architecture.md#updater-and-publication-flow) | Exact refresh algorithm is an implementation reference. |
| Primary and alias zones | [Architecture](architecture.md#primary-and-alias-zones) | Configuration owns accepted alias input; RFC owns wire results. |
| Authoritative UDP query semantics | [RFC conformance](RFC-conformance.md#3-level-1-protocol-target) | Requirements link to this contract. |
| NXDOMAIN, NODATA, empty non-terminals, and negative authority | [RFC conformance](RFC-conformance.md#what-level-1-covers) | Troubleshooting may summarize response interpretation. |
| RFC 8482 `QTYPE=ANY` | [RFC conformance](RFC-conformance.md#513-rfc-8482--providing-minimal-sized-responses-to-dns-queries-that-have-qtypeany) | Timing reference owns only the derived TTL mechanism. |
| DNSSEC protocol scope and limitations | [RFC conformance](RFC-conformance.md#what-level-1-does-not-cover) | Configuration, implementation, and Docker own their respective inputs/mechanics/mounts. |
| Startup configuration semantics | [Configuration reference](configuration-reference.md) | Architecture summarizes startup flow. |
| CLI argument definitions and defaults | [Configuration reference](configuration-reference.md) | `main.py` is the executable source of truth. |
| Runtime component model and lifecycle | [Architecture](architecture.md#runtime-components) | Implementation references anchor current symbols. |
| Updater/query concurrency | [Architecture](architecture.md#concurrency-and-active-zone-ownership) | Thread mechanics remain in implementation. |
| Zone-write atomicity | [Architecture](architecture.md#concurrency-and-active-zone-ownership) | Exact `dns.versioned.Zone` transaction is implementation detail. |
| Timing derivation | [Timing and DNSSEC](implementation/timing-and-dnssec.md) | `records/time.py` is the executable formula owner. |
| Graceful shutdown | [Architecture](architecture.md#shutdown-lifecycle) | Docker owns container stop procedure; troubleshooting owns diagnosis. |
| Package dependency direction | [Architecture](architecture.md#package-dependency-direction) | Implementation references map current modules onto the layers. |
| Physical package and file placement | [Package and module layout](implementation/package-and-module-layout.md) | Engineering rules link to the placement guide. |
| Python implementation conventions | [Python conventions](implementation/python-conventions.md) | Test-only conventions remain in testing. |
| Docker and ECS Anywhere deployment and hardening | [Docker deployment](docker.md) | Engineering rules own repository-side image constraints. |
| Port-53 security model and rationale | [D008](decisions.md#d008---use-network-namespace-sysctl-as-the-canonical-privileged-port-binding-strategy) | R24 states the durable constraint. |
| Port-53 deployment procedure | [Docker deployment](docker.md#bridge-deployment-on-host-port-53) | Runtime-specific prerequisites and verification stay operational. |
| Runtime diagnostics and logging evidence | [Troubleshooting](troubleshooting.md) | Deployment setup stays in Docker. |
| Test strategy, categories, and local commands | [Testing](testing.md) | `pyproject.toml` and workflows own executable settings. |
| RFC-conformance evidence | [RFC conformance](RFC-conformance.md#6-test-coverage-mapping) | Tests are executable evidence, not the sole product contract. |
| CI validation and review readiness | [Workflow](workflow.md) | Workflow YAML is executable authority. |
| Release and correction procedure | [Release](release.md) | Release workflows and package version are executable authority. |
| Accepted internal-quality deficiencies and compromises | [Technical debt](technical-debt.md) | Excludes requirements, decisions, issues, non-goals, unselected alternatives, resolved history, and speculative improvements. |

## Proportional reading for repository changes

For non-trivial work, first consult [`AGENTS.md`](../AGENTS.md), this index, directly affected files, and adjacent tests/configuration/operations. Add the topic owners routed above according to scope. Read the full documentation set only when the change affects documentation structure, project scope, architecture, repository-wide rules, or several domains.

When sources disagree, apply the precedence in [`AGENTS.md`](../AGENTS.md#7-repository-source-precedence-and-conflicts) and correct the stale owner; do not create a blended duplicate.
