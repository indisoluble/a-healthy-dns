# Project Brief

This is the human-oriented overview of **A Healthy DNS**. It owns project identity, purpose, intended use, goals, non-goals, and the concise system mental model.

For durable behaviour use the [requirements](requirements.md); for component boundaries and lifecycle use the [architecture](architecture.md); for exact DNS response semantics use [RFC conformance](RFC-conformance.md).

## Purpose

A Healthy DNS is a small authoritative UDP DNS server for operators who want selected IPv4 service names to follow TCP backend health without introducing an external DNS control plane. A deployment serves one primary hosted zone and may expose the same record state through additional alias zones.

The project supports two first-class publication modes in one configuration:

| Mode | Operator supplies | Publication behaviour |
|---|---|---|
| Static | One or more IPv4 addresses | The updater publishes the addresses without a network probe. |
| Health-checked | One or more IPv4 addresses and one TCP health port | The updater publishes only addresses whose TCP connection check succeeds. |

Both modes use the same active in-memory zone and can coexist under different owner names. Static means “not health-gated”; it does not bypass the updater lifecycle.

## Intended operators and use cases

The intended operator can delegate or directly query an authoritative zone, expose a UDP listener, and ensure the DNS process can reach any configured health ports. Typical uses are:

- a small service zone whose `A` answers should remove unreachable backends;
- a mixed zone where only selected names need health-aware publication;
- several equivalent domain names that should share publication and health state;
- a direct Python process, a hardened non-root Docker deployment, or an AWS ECS Anywhere task on an external VM.

The server has no database, replication protocol, or live control plane. Each instance derives its own active zone from startup configuration and local health observations.

## Capabilities

