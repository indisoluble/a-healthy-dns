# Requirements

This document is the canonical owner of externally observable behaviour and durable constraints for **A Healthy DNS**. Requirement identifiers are stable references.

The [project brief](project-brief.md) owns purpose and non-goals; [architecture](architecture.md) owns component and concurrency design; [RFC conformance](RFC-conformance.md) owns exhaustive wire semantics; and the [configuration reference](configuration-reference.md) owns accepted CLI forms and defaults.

## Platform and runtime scope

| Constraint | Required scope |
|---|---|
| Python runtime | Python 3.11 or newer |
| DNS role | Authoritative server for one primary hosted zone and optional alias zones |
| Query transport and class | UDP and Internet class (`IN`) only |
| Configurable address data | IPv4 `A` records only |
| Base generated data | Apex `SOA` and `NS` records plus publishable `A` records |
| Health mechanism | TCP connection attempts for health-checked entries |
| Configuration lifetime | Startup-only; no live reload |
| Deployment forms | Direct CLI process, Docker container, and AWS ECS Anywhere task on an external VM |

Protocol details within and beyond these boundaries are normative in the [Level 1 protocol target](RFC-conformance.md#3-level-1-protocol-target).

## Static and health-checked publication

- **R1** Each configured relative owner name must select one publication mode and contain a non-empty set of valid IPv4 addresses: a static IP-list mode or a health-checked mode with an IP list and one valid TCP port shared by that owner.
- **R2** On every refresh, the updater must treat static addresses as publishable without opening a network connection and must test each health-checked address with a TCP connection attempt bounded by the configured timeout.
- **R3** The active in-memory zone must be rebuilt when a publication snapshot changes and when enabled DNSSEC signatures require refresh. An unchanged unsigned snapshot must not require a zone rebuild.
- **R4** A published `A` RRset must contain exactly all configured addresses for a static owner, or exactly the currently healthy configured addresses for a health-checked owner, and no other addresses.
- **R5** When no `A` RRset is publishable for an owner, authoritative name existence must follow [RFC conformance](RFC-conformance.md): return NXDOMAIN only if the queried name and its subtree are absent, and return NODATA for an existing owner or empty non-terminal whose requested type is absent.
- **R6** Alias zones must expose the primary zone's current records and publication transitions without duplicate health checks or independent zone state.
- **R7** DNS TTLs, SOA timing, and signature timing must derive from the refresh workload and configured timing inputs so cache and signature lifetimes remain related to publication cadence. Exact derivation is owned by the [timing and DNSSEC implementation reference](implementation/timing-and-dnssec.md).
- **R8** When valid DNSSEC signing material is configured, each rebuilt zone must publish the generated DNSKEY, NSEC, and RRSIG artifacts produced by the supported signing path alongside base data. This must not imply behaviour outside the [documented DNSSEC protocol boundary](RFC-conformance.md#what-level-1-does-not-cover).

## Configuration and startup

- **R9** The application must accept startup configuration through CLI arguments. Container execution must use the same CLI surface as direct execution.
- **R10** Required DNS configuration, record shapes, DNS names, IPv4 addresses, health ports, nameservers, timing values, and optional signing material must be validated before traffic is served. Invalid startup input must prevent service startup and produce a non-zero result or process failure.
- **R11** Operators must be able to select one of the documented log levels, and runtime logs must expose startup, updater, query classification, signing, and shutdown evidence at the appropriate verbosity.
- **R12** The service must build and serve its active zone without an external database, coordinator, or control-plane service.
- **R13** `SIGINT` and `SIGTERM` must stop the UDP serving loop and request termination of the background updater. Cleanup must run when UDP server setup or serving exits after the updater has started.

The exact flags, defaults, accepted JSON shapes, and startup-only interactions are normative in the [configuration reference](configuration-reference.md).

## Authoritative query behaviour

- **R14** The server must implement the authoritative UDP response contract declared in [RFC conformance](RFC-conformance.md), including fixed-512-byte EDNS(0) interoperability, the 512-byte UDP response limit, and the truncation policy.
- **R15** Supported in-zone responses must set the authoritative-answer (`AA`) flag; requests rejected before an authoritative zone outcome and out-of-zone responses must not set it.
- **R16** Queries outside every configured zone and queries using a class other than `IN` must return `REFUSED`.
- **R17** A malformed packet with a recoverable 12-byte DNS header must receive `FORMERR`; a shorter packet must be dropped without a response; an inbound packet marked as a DNS response must also be dropped.
- **R18** `QTYPE=ANY` at an existing in-zone owner or empty non-terminal must receive the RFC 8482 synthesized HINFO response. `ANY` at an absent in-zone name must retain normal NXDOMAIN behaviour.

NXDOMAIN versus NODATA, negative SOA authority, opcode and question-count handling, flags, case matching, unknown types, and conformance evidence are specified only in [RFC conformance](RFC-conformance.md).

## Concurrency, atomicity, and reliability

- **R19** A zone rebuild must be atomic: concurrent readers may observe the previous committed version or the complete new version, never a partially cleared or partially populated zone.
- **R20** Query processing must be read-only with respect to active-zone and health-publication state. Health checks and publication writes must remain outside the query path.
- **R21** Behaviour changes must have automated evidence at the appropriate unit, component, RFC-conformance, or Docker end-to-end level described in [testing](testing.md).
- **R22** Unit tests must isolate real time and network dependencies. Real UDP sockets are allowed in component conformance tests; real TCP health transitions and packaged-container behaviour belong to Docker end-to-end validation.

The selected versioned-zone mechanism, one-writer model, thread lifecycle, and dependency boundaries are architectural or implementation concerns rather than additional product requirements.

## Docker, ECS Anywhere, and security

- **R23** DNSSEC private keys must be optional, loaded only when explicitly configured, and never required for unsigned operation.
- **R24** The production container must run the application as the Chainguard non-root uid `65532`. Standard host-port-53 exposure must be possible while the DNS process listens on a non-privileged container port. If the process itself must bind port `53`, deployment must use the accepted network-namespace sysctl strategy or a verified runtime-specific capability fallback; the image must not be changed to run as root or gain baked-in file capabilities. The rationale is recorded in [D008](decisions.md#d008---use-network-namespace-sysctl-as-the-canonical-privileged-port-binding-strategy), and exact procedures belong to [Docker deployment](docker.md).
- **R25** `/app/keys` must remain the container mount point for DNSSEC private keys. Operator examples must keep key mounts read-only and ensure the non-root process can read the mounted key.
- **R26** The production container must support AWS ECS Anywhere (`EXTERNAL`) deployment on external VMs while preserving the direct Docker runtime contract for CLI configuration, non-root identity, DNSSEC key mounts, UDP exposure, and privileged-port handling. Exact bridge and host-network procedures belong to [Docker deployment](docker.md#9-aws-ecs-anywhere-on-external-vms).

Container base-image and build invariants are repository engineering rules; deployment prerequisites, consequences, verification, and recovery steps are owned by [Docker deployment](docker.md).
