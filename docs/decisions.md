# Decisions

Durable design decisions for **A Healthy DNS**.

This document is the canonical home for major decision rationale, alternatives, and consequences. It records why durable choices exist; current rules and detailed behavior remain with their topic owners. Current system structure lives in [`docs/architecture.md`](architecture.md); product scope lives in [`docs/project-brief.md`](project-brief.md); requirements live in [`docs/requirements.md`](requirements.md); workflow and release rules live in [`docs/workflow.md`](workflow.md) and [`docs/release.md`](release.md).

Only decisions supported by repository code, documentation, or commit history are recorded here. When earlier alternatives are not documented, this file says so instead of reconstructing intent.

## D001 - Serve An Authoritative UDP-Only DNS Scope

**Status:** accepted.

**Context:** The health-aware use case needs a bounded authoritative service, while recursive resolution, TCP query transport, transfers, replication, and broader record families would introduce separate protocol and operational responsibilities.

**Decision:** A Healthy DNS is an authoritative DNS server for one hosted zone plus optional alias zones, served over UDP. It does not implement recursive resolution, caching-resolver behavior, DNS-over-TCP query service, TCP retry service, zone transfers, replication, traffic-shaping policy, or IPv6 answers.

**Rationale:** The project brief defines operational simplicity as a goal and explicitly limits scope to a single-process authoritative server. The RFC conformance document owns the Level 1 authoritative UDP behavior target.

**Alternatives considered:** not documented.

**Consequences:**

- This keeps protocol conformance focused on the authoritative UDP subset.
- Expanding beyond this scope requires an explicit decision update before implementation.
- Product scope remains in [`docs/project-brief.md`](project-brief.md), while wire-level behavior remains in [`docs/RFC-conformance.md`](RFC-conformance.md).

## D002 - Treat Static And Health-Checked A Records As First-Class Modes

**Status:** accepted.

**Context:** A zone may need health-gated service names and ordinary addresses that must remain published without a network probe.

**Decision:** Each configured subdomain uses one of two A-record modes in the same hosted zone: standard static records or health-checked records. Standard static entries use a bare IP list. Health-checked entries use an object with `ips` and `health_port`.

**Rationale:** The current product documentation says the project exists to preserve standard authoritative DNS behavior where desired while adding health-aware answers where automatic failover is needed.

**Alternatives considered:** not documented.

**Consequences:**

- Product-facing documentation distinguishes the two modes even if internal implementation shares machinery.
- Configuration syntax for both JSON shapes remains owned by [`docs/configuration-reference.md`](configuration-reference.md).
- Behavioral requirements for both modes remain owned by [`docs/requirements.md`](requirements.md).

## D003 - Represent Alias Zones As Lookup Aliases, Not Separate Zone State

**Status:** accepted.

**Context:** Operators may need several served origins to expose equivalent relative records, but independent zone copies would duplicate health work and create opportunities for state divergence.

**Decision:** Alias zones reuse the primary zone's records through `records/zone_origins.ZoneOrigins` and query-name relativization. Alias zones must not be represented as separate `dns.versioned.Zone` instances.

**Rationale:** Current documentation states alias zones should share the same records without duplicated health-check or record state.

**Alternatives considered:** separate zone state per alias is implicitly rejected by the current architecture rule. Other alternatives are not documented.

**Consequences:**

- Alias behavior stays tied to the primary zone's state instead of duplicating zone state.
- Current implementation structure remains owned by [`docs/architecture.md`](architecture.md).
- Behavioral requirements remain owned by [`docs/requirements.md`](requirements.md).

## D004 - Use Atomic `dns.versioned.Zone` Transactions For Zone State

**Status:** accepted.

**Context:** The background updater can rebuild DNS data while the UDP serving path is reading it, so publication must prevent readers from observing a partially cleared or partially populated zone.

**Decision:** Runtime DNS state is held in a shared `dns.versioned.Zone`. The zone updater owns writes through a single writer transaction, while UDP query handling remains read-only through zone readers.

**Rationale:** Current architecture documents synchronous initial zone creation followed by a background refresh loop, with all writes owned by the zone updater component. Concurrency safety is delegated to `dns.versioned.Zone` reader/writer semantics.