- Authoritative Internet-class DNS queries over UDP for one primary zone and optional alias zones.
- Generated apex `SOA` and `NS` records and configured IPv4 `A` records.
- Static, health-checked, and mixed record configurations.
- Continuous TCP health checks and automatic answer-set changes.
- Atomic replacement of a versioned in-memory zone while queries continue reading a consistent version.
- Exact negative-response behaviour, malformed-query handling, fixed-512-byte EDNS(0) interoperability, UDP truncation, and RFC 8482 `QTYPE=ANY` minimization within the declared [Level 1 protocol target](RFC-conformance.md#3-level-1-protocol-target).
- Optional DNSSEC signing that publishes generated DNSKEY, NSEC, and RRSIG artifacts.
- Direct CLI, Docker, and AWS ECS Anywhere deployment through one startup-time CLI surface.
- Graceful `SIGINT` and `SIGTERM` shutdown.

## Goals

1. Remove unhealthy health-checked addresses from authoritative `A` answers without manual zone edits.
2. Preserve ordinary static publication where health gating is not wanted.
3. Keep the query path independent from slow health probes.
4. Give readers an all-or-nothing active-zone view during publication changes.
5. Reuse one publication state for the primary zone and all aliases.
6. Keep configuration, operation, and deployment small enough for a single process or container.
7. Make the supported DNS protocol boundary explicit and executable through conformance tests.

## Non-goals and protocol boundaries

- Recursive or iterative resolution, forwarding, and caching.
- DNS query service over TCP, including retry after a truncated UDP answer.
- AXFR, IXFR, dynamic update, notify, or cross-instance replication.
- IPv6 `AAAA` publication.
- CNAME, DNAME, wildcard synthesis, delegation referral, or glue construction.
- EDNS payloads larger than 512 bytes, EDNS option-specific processing, DNS Stateful Operations, or a general-purpose record-loading surface.
- ICMP, HTTP, or application-specific health checks; checks are TCP-connect only.
- Weighted, geographic, or policy-based traffic routing.
- Live configuration reload; record and zone changes require restart.
- Full DNSSEC authoritative-server semantics. The minimal EDNS(0) response envelope does not interpret the DO bit, automatically augment signed answers, or construct authenticated denial.

The exact supported and unsupported wire behaviours are authoritative in [RFC conformance](RFC-conformance.md).

## System mental model

```mermaid
flowchart LR
    A[Startup CLI or container arguments] --> B[Validate and assemble configuration]
    B --> C[Build initial in-memory zone]
    C --> D[Serve authoritative UDP queries]
    B --> E[Run background publication loop]
    E --> F[Probe health-checked IPs<br/>publish static IPs]
    F --> G[Atomically replace active zone<br/>when state or signatures change]
    G --> D
```

The query service and updater share the active zone, not mutable health objects. The updater is the only writer; query handling is read-only.

### Startup

1. The CLI parser collects startup-only process and DNS arguments.
2. Configuration assembly validates zones, names, record shapes, IPv4 addresses, health ports, nameservers, and optional signing material.
3. Invalid configuration stops startup with a non-zero result before the UDP service is created.
4. The updater synchronously creates an initial zone with apex data and optional DNSSEC artifacts.
5. A background thread begins its first publication refresh, and the process binds the UDP listener.

Configured `A` entries begin unpublished. Static addresses become publishable and health-checked addresses receive their first result during the first background refresh, so an immediate startup query can precede their first appearance.

### Query flow

Each UDP request is parsed and validated before it is matched to the primary or an alias zone. Plain requests remain plain DNS; a valid EDNS(0) request receives a fixed 512-byte EDNS(0) response envelope, while an unsupported EDNS version receives `BADVERS` before zone lookup. An in-zone query reads one committed zone version and returns an answer, NODATA, NXDOMAIN, or a minimized `ANY` response as defined by the protocol contract. Out-of-zone and unsupported-class queries are refused. The query path never performs a health check or writes zone state.

### Publication and health transitions

The updater periodically walks configured owners. Static addresses are marked publishable without a probe; health-checked addresses are tested with a TCP connection timeout. If the resulting publication snapshot differs from the previous snapshot, the updater rebuilds all base records and optional signing artifacts inside one transaction. Readers see either the previous committed version or the complete replacement.

When a health-checked address changes from healthy to unhealthy, it disappears on that rebuild. If no address remains publishable for an owner, no `A` node is published for that owner; DNS name-existence rules then determine whether a query is NXDOMAIN or NODATA. A recovery follows the same path in reverse. Alias-zone queries see the same transition because aliases share the primary zone state.

### Shutdown

`SIGINT` or `SIGTERM` stops the UDP serving loop, signals the background updater, waits for its bounded termination attempt, and closes the server context. An in-progress connection attempt may run until its configured timeout before the updater observes the stop signal.

## Major components

| Component | Responsibility |
|---|---|
| Process entry point | Parse arguments, configure logging, assemble components, bind UDP, and coordinate signals and cleanup. |
| Configuration factory | Validate DNS-domain configuration and produce immutable startup configuration. |
| Zone updater | Own health interpretation, publication snapshots, zone rebuilding, and optional signing. |
| Threaded updater | Run refreshes outside the query-serving thread and coordinate stop requests. |
| Versioned zone | Hold committed authoritative state and provide reader/writer transactions. |
| UDP handler | Parse and classify one request and serialize one bounded UDP response without changing publication state. |
| Record and timing modules | Construct DNS datasets, immutable health values, TTLs, signature lifetimes, and zone-origin mappings. |

## Major invariants

- One updater owns all runtime publication decisions and zone writes.
- Query handling is read-only and does not wait for health probes.
- A zone replacement is atomic; partial rebuilds are never visible.
- Health-state values are replaced rather than mutated.
- Alias zones share primary-zone state instead of owning copies.
- Timing values derive from refresh inputs rather than independent hard-coded TTLs.
- DNSSEC remains optional and isolated from ordinary query classification.
- The Docker runtime remains non-root; port-53 exposure does not require changing the image to run as root.

## Where to go next

| Need | Canonical document |
|---|---|
| Observable behaviour, reliability, compatibility, and security constraints | [Requirements](requirements.md) |
| Components, flows, concurrency, lifecycle, and dependency direction | [Architecture](architecture.md) |
| Exact DNS wire behaviour and evidence | [RFC conformance](RFC-conformance.md) |
| CLI formats, defaults, validation, and interactions | [Configuration reference](configuration-reference.md) |
| Docker and AWS ECS Anywhere deployment, port 53, keys, hardening, and upgrades | [Docker deployment](docker.md) |
| Runtime diagnosis | [Troubleshooting](troubleshooting.md) |
| Current source symbols and extension mechanics | [Implementation references](table-of-contents.md#implementation-references) |
