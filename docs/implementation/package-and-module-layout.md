# Package and Module Layout

This implementation reference owns the current package shape, source modules, dependency placement, configuration assembly, and file-extension procedures for **A Healthy DNS**.

The [architecture](../architecture.md) owns stable boundaries and dependency direction. [Engineering rules](../engineering-rules.md) owns repository-wide constraints. This file describes how those boundaries are currently represented in source.

## Runtime and packaging

| Item | Current owner |
|---|---|
| Python minimum | `pyproject.toml:[project].requires-python` |
| Package version | `pyproject.toml:[project].version` |
| Build-system dependencies | `pyproject.toml:[build-system].requires` |
| Runtime dependencies | `pyproject.toml:[project].dependencies` |
| Test dependencies | `pyproject.toml:[project.optional-dependencies].test` |
| Console entry point | `pyproject.toml:[project.scripts]` |
| Application package | `indisoluble/a_healthy_dns/` |
| Mirrored test root | `tests/indisoluble/a_healthy_dns/` |

The console script `a-healthy-dns` dispatches to `indisoluble.a_healthy_dns.main:main`. `indisoluble` and `indisoluble.a_healthy_dns` are regular packages with `__init__.py`; the project does not rely on PEP 420 namespace-package behaviour.

`pyproject.toml` is authoritative for exact Python package dependency constraints. Its `[build-system].requires` entries are Python-level requirements for executing the package build system; container build tools and base-image packages instead follow `Dockerfile` and the repository's container build rules. Build-system requirements remain build-time-only; the container builder uses them while populating a production virtual environment that contains only the application and runtime dependencies. Runtime dependencies currently provide DNS/zone/signing primitives (`dnspython`) and cryptographic key support (`cryptography`). Test dependencies provide pytest and coverage integration. Keep upper bounds at the next major version unless a dependency-policy change is explicitly in scope.

## Module layers

| Layer | Modules | Current responsibility |
|---|---|---|
| Entry point | `main.py` | CLI parser, logging, process composition, UDP server, signals, cleanup |
| Server orchestration | `dns_server_zone_updater_threaded.py`, `dns_server_udp_handler.py` | Background-loop lifecycle and UDP request/response handling |
| Domain services | `dns_server_config_factory.py`, `dns_server_zone_updater.py` | Validated DNS configuration, health/publication decisions, zone writes |
| Records and values | `records/*.py` | Immutable health values, origins, rdataset factories, TTL/signature timing |
| Primitive tools | `tools/*.py` | IPv4/port/name validation, normalization, clock access, TCP connection attempt |

Imports flow down this table. A lower layer must not import a higher one.

## Configuration assembly

`dns_server_config_factory.make_config()` is the startup assembly boundary for DNS-domain state. It validates and returns this immutable shape:

```python
class DnsServerConfig(NamedTuple):
    zone_origins: ZoneOrigins
    primary_name_server: str
    name_servers: frozenset[str]
    a_records: frozenset[AHealthyRecord]
    ext_private_key: ExtendedPrivateKey | None
```

Current assembly sequence:

1. `_make_zone_origins()` parses alias JSON and constructs `ZoneOrigins` from the primary and aliases.
2. `_make_a_records()` parses the non-empty resolution object, delegates each entry to `_make_healthy_a_record()`, and rejects distinct input keys that identify the same case-insensitive DNS owner.
3. `_make_name_servers()` validates a non-empty JSON list, converts targets to absolute names, and preserves the first input as the deterministic SOA MNAME.
4. `_make_private_key()` loads and validates optional PEM key material and constructs the private-key/DNSKEY pair.
5. `make_config()` returns `None` on any failed domain validation; `_main()` converts that result into startup failure.