**Alternatives considered:** not documented.

**Consequences:**

- The implementation must preserve a single write path and read-only query handling.
- Current concurrency structure remains owned by [`docs/architecture.md`](architecture.md).
- Exact transaction mechanics remain owned by [`docs/implementation/zone-update-and-query-processing.md`](implementation/zone-update-and-query-processing.md#zone-rebuild-transaction).

## D005 - Keep DNSSEC Artifact Publication Optional And Isolated

**Status:** accepted.

**Context:** Operators may provide a signing key and publish generated artifacts, while the supported query path's minimal EDNS(0) framing intentionally omits DO-bit interpretation, augmentation, and denial behavior needed for a full DNSSEC authoritative service.

**Decision:** DNSSEC artifact publication is opt-in and treated as an isolated concern rather than a cross-cutting requirement for ordinary authoritative answers.

**Rationale:** Current architecture treats DNSSEC artifact generation as additive behavior on top of base A, NS, and SOA records, avoiding DNSSEC awareness across unrelated layers. Full DNSSEC authoritative-server protocol behavior remains outside the current product scope and is bounded by [`docs/RFC-conformance.md`](RFC-conformance.md).

**Alternatives considered:** not documented.

**Consequences:**

- Unsigned operation remains the default product posture.
- DNSSEC configuration details remain owned by [`docs/configuration-reference.md`](configuration-reference.md).
- Docker key-mount guidance remains owned by [`docs/docker.md`](docker.md).
- Current signing and timing mechanics remain owned by [`docs/implementation/timing-and-dnssec.md`](implementation/timing-and-dnssec.md).
- Wire-level DNSSEC protocol scope remains owned by [`docs/RFC-conformance.md`](RFC-conformance.md).

## D006 - Use Docker As A First-Class Runtime Target

**Status:** accepted.

**Context:** The application must be usable as a direct Python process and as a distributable container while preserving a minimal, non-root runtime and one configuration surface.

**Decision:** The project supports both direct Python CLI execution and Docker container deployment, with Docker treated as a first-class runtime target. The repository Docker image uses hardened Chainguard Python images: `cgr.dev/chainguard/python:latest-dev` for the builder stage and `cgr.dev/chainguard/python:latest` for the distroless runtime stage.

**Rationale:** Current requirements, Dockerfile, and Docker documentation define Docker as a supported deployment mode and document the runtime security contract, including the Chainguard default non-root uid `65532`.

**Alternatives considered:** Past history includes an experiment with Docker Hardened Images, Docker's branded hardened image product. That path was rejected because it required registry login before use, which would have limited adoption and low-friction deployment of the DNS server, along with other compatibility concerns. That rejection applies to Docker Hardened Images specifically, not to hardened or minimal images generally; the current accepted hardened-image strategy is the Chainguard distroless Python runtime. Other alternatives are not documented.

**Consequences:**

- Docker remains a supported runtime rather than a convenience example only.
- Docker configuration uses the same CLI flags as direct process execution instead of a separate environment-variable mapping.
- The accepted hardened base-image strategy remains Chainguard unless a future decision explicitly changes it.
- Operator deployment guidance remains owned by [`docs/docker.md`](docker.md).
- Repository-side container invariants remain owned by [`docs/engineering-rules.md`](engineering-rules.md).

## D007 - Automate Versioned Release Publication

**Status:** accepted.

**Context:** Merges to `master` are validated, versioned, tagged, released, and published as multi-architecture container images through dependent GitHub Actions workflows.

**Decision:** Versioned release publication is automated through the repository CI chain rather than performed manually.

**Rationale:** Current workflow and release documentation define an automated release chain and avoid manual tagging or Docker Hub pushes.

**Alternatives considered:** manual tagging and manual Docker Hub pushes are explicitly rejected by current release documentation. Other alternatives are not documented.

**Consequences:**

- Release publication remains automation-owned rather than operator-owned.
- Versioning and publication rules remain owned by [`docs/release.md`](release.md).
- CI validation behavior remains owned by [`docs/workflow.md`](workflow.md).

## D008 - Use Network-Namespace Sysctl As The Canonical Privileged-Port Binding Strategy

**Status:** accepted.

**Context:** Standard DNS uses UDP port `53`, but the accepted container runtime is non-root and minimal. Host-port publication can avoid a privileged process bind; platforms that require a process-level bind need an explicit namespace or capability strategy.

**Decision:** The image must not gain privileged-port binding mechanics: no `setcap`, no `libcap`, no additional build stage, and no root runtime user. Standard DNS exposure should avoid process-level privileged binding when runtime port publishing can map host port `53` to a non-privileged listener port. When the DNS process itself must bind port `53`, `net.ipv4.ip_unprivileged_port_start=53` (or `=0`) set in the network namespace where the process binds is the canonical strategy. `NET_BIND_SERVICE` remains a runtime-specific fallback only when the runtime grants it effectively to the non-root process. Exact Docker, Compose, Kubernetes, and ECS deployment procedures live in [`docs/docker.md`](docker.md).

**Rationale:**

- When bridge-mode port publishing can map host port `53` to container port `53053`, the process never performs a privileged bind and no privileged-port mechanism is needed inside the container.
- When the process itself must bind port `53`, `net.ipv4.ip_unprivileged_port_start` is a network-namespace sysctl. Applying it to the namespace where the process binds requires no image modification, is fully compatible with `no-new-privileges: true`, is the standard mechanism in Kubernetes for non-hostNetwork pods (`securityContext.sysctls`), and eliminates the need for any Linux capability inside the container when the sysctl can be set.
- The capability path is more fragile: Linux checks the effective capability set, and a non-root exec path does not automatically make `NET_BIND_SERVICE` effective merely because a container manifest names it. Some runtimes can deliver an effective capability to a non-root process; others may leave it only in bounding/permitted state, especially across older Docker or Kubernetes combinations.
- Baked-in file capabilities (`setcap cap_net_bind_service=+ep`) would make capability promotion explicit but require an extra build stage and a non-distroless base layer, complicating the build and supply-chain properties of the image.

**Alternatives considered:**

- `setcap cap_net_bind_service=+ep` on the binary (file capability): rejected because it requires an extra Alpine or similar build stage and changes the image, breaking the clean two-stage Chainguard build.
- `NET_BIND_SERVICE` at runtime only: accepted only as a runtime-specific fallback for shared or restricted environments where the sysctl cannot be set and the runtime is known to grant `CAP_NET_BIND_SERVICE` effectively to the non-root process.

**Consequences:**

- The Dockerfile is not modified for privileged-port binding.
- `no-new-privileges: true` remains a baseline hardening requirement in all deployment examples.
- Repository Docker and Compose examples prefer publishing host port `53` to a non-privileged container listener when the process does not need to bind container port `53`.
- `net.ipv4.ip_unprivileged_port_start=53` becomes the documented primary prerequisite for port-53 binding without capabilities in the network namespace where the process binds.
- `NET_BIND_SERVICE` is documented only as a runtime-specific fallback when the sysctl cannot be set and the runtime makes the capability effective for the non-root process.
- Operators who use the capability fallback must verify the running process has `CAP_NET_BIND_SERVICE` in its effective capability set; this image does not include a file capability on the Python interpreter or console-script entry point.
- Operator deployment guidance and updated examples live in [`docs/docker.md`](docker.md).
- The security requirement is owned by [`docs/requirements.md`](requirements.md) (R24); repository-side container rules are owned by [`docs/engineering-rules.md`](engineering-rules.md).

## D009 - Keep A-Record Publication Decisions In The Zone Updater

**Status:** accepted.

**Context:** Configuration creates static and checked addresses in the same unpublished initial state, but their first refresh requires different interpretation before they converge into one publishable A-record set.

**Decision:** Configuration parsing constructs every configured A-record IP with an initial unhealthy state, including standard static IPs with no health-check port. The zone updater is the single owner of publication decisions: during refresh, it probes IPs that have a `health_port`, treats IPs without a health port as publishable standard static entries, and rebuilds the zone from the resulting publishable set.

**Rationale:** This keeps all zone-update and publication logic in one component instead of splitting publication decisions between configuration parsing, value-object construction, and refresh behavior. It also keeps `AHealthyIp` passive: it validates and stores state but does not infer health or publication semantics from `health_port`.

**Alternatives considered:**

- Initialize standard static IPs as healthy during configuration parsing: rejected because it would make the config factory decide publication state for one record mode while the updater decides it for the other.
- Make `AHealthyIp` infer `is_healthy` from `health_port is None`: rejected because it would move publication semantics into a value object that should remain passive.

**Consequences:**

- The absence of a health-check port does not make a standard static entry publishable during initial zone creation; standard static entries become publishable on the first updater refresh.
- Health-checked and standard static records share one internal health-state model even though product-facing documentation presents them as two first-class modes.
- Current component lifecycle remains owned by [`docs/architecture.md`](architecture.md); exact refresh mechanics remain owned by [`docs/implementation/zone-update-and-query-processing.md`](implementation/zone-update-and-query-processing.md); public behavior remains owned by [`docs/requirements.md`](requirements.md) and [`docs/configuration-reference.md`](configuration-reference.md).

## D010 - Represent Health State As Immutable Snapshots

**Status:** accepted.

**Context:** The updater must compare one complete health/publication observation with the previous observation while keeping candidate work isolated until a refresh completes. Query handling shares only committed zone state, not mutable health objects.

**Decision:** `AHealthyIp` and `AHealthyRecord` remain immutable runtime values. A status or address-set change produces a replacement value; unchanged updates may reuse the existing value.

**Rationale:** Replacement values keep previous and candidate snapshots distinct, allow equality-based change detection, and prevent a partial or aborted refresh from mutating the updater's committed publication snapshot in place.

**Alternatives considered:** No separate alternative analysis is recorded. The pre-existing architecture explicitly rejected in-place mutation by requiring updated copies.

**Consequences:**

- Value equality and hashing must include every field that defines address health state; record identity remains its owner name.
- The updater replaces its record collection only after a complete refresh.
- New domain-state update methods must return an equal existing value or a replacement value rather than mutate fields.
- The stable concurrency boundary remains owned by [`docs/architecture.md`](architecture.md); exact object and refresh mechanics remain in [`docs/implementation/zone-update-and-query-processing.md`](implementation/zone-update-and-query-processing.md).

## D011 - Support EDNS Framing Without Increasing The UDP Limit

**Status:** accepted.

**Context:** Modern DNS clients commonly include an OPT record. The response builder previously mirrored that request implicitly and advertised dnspython's larger default payload even though every response was serialized with a 512-byte limit, leaving the advertised envelope inconsistent with actual transport behavior.

**Decision:** Plain requests continue to receive plain DNS responses. A valid EDNS(0) request receives one EDNS(0) response OPT advertising 512 bytes, without EDNS flags, options, or automatic padding; the response remains subject to the same 512-byte serialization and truncation limit. Request advertisements below 512 are treated as 512, larger payloads are declined, and versions above zero receive `BADVERS` with the supported version-zero envelope before ordinary query or zone processing.

**Rationale:** This makes the wire envelope truthful and supplies the minimum RFC 6891 interoperability needed by OPT-bearing clients without adding fragmentation exposure, TCP fallback, option processing, or DNSSEC-aware query behavior.

**Alternatives considered:**

- Omit EDNS responses entirely: rejected because a valid request OPT requires a response OPT and because it would leave OPT-bearing client interoperability undefined.
- Negotiate payloads larger than 512 bytes: rejected because the server intentionally retains one fixed UDP bound and has no TCP fallback service.
- Implement recognized EDNS options and DO-driven DNSSEC responses: rejected as separate protocol behavior outside the current Level 1 target.

**Consequences:**

- The existing 512-byte constant governs both the advertised EDNS payload and actual UDP serialization.
- Malformed, duplicate, or misplaced OPT records remain parser errors and receive the existing `FORMERR` handling.
- Exact fixed-size EDNS behavior remains owned by [`docs/RFC-conformance.md`](RFC-conformance.md); source sequencing remains in [`docs/implementation/zone-update-and-query-processing.md`](implementation/zone-update-and-query-processing.md#query-processing).
- Any future larger-payload negotiation, EDNS option semantics, or DNSSEC-aware query behavior requires a separate scope decision.
