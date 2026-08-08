# Configuration Reference

Full parameter reference for **A Healthy DNS**, covering the `a-healthy-dns` CLI and Docker command arguments.

This document is the canonical home for CLI flags, accepted formats, defaults, validation constraints, startup-only interactions, and configuration examples. It does not own deployment procedures, architecture, implementation algorithms, or troubleshooting runbooks. Those topics live in [`docs/docker.md`](docker.md), [`docs/architecture.md`](architecture.md), the focused [implementation references](table-of-contents.md#implementation-references), and [`docs/troubleshooting.md`](troubleshooting.md).

> **Quick-start:** see [`README.md`](../README.md).
>
> **Timing and signing mechanics:** see [`docs/implementation/timing-and-dnssec.md`](implementation/timing-and-dnssec.md).

---

## Configuration surface

Use CLI flags for both direct execution and Docker execution:

```bash
a-healthy-dns --flag value ...
docker run indisoluble/a-healthy-dns --flag value ...
```

The Docker image entrypoint is `a-healthy-dns`, so arguments after the image name become normal CLI flags.

---

## DNS name input rules

Domain-name inputs include `--hosted-zone`, `--alias-zones`, `--ns`, and `--zone-resolutions` object keys. They must use non-empty dot-separated labels containing only ASCII letters, digits, or hyphens. Unicode and emoji domain input is not supported.

Each label must be 63 characters or fewer, the input name must be 253 characters or fewer, and a relative subdomain combined with the hosted zone must still fit DNS wire-format name limits.

Each label must start and end with an ASCII letter or digit.

Do not include a trailing root dot in configuration input. The server normalizes accepted zone and nameserver values to absolute DNS names internally.

---

## Required parameters

These three must always be provided. The server will not start and exits with a non-zero status without them.

### Hosted zone

| Flag |
|---|
| `--hosted-zone` |

The domain name for which this server is authoritative.

```
--hosted-zone sub.domain.com
```

### Zone resolutions

| Flag |
|---|
| `--zone-resolutions` |

Non-empty JSON object mapping each relative owner name to one of the two supported record modes: health-checked or standard static.

There are two first-class record modes for each subdomain entry:

**Health-checked mode** — provide a dict with both `ips` and `health_port`:
```json
{
  "<subdomain>": {
    "ips": ["<ip1>", "<ip2>"],
    "health_port": 8080
  }
}
```

**Standard static mode** — provide a bare list of IPs; no TCP probe is performed and the IPs are made publishable by updater refreshes without a health gate:
```json
{
  "<subdomain>": ["<ip1>", "<ip2>"]
}
```

Both modes can be mixed in the same configuration.

**Example:**
```json
{
  "www": {
    "ips": ["192.168.1.100", "192.168.1.101"],
    "health_port": 8080
  },
  "api": {
    "ips": ["192.168.1.102"],
    "health_port": 8000
  },
  "static": ["192.168.1.200"]
}
```

- Each `<subdomain>` is relative to the hosted zone (e.g. `www` → `www.sub.domain.com`). Nested names such as `api.v1` are allowed when the resulting absolute DNS name remains valid.
- Subdomain keys must identify distinct DNS owners under case-insensitive DNS matching. For example, `www` and `WWW`, or `Api.V1` and `api.v1`, cannot appear together.
- Empty subdomain keys are invalid. The hosted-zone apex is reserved for generated `SOA` and `NS` records plus optional DNSSEC artifacts; apex `A` records are not configurable through `--zone-resolutions`.
- `ips` must be a non-empty list of valid IPv4 address strings (IPv6/AAAA is not supported). Each octet must contain ASCII decimal digits and have a value from `0` through `255`; non-ASCII digit characters are invalid. Leading zeros are accepted and removed before the address is stored.
- `health_port` is the TCP port used for health checks. It is required when using the dict format and must be an integer from `1` through `65535`; JSON booleans are not accepted as integers for this field.
- All IPs for a subdomain share the same health port.
- Standard static entries are not TCP health-checked. They are marked publishable by the updater refresh lifecycle rather than by initial configuration parsing.
- Use the bare-list format for standard static entries; a dict with `health_port: null` is invalid.

### Name servers

| Flag |
|---|
| `--ns` |

Non-empty JSON array of fully-qualified name server hostnames for the zone's apex `NS` record. Every entry must be a string. Single-label hostnames such as `ns1` are rejected. Provide names without a trailing root dot; the server normalizes them to absolute DNS names internally.

```json
["ns1.dns.example.net", "ns2.dns.example.net"]
```

This parameter publishes only two pieces of data inside the configured hosted zone:

- the zone apex `NS` RRset,
- and the SOA primary nameserver value, using the first hostname in the JSON array.

It does not create `A` records for the nameserver hostnames.

#### Recommended nameserver naming

For delegated subzones, prefer nameserver hostnames outside the delegated child zone. The nameserver hostname usually lives in the parent zone or in another DNS zone you operate.

Example:

| Role | Example |
|---|---|
| Parent / operator zone | `example.test` |
| Delegated hosted zone served by this project | `app.example.test` |
| Recommended nameserver hostname | `ns-192-0-2-53.example.test` |
| Less convenient in-zone nameserver hostname | `ns-192-0-2-53.app.example.test` |

With the recommended out-of-zone pattern:

- the `app.example.test` zone publishes `NS ns-192-0-2-53.example.test.`,
- the `A` record for `ns-192-0-2-53.example.test` is served by the authoritative DNS for `example.test`,
- and this `app.example.test` server does not need to serve an address record for its own nameserver hostname.

If you query this server directly for `ns-192-0-2-53.example.test A`, the name is outside its hosted zone. A `REFUSED` response is expected and matches this project's authoritative-only behavior.

#### In-zone nameserver names

An in-zone nameserver name such as `ns-192-0-2-53.app.example.test` is DNS-valid, but it is more operationally demanding:

- the parent delegation needs glue for that hostname,
- the child zone should also serve authoritative address data for that same hostname,
- and this project does not currently provide a separate static address-record surface for nameserver glue.

`zone-resolutions` is the surface for `A` records. Dict entries with a `health_port` use health-checked mode; bare-list entries use standard static mode. Do not add a nameserver hostname to `zone-resolutions` only to satisfy glue or delegation metadata.

Use an in-zone nameserver hostname only when that owner name is also a real service record (health-checked or standard static). Otherwise, use an out-of-zone nameserver hostname.

---

## Optional parameters

### Port

| Flag | Default |
|---|---|
| `--port` | `53053` |

UDP port the DNS server listens on.

The CLI parser accepts an integer. Listener-port bind validity and availability are enforced by `socketserver.UDPServer`; bind failures stop startup before the DNS server listens.

> **Note:** `--port` controls the UDP listener inside the process. Docker host-port publishing, privileged bind handling, and hardening are deployment concerns owned by [`docs/docker.md`](docker.md).

### Log level

| Flag | Default |
|---|---|
| `--log-level` | `info` |

Log verbosity. Accepted values are lowercase: `debug`, `info`, `warning`, `error`, `critical`.

### Minimum update interval

| Flag | Default |
|---|---|
| `--test-min-interval` | `30` |

Minimum seconds between consecutive zone update cycles. Entries with `health_port` are TCP health-checked during these cycles; standard static entries are marked publishable without a TCP probe.

Must be a positive integer. Invalid values fail during updater initialization, before the DNS server starts listening.

The updater derives TTL and signature timing from this value plus a conservative bound for configured health-check work and per-owner overhead. Generated TTL values are capped at RFC 8767's recommended seven days; that cap does not change the configured background-loop target or directly cap the distinct SOA maintenance and RRSIG validity intervals. The background loop still targets this minimum interval and subtracts elapsed refresh time. See [timing and DNSSEC](implementation/timing-and-dnssec.md#workload-bound) for the exact formulas and distinctions.

### Health-check timeout

| Flag | Default |
|---|---|
| `--test-timeout` | `2` |

Maximum seconds to wait for a TCP connection during a health check. If the connection does not succeed within this time the IP is considered unhealthy.

Must be a positive integer. Invalid values fail during updater initialization, before the DNS server starts listening.

### Alias zones

| Flag | Default |
|---|---|
| `--alias-zones` | `[]` |

JSON array of additional domain names that resolve to the same records as the hosted zone. Health checks are shared; no duplication occurs.

```json
["sub.domain.net", "sub.domain.org"]
```

See [primary and alias zones](architecture.md#primary-and-alias-zones) for the architecture and [origin and owner classification](implementation/zone-update-and-query-processing.md#origin-and-owner-classification) for the current lookup mechanism.

---

## DNSSEC parameters (optional)

Both parameters are optional. If `--priv-key-path` is omitted, DNSSEC signing is disabled entirely and no DNSSEC-generated records (`DNSKEY`, `NSEC`, `RRSIG`) are produced.

### Private key path

| Flag | Default |
|---|---|
| `--priv-key-path` | _(none)_ |

Path to a PEM-encoded DNSSEC private key file.

For Docker key mounts, `/app/keys` ownership, and read-only mount examples, see [`docs/docker.md § 4`](docker.md#4-dnssec-deployment). Once the key is mounted, point this flag to the mounted file path:

```bash
--priv-key-path /app/keys/private.pem
```

### Private key algorithm

| Flag | Default |
|---|---|
| `--priv-key-alg` | `RSASHA256` |

Algorithm used to sign the zone.

Parser acceptance is restricted to the DNSSEC algorithm names exposed by the installed `dnspython` version for algorithm enum values lower than `INDIRECT`; run `a-healthy-dns --help` to see the exact list for the current environment. Common practical values include `RSASHA256`, `RSASHA512`, `ECDSAP256SHA256`, `ECDSAP384SHA384`, `ED25519`, and `ED448`.

Passing parser validation does not guarantee the key can be used. Startup still fails if the private key file cannot be read, the selected algorithm has no usable loader/signing support in the installed dependencies, or the PEM key type does not match `--priv-key-alg`.

---

## Parameter summary table

| Parameter | CLI flag | Required | Default |
|---|---|---|---|
| Hosted zone | `--hosted-zone` | **yes** | — |
| Zone resolutions | `--zone-resolutions` | **yes** | — |
| Name servers | `--ns` | **yes** | — |
| Port | `--port` | no | `53053` |
| Log level | `--log-level` | no | `info` |
| Min update interval | `--test-min-interval` | no | `30` s |
| Check timeout | `--test-timeout` | no | `2` s |
| Alias zones | `--alias-zones` | no | `[]` |
| DNSSEC key path | `--priv-key-path` | no | _(DNSSEC disabled)_ |
| DNSSEC algorithm | `--priv-key-alg` | no | `RSASHA256` |

---

## Full examples

### CLI — mixed static and health-checked

```bash
a-healthy-dns \
  --hosted-zone sub.domain.com \
  --zone-resolutions '{"www":{"ips":["192.168.1.100"],"health_port":8080},"static":["192.168.1.200"]}' \
  --ns '["ns1.dns.example.net"]'
```

### Docker

For Docker run, Compose, DNSSEC key mount, port publishing, and hardening examples, use [`docs/docker.md`](docker.md). Docker containers use the same CLI flags documented here as command arguments after the image name.