Every configured `AHealthyIp` starts with `is_healthy=False`, including static entries whose `health_port` is `None`. Publication state is deliberately assigned by the updater; see [zone update and query processing](zone-update-and-query-processing.md#publication-state).

Listener port, log level, minimum refresh interval, and health-check timeout are process or component settings rather than fields in `DnsServerConfig`. `main.py` parses them; updater constructors validate positive timing values; `socketserver.UDPServer` validates and binds the listener.

When adding a DNS-zone field, extend `DnsServerConfig` and validate it in this factory. When adding a process-only concern, keep it at the narrowest composition or component boundary unless several domain components genuinely need it.

## Source package layout

```text
indisoluble/a_healthy_dns/
├── main.py
├── dns_server_config_factory.py
├── dns_server_udp_handler.py
├── dns_server_zone_updater.py
├── dns_server_zone_updater_threaded.py
├── records/
│   ├── a_healthy_ip.py
│   ├── a_healthy_record.py
│   ├── a_record.py
│   ├── dnssec.py
│   ├── ns_record.py
│   ├── soa_record.py
│   ├── time.py
│   └── zone_origins.py
└── tools/
    ├── can_create_connection.py
    ├── is_valid_ip.py
    ├── is_valid_port.py
    ├── is_valid_subdomain.py
    ├── normalize_ip.py
    └── uint32_current_time.py
```

### `records/`

Use `records/` for:

- DNS rdataset construction for generated zone data;
- immutable record and health-state values;
- primary/alias origin values;
- TTL, SOA, and signature timing derivation; and
- signing input and lifetime containers.

Do not place network I/O, threading, CLI parsing, or process lifecycle here.

### `tools/`

Use `tools/` for low-level helpers with no imports from `records/` or higher layers. Most are pure primitive validators or converters. The deliberate side-effecting exceptions are the raw TCP connectivity probe and raw system-clock reader.

Do not place DNS wire-message classification or DNS rdataset construction here.

### Package root

Keep server-level composition, request handling, updater services, and configuration assembly at `indisoluble/a_healthy_dns/` while the package remains this size. A new subpackage requires a coherent domain grouping that existing boundaries cannot express.

## Test layout

The ordinary test tree mirrors the source package:

```text
tests/indisoluble/a_healthy_dns/
├── records/test_*.py
├── tools/test_*.py
├── test_*.py
└── rfc_conformance/
    ├── conftest.py
    ├── support.py
    └── test_rfc_<number>.py
```

The `rfc_conformance/` package is the intentional exception to source mirroring: it groups executable protocol evidence by applicable RFC. Test placement, categories, fixtures, and naming are canonical in [testing](../testing.md).

## Placement guide

| Change | Default location | Also inspect |
|---|---|---|
| DNS record factory or health/domain value | `records/` | Timing/signing reference and mirrored tests |
| Primitive validation, conversion, raw clock, or raw TCP helper | `tools/` | Callers and mirrored tests |
| Configuration field or validator composition | `dns_server_config_factory.py` | `DnsServerConfig`, CLI/config reference, tests |
| CLI flag or process composition | `main.py` | Configuration reference, lifecycle tests |
| Publication or zone-write behaviour | `dns_server_zone_updater.py` | Architecture, requirements, updater tests |
| Background-loop lifecycle | `dns_server_zone_updater_threaded.py` | Shutdown architecture and threaded tests |
| DNS query classification or serialization | `dns_server_udp_handler.py` | RFC conformance and protocol tests |
| Level 1 protocol evidence | `tests/.../rfc_conformance/test_rfc_<number>.py` | `RFC-conformance.md` mapping |
| General long-form documentation | `docs/` or a focused existing subdirectory | Documentation index and direct links |
| CI/CD automation | `.github/workflows/` | Workflow and release documentation |

## Extension procedures

### Add or change a CLI argument

1. Define parser name, destination, default, and validation at the composition boundary.
2. Add the value to `DnsServerConfig` only if it is shared DNS-domain configuration.
3. Extend parser and configuration-factory tests at the boundary that owns rejection.
4. Update the [configuration reference](../configuration-reference.md); update requirements only if observable behaviour or a durable constraint changes.

### Add a record type or query policy

1. Decide whether the change is configured zone data, generated zone data, or synthesized response data.
2. Put record construction in `records/` and request classification in the UDP handler; do not create a second response pipeline.
3. Update the architectural boundary only if component responsibility changes.
4. Update [RFC conformance](../RFC-conformance.md) and its executable evidence for every wire-level change.

### Add a background resource

1. Keep its sequential domain logic separate from the threading wrapper.
2. Provide an abort/stop boundary that participates in `main.py` cleanup.
3. Document lifecycle and concurrency changes in [architecture](../architecture.md).
4. Add deterministic lifecycle tests that do not depend on wall-clock sleeps or external services.
