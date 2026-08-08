# Architecture

This document is the canonical owner of **A Healthy DNS** component boundaries, runtime flows, concurrency, lifecycle, dependency direction, and durable architectural invariants.

It deliberately stays above source-trace detail. Current modules, private sequencing, exact algorithms, formulas, and file placement are in the focused [implementation references](table-of-contents.md#implementation-references). Observable requirements live in [requirements](requirements.md), rationale in [decisions](decisions.md), and exhaustive DNS wire semantics in [RFC conformance](RFC-conformance.md).

## System context

One process receives startup configuration, builds an authoritative in-memory zone, serves UDP queries, and refreshes publication state from local TCP health observations.

```mermaid
flowchart LR
    O[Operator / container runtime] -->|startup arguments| C[Configuration boundary]
    C --> U[Publication updater]
    U -->|single writer transaction| Z[(Versioned active zone)]
    Q[DNS client] -->|UDP query| S[Query service]
    S -->|reader transaction| Z
    U -->|TCP connect| B[Configured backends]
    K[Optional private key] --> C
    U -->|optional signing| Z
```

The process is authoritative only for the configured primary and alias zones. It does not call upstream DNS services, persist zone state, or coordinate with other instances.

## Runtime components

| Component boundary | Responsibility | Does not own |
|---|---|---|
| Process composition | Parse process arguments, configure logging, create components, bind UDP, register signals, and sequence cleanup. | DNS field validation, query classification, or publication decisions. |
| Configuration boundary | Validate and normalize zone origins, owner names, record modes, nameservers, addresses, ports, and optional key material into immutable startup state. | Listener lifecycle, ongoing health, or zone mutation. |
| Publication updater | Interpret static and health-checked entries, maintain the current publication snapshot, construct records, decide when a rebuild is needed, and own all zone writes. | UDP request handling. |
| Threaded updater | Run updater cycles concurrently with the serving loop and translate stop requests into an abort signal and bounded join. | DNS record or query policy. |
| Versioned active zone | Publish committed zone versions through reader and writer transactions. | Health interpretation or alias matching. |
| UDP query service | Parse and validate requests, match a served origin, read one zone version, classify the result, and serialize a bounded UDP response. | Health checks, configuration mutation, or zone writes. |
| Record and timing layer | Represent immutable health values and zone origins and construct A, NS, SOA, and optional DNSSEC data with derived timing. | Threads, process lifecycle, or wire-request dispatch. |
| Low-level tools | Validate or normalize primitives, read the clock, and attempt TCP connections. | DNS message handling or component orchestration. |

Important current source anchors are listed in [package and module layout](implementation/package-and-module-layout.md).

## Configuration boundary

Configuration has two scopes:

- **DNS domain configuration** is validated and assembled once into immutable state: primary and alias origins, nameservers, configured A-record owners, and optional signing material.
- **Process configuration** remains at composition boundaries: listener port, log level, minimum update interval, and connection timeout.

The DNS configuration factory is the only assembly boundary for zone-domain values. The CLI parser owns flag names and parser defaults, while components validate timing constraints and the UDP server owns actual socket binding. There is no runtime reload path.

The complete public surface is in the [configuration reference](configuration-reference.md); current validated structures and extension steps are in [package and module layout](implementation/package-and-module-layout.md#configuration-assembly).

## Startup flow

```mermaid
sequenceDiagram
    participant Main as Process composition
    participant Config as Configuration factory
    participant Updater as Zone updater
    participant Zone as Active zone
    participant UDP as UDP server

    Main->>Config: validate startup arguments
    Config-->>Main: immutable DNS configuration
    Main->>Updater: construct with timing inputs
    Main->>Updater: start
    Updater->>Zone: synchronously commit initial zone
    Updater-->>Updater: start background refresh thread
    Main->>UDP: bind listener and serve
```

Material startup properties:

- Invalid DNS configuration prevents updater and server creation.
- Invalid updater timing prevents the updater from starting.
- The initial zone commit occurs before the UDP listener begins serving.
- Configured A-address state starts unpublished. The background loop immediately performs the first refresh, making static entries publishable and assigning initial health results to checked entries.
- A socket-bind or later serving failure still enters updater cleanup.

## Query flow

The UDP serving loop handles requests on the serving thread; the background updater is the concurrent writer. For each datagram, the query path:

1. rejects inbound response packets and handles malformed wire input according to the protocol contract;
2. preserves plain DNS framing or constructs a fixed-512-byte EDNS(0) response envelope, and rejects unsupported EDNS versions before ordinary question validation;
3. validates opcode, question count, and class;
4. finds the most-specific matching primary or alias origin;
5. opens a read transaction on the active zone;
6. looks up the relative owner and requested type, including empty-non-terminal and RFC 8482 handling;
7. constructs an authoritative or rejected response; and
8. serializes it within 512 bytes and sends it to the request source.

No health probe or zone write is reachable from this path. The [RFC conformance contract](RFC-conformance.md) is authoritative for response codes, flags, sections, truncation, and unsupported behaviour. [Zone update and query processing](implementation/zone-update-and-query-processing.md#query-processing) owns the current source-level algorithm.

## Updater and publication flow

The background loop begins a cycle immediately and then waits only for the remainder of the configured minimum interval. A cycle processes every configured owner:

- static addresses become publishable without I/O;
- health-checked addresses receive the result of a bounded TCP connection attempt;
- immutable prior and candidate snapshots are compared; and
- an abort observed before a remaining address leaves the previously committed publication snapshot and zone unchanged. Once the final address check completes, the complete candidate may be published even if a stop arrived during that check.

When publication changes, or when an enabled signature reaches its resign threshold, the updater reconstructs the entire zone. An unchanged unsigned snapshot remains on the current version.

### Health-state transition

```mermaid
flowchart LR
    A[Previous publication snapshot] --> B[Refresh every configured owner]
    B --> C{Static or checked?}
    C -->|Static| D[Mark publishable]
    C -->|Checked| E[TCP connection result]
    D --> F[Candidate immutable snapshot]
    E --> F
    F --> G{Snapshot changed<br/>or signing due?}
    G -->|No| H[Keep current zone version]
    G -->|Yes| I[Build complete replacement]
    I --> J[Atomic commit]
```

If at least one address remains publishable, the new `A` RRset contains that set. If none remains, the owner receives no `A` node from publication; name-existence semantics are evaluated later by the query path.

## Concurrency and active-zone ownership

The runtime has one write owner and one read-only serving path:

- `DnsServerZoneUpdater` is the only component allowed to modify zone state.
- `DnsServerZoneUpdaterThreaded` invokes it from one daemon thread.
- `socketserver.UDPServer` and its handler read committed state on the serving thread.
- `dns.versioned.Zone` provides reader and writer transactions across those paths.

Every rebuild clears and reconstructs records inside one writer transaction. Commit publishes the complete version; an exception rolls the transaction back. Readers therefore observe either the previous version or the full new version, satisfying [R19](requirements.md#concurrency-atomicity-and-reliability).

Health snapshots are immutable values owned by the updater. Candidate values replace prior values, so equality comparison identifies a publication change without in-place mutation visible across cycles. The query service never receives those objects; the committed zone is the only runtime state it shares with the updater.

The exact transaction, abort, refresh, and loop mechanics are in [zone update and query processing](implementation/zone-update-and-query-processing.md).

## Static and health-checked state

Static and health-checked entries are distinct public modes but converge at the publication boundary:

| Stage | Static entry | Health-checked entry |
|---|---|---|
| Configuration | IP list with no health port | IP list plus one health port |
| Initial internal state | Unpublished | Unpublished |
| Refresh input | No network operation | TCP connection attempt per IP |
| Candidate publication state | Publishable | Result of the TCP attempt |
| Zone output | Included while configured | Included only while healthy |

Keeping the decision in one updater avoids competing publication rules in parsing, value objects, and zone construction. The rationale is recorded in [D009](decisions.md#d009---keep-a-record-publication-decisions-in-the-zone-updater).

## Primary and alias zones

The active `dns.versioned.Zone` is rooted at the primary origin. Alias zones do not create additional zones, updater state, or health work.

At query time, the origin matcher checks configured origins from most-specific to least-specific, relativizes the query name against the match, and reads the corresponding relative node from primary-zone state. Response owner names and negative SOA authority use the matched origin, so an alias answer is authoritative for the alias name while carrying the same underlying data.

This sharing is a durable invariant and the rationale is recorded in [D003](decisions.md#d003---represent-alias-zones-as-lookup-aliases-not-separate-zone-state).

## DNSSEC integration boundary

Signing is an optional updater concern:

- without configured key material, a rebuild contains base NS, SOA, and publishable A data;
- with key material, signing runs inside the same writer transaction after base records are added;
- the signer may add DNSKEY, NSEC, and RRSIG datasets;
- the updater tracks a resign threshold and can rebuild even when health state is unchanged.

The query handler has no DNSSEC-specific branch. Generated artifacts can be returned only through the ordinary exact-type lookup path when present. The minimal EDNS(0) response envelope is transport framing only: DO-bit interpretation, automatic RRSIG attachment, authenticated denial, and other DNSSEC-aware query handling remain outside the boundary.

Exact timing and signing mechanics are in [timing and DNSSEC](implementation/timing-and-dnssec.md); wire limitations are normative in [RFC conformance](RFC-conformance.md#what-level-1-does-not-cover).

## Shutdown lifecycle

The serving loop must not call its own blocking shutdown method from the same thread. Signal handling therefore initiates server shutdown outside that loop. Once serving returns, process cleanup signals the updater's stop event and waits for its bounded join.

The updater checks the stop signal before each address. It cannot interrupt a TCP connection already blocked in the operating system, so the connection timeout bounds that part of shutdown. When that connection is the final address check, its completed candidate may be published before the updater terminates. If the updater does not terminate within the join window, the process logs a warning; the updater thread is daemonized.

Container runtimes use the same lifecycle because the CLI process runs directly as PID 1 and handles `SIGTERM`.

## Package dependency direction

Dependencies flow downward from process composition toward primitive tools:

```text
entry point
    -> server orchestration
        -> configuration and publication domain logic
            -> record/value/timing modules
                -> primitive tools
```

Lower layers must not import higher layers. DNS message handling stays outside `tools/`; network I/O, threading, and configuration parsing stay outside `records/`. Exact module placement and extension rules are owned by [package and module layout](implementation/package-and-module-layout.md).

## Durable architectural invariants

1. One updater component owns all publication decisions and zone writes.
2. Each zone replacement is one atomic transaction.
3. Query handling is read-only and independent of health-check latency.
4. Health-state values are immutable snapshots.
5. Alias zones share primary-zone publication state.
6. Configuration is validated once at startup and is not reloaded live.
7. Timing derives from refresh inputs through one implementation owner.
8. DNSSEC signing is optional, occurs within the rebuild transaction, and does not widen query semantics.
9. Dependency direction remains top-down; lower layers do not depend on orchestration.
10. Every background resource participates in the process shutdown sequence.
