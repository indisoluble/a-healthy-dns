# Troubleshooting Guide

This is the symptom-led runtime diagnosis owner for **A Healthy DNS**. Each path identifies the likely boundary, evidence, interpretation, and next action.

Deployment setup belongs in [Docker deployment](docker.md), flag definitions in [configuration](configuration-reference.md), system flow in [architecture](architecture.md), and exhaustive response semantics in [RFC conformance](RFC-conformance.md).

## Fast evidence collection

Substitute the deployed container name, port, zone, and owner names.

```bash
docker ps -a --filter name=a-healthy-dns
docker inspect -f '{{.State.Status}} {{.State.ExitCode}} {{.State.Error}}' a-healthy-dns
docker port a-healthy-dns
docker logs --tail 100 a-healthy-dns

dig @127.0.0.1 -p 53053 example.local SOA
dig @127.0.0.1 -p 53053 www.example.local A
dig @127.0.0.1 -p 53053 www.example.local AAAA
```

For a direct process:

```bash
ps aux | grep '[a]-healthy-dns'
lsof -nP -iUDP:53053
```

`DNS server listening on port ...` proves that startup configuration, updater construction, initial zone creation, and UDP binding completed. It does not prove that a configured A name has completed its first publication refresh or that remote UDP traffic can reach the host.

## Interpret a DNS result first

| Observation | Meaning in this server | Continue with |
|---|---|---|
| `NOERROR` with answer data | The owner exists and currently has that type | Compare the A set with the configured addresses under that owner's selected mode |
| `NOERROR`, empty answer, SOA authority | NODATA: the name exists but the requested type is absent | [NXDOMAIN versus NODATA](#nxdomain-versus-nodata-is-unexpected) |
| `NXDOMAIN`, SOA authority | The owner and its subtree are absent from the active view | Static/health publication paths or spelling/configuration |
| `REFUSED` | The name is outside all served origins, or the class is not IN | [Query returns REFUSED](#query-returns-refused) |
| `FORMERR` | Malformed wire input or invalid question count | Client or packet generator |
| `NOTIMP` | Unsupported DNS opcode | Client or scanner |
| `BADVERS` | Unsupported EDNS version; the response advertises supported version 0 and a 512-byte payload | Client EDNS configuration |
| Timeout | No response reached the client | [Queries time out](#queries-time-out) |

The [Level 1 target](RFC-conformance.md#3-level-1-protocol-target) is authoritative for exact flags and sections.

## Process or container does not start

**Symptom:** the direct process exits non-zero, the container is `Exited`, or logs never reach the listener message.

**Likely boundary:** CLI parsing, DNS configuration assembly, updater timing construction, initial DNSSEC signing, or container command/mount setup.

**Evidence:**

```bash
docker inspect -f '{{.State.Status}} {{.State.ExitCode}} {{.State.Error}}' a-healthy-dns
docker logs --tail 200 a-healthy-dns
docker inspect -f '{{json .Config.Cmd}}' a-healthy-dns
```

Run the same image in the foreground when detached logs are unclear:

```bash
docker start -a a-healthy-dns
```

**Interpretation:**

- `argparse` usage output means a missing required flag, invalid choice, or non-integer argument.
- `Failed to parse ...` means malformed JSON.
- `Failed to create zone origins`, `Zone resolution subdomain ... is not valid`, `Name server ... is not a valid FQDN`, or `Invalid IP/port ...` means domain validation failed.
- `Minimum interval must be positive` or `Connection timeout must be positive` means component timing validation failed.
- `Failed to load DNSSEC private key` or `Failed to load private key` belongs to key path, permission, PEM, algorithm, or loader support.
- A bind error belongs to the separate [listener path](#listener-cannot-bind).

**Next action:** correct only the rejected input using the [configuration reference](configuration-reference.md). For mounted keys, continue with [DNSSEC signing failure](#dnssec-signing-fails-or-artifacts-are-missing).

## Listener cannot bind

**Symptom:** configuration is accepted, but startup raises an address/permission error and never logs the listener message.

**Likely boundary:** listener port range, an existing UDP listener, non-root privileged-port rules, or Docker network/sysctl configuration.

**Evidence:**

```bash
lsof -nP -iUDP:53
lsof -nP -iUDP:53053
docker ps --format '{{.Names}} {{.Ports}}'
docker logs --tail 100 a-healthy-dns
```

For a process that must bind port `53`, inspect the namespace or host policy with the tools available on that platform:

```bash
sysctl net.ipv4.ip_unprivileged_port_start
```

**Interpretation:**

- `Address already in use` identifies a conflicting listener or duplicate container mapping.
- `Permission denied` on process port `53` identifies the non-root bind boundary.
- A Docker container using `--port 53053` does not need `NET_BIND_SERVICE`; host `53:53053/udp` publication is separate from application binding.
- A container-creation sysctl error occurs before application startup.

**Next action:** free or change the conflicting port. For standard DNS exposure, use [host 53 to container 53053](docker.md#bridge-deployment-on-host-port-53); use [container port 53](docker.md#bridge-mode-with-container-port-53) only when required.

## Queries time out

**Symptom:** `dig` reaches its timeout and receives no DNS message.

**Likely boundary:** process liveness, selected host/container port, UDP publication, firewall/network policy, response routing, or an intentionally dropped unusable packet.

**Evidence:**

```bash
lsof -nP -iUDP:53053
docker ps --filter name=a-healthy-dns
docker port a-healthy-dns
sudo tcpdump -i any -n udp port 53053
```

For standard host DNS, capture port `53` instead. Query the exact published host port, not an unexposed container-only port.

**Interpretation:**

- No listener: return to startup or bind diagnosis.
- Query visible on the host but not the container path: Docker/firewall/network policy.
- Query reaches the listening socket and no reply leaves: inspect logs for malformed packets, inbound `QR=1`, or response-construction failure.
- Packets shorter than a 12-byte DNS header and inbound DNS response packets are dropped by design.
- Health-check latency does not run on the query path, though host resource exhaustion can affect both threads.

**Next action:** correct the first boundary where packets disappear. Use [Docker port 53](#docker-port-53-is-unreachable) for published standard DNS and [log interpretation](#log-interpretation) when the packet reaches the process.

## Query returns REFUSED

**Symptom:** a syntactically valid request receives `REFUSED` without an authoritative answer.

**Likely boundary:** served-origin matching or DNS class validation.

**Evidence:**

```bash
dig @127.0.0.1 -p 53053 www.example.local A
dig @127.0.0.1 -p 53053 www.example.local A +noall +comments
docker logs --tail 100 a-healthy-dns | grep 'Refused DNS query'
```

Compare the exact QNAME with `--hosted-zone` and `--alias-zones`. Ordinary `dig` uses class IN; custom clients may not.

**Interpretation:**

- `Refused DNS query outside hosted or alias zones` means no configured origin contains the QNAME.
- `Refused DNS query with unsupported class` means the request class is not IN.
- An out-of-zone nameserver hostname configured through `--ns` is expected to be refused when queried directly at this server; `--ns` publishes NS targets, not their address records.

**Next action:** query the intended served origin or correct startup zone/alias configuration. Use the [nameserver guidance](configuration-reference.md#name-servers) before changing NS address design.

## Expected A record is absent

**Symptom:** an intended A query returns NXDOMAIN or has no A answer.

**Likely boundary:** owner spelling, record mode, initial publication timing, static refresh, checked backend reachability, or querying a different instance/configuration.

**Evidence:**

```bash
dig @127.0.0.1 -p 53053 example.local SOA
dig @127.0.0.1 -p 53053 www.example.local A +noall +comments +answer +authority
docker logs --tail 300 a-healthy-dns | grep -E 'A records changed|Updating zone|has no health port|Checked IP|Added A record|skipped'
```

Per-address and per-record messages require `--log-level debug`; `A records changed` and `Updating zone...` are visible at info.

**Interpretation:**

- A failed SOA query is a service/origin problem, not an A-publication problem.
- An unconfigured or misspelled owner has no publication source.
- A static owner is absent until its first updater refresh completes.
- A checked owner is absent while every configured IP fails its TCP check.
- `A record <name> skipped` means the rebuilt zone had no publishable address for that owner.

**Next action:** continue with the mode-specific path below.

## Static entry has not yet appeared

**Symptom:** a bare-list entry such as `{"www":["192.0.2.10"]}` is absent immediately after startup or remains absent.

**Likely boundary:** first background refresh, wrong JSON shape/owner, query sent to a different instance, or an updater failure.

**Evidence:** enable debug and look for this sequence:

```text
IP ... has no health port; publishing as standard static entry
A records changed
Updating zone...
Added A record ... to zone
```

Then query the exact relative owner joined to the configured zone.

**Interpretation:** the synchronous initial zone intentionally starts with configured A states unpublished. The first background `update()` marks static addresses publishable without a TCP call and rebuilds the zone. This cycle begins immediately; it is not delayed for the full minimum interval.

**Next action:** retry briefly. If the sequence completes but the answer is still absent, compare the queried host/port, owner spelling, and running container command. If no refresh messages appear, inspect updater lifecycle logs and process health.

## Health-checked entry remains absent

**Symptom:** a dict entry with `ips` and `health_port` never produces an A answer.

**Likely boundary:** TCP reachability from the DNS process's network namespace, incorrect health port, timeout, or backend service state.

**Evidence:**

```bash
nc -zv 192.168.1.100 8080

docker exec a-healthy-dns python -c "import socket; socket.create_connection(('192.168.1.100', 8080), 2).close(); print('ok')"

docker logs --tail 300 a-healthy-dns | grep -E 'Checked IP|A records changed|Updating zone|Added A record|skipped'
```

**Interpretation:** host reachability does not prove container reachability. The application uses a raw TCP connection attempt, not HTTP status, content, ICMP, or application health. A timeout or refused connection marks the address unhealthy.

**Next action:** correct backend listening/addressing, Docker routing, security groups/firewalls, or the configured health port. Increase `--test-timeout` only when evidence shows valid connections routinely need longer; it also affects workload timing and shutdown bounds.

## NXDOMAIN versus NODATA is unexpected

**Symptom:** the response code does not match the operator's expectation for a missing type or name.

**Likely boundary:** active-zone owner existence, empty non-terminal detection, or confusion between “configured” and “currently published”.

**Evidence:**

```bash
dig @127.0.0.1 -p 53053 www.example.local A +noall +comments +answer +authority
dig @127.0.0.1 -p 53053 www.example.local AAAA +noall +comments +answer +authority
dig @127.0.0.1 -p 53053 parent.example.local A +noall +comments +answer +authority
```

**Interpretation:**

- Existing owner, absent type -> NOERROR/NODATA with SOA authority.
- Empty non-terminal with a published descendant -> NOERROR/NODATA with SOA authority.
- Owner and all descendants absent from the active zone -> NXDOMAIN with SOA authority.
- A configured health-checked owner with no publishable IP has no A node; unless it has a published descendant, its query is therefore NXDOMAIN.

**Next action:** inspect publication evidence before changing protocol expectations. Use [RFC 2308 and name-existence coverage](RFC-conformance.md#515-rfc-2308--negative-caching-of-dns-queries) for the exact contract.

## Alias-zone answer differs

**Symptom:** the same relative name under the primary and an alias produces different records or status.

**Likely boundary:** the alias was not accepted in the running configuration, the QNAME matches a more-specific configured origin, different server instances are being queried, or DNS caches contain versions from different times.

**Evidence:** query the same process directly and bypass recursive caches:

```bash
dig @127.0.0.1 -p 53053 www.primary.example A +noall +comments +answer +authority
dig @127.0.0.1 -p 53053 www.alias.example A +noall +comments +answer +authority
dig @127.0.0.1 -p 53053 alias.example SOA +noall +comments +answer
docker inspect -f '{{json .Config.Cmd}}' a-healthy-dns
```

**Interpretation:** aliases share one primary-zone record and health state. Answer owner names and negative SOA owners change to the matched alias, but equivalent relative A data should not diverge inside one process. Origins are matched most-specific first.

**Next action:** correct alias JSON or the queried instance. If direct answers from one process diverge in underlying A data, capture both wire responses and logs and treat it as an implementation defect against [alias-zone architecture](architecture.md#primary-and-alias-zones).

## DNSSEC signing fails or artifacts are missing

**Symptom:** startup fails around key loading/signing, or direct DNSKEY/NSEC/RRSIG queries do not find an expected generated dataset.

**Likely boundary:** key mount/path/permissions, PEM and selected algorithm compatibility, owner/type selection, signature refresh, or an expectation outside supported DNSSEC semantics.

**Evidence:**

```bash
docker inspect -f '{{json .Mounts}}' a-healthy-dns
docker logs --tail 200 a-healthy-dns | grep -Ei 'dnssec|sign|key'
dig @127.0.0.1 -p 53053 example.com DNSKEY
dig @127.0.0.1 -p 53053 example.com NSEC
dig @127.0.0.1 -p 53053 www.example.com RRSIG
```

**Interpretation:**

- No key path means signing is disabled.
- `Failed to load DNSSEC private key` identifies file access/read failure.
- `Failed to load private key` identifies algorithm loader, PEM, key type, or DNSKEY construction.
- `Zone signed with expiration time ...` confirms a signing event.
- Generated artifacts exist only at owners where dnspython creates them and are returned through exact-type lookup.
- A validating resolver failure or missing RRSIG augmentation on an ordinary `dig +dnssec` answer is not by itself a defect; full DNSSEC authoritative semantics are out of scope.

**Next action:** repair the [read-only key mount](docker.md#4-dnssec-deployment) or [key flags](configuration-reference.md#dnssec-parameters-optional). Use the [DNSSEC protocol boundary](RFC-conformance.md#7-out-of-scope-but-related-rfcs) before filing a wire-semantics defect.

## Docker port 53 is unreachable

**Symptom:** the container answers on a local high-port setup but not through standard host UDP `53`.

**Likely boundary:** host-port collision, wrong host/container mapping, process binding the wrong container port, Docker firewall/NAT, host firewall, upstream firewall, or host networking.

**Evidence:**

```bash
docker port a-healthy-dns
docker inspect -f '{{json .NetworkSettings.Ports}}' a-healthy-dns
lsof -nP -iUDP:53
sudo tcpdump -i any -n udp port 53
docker logs --tail 100 a-healthy-dns
```

**Interpretation:**

- `53:53053/udp` requires application `--port 53053`.
- `53:53/udp` requires application `--port 53` plus the documented non-root bind strategy.
- Host networking ignores `-p`; the process binds the host namespace directly.
- A listener log with no ingress in packet capture is upstream/firewall routing.
- Ingress with no container delivery is Docker/firewall mapping.

**Next action:** align the deployment with exactly one pattern in [Docker deployment](docker.md#5-deployment-patterns). Do not add a capability to a `53:53053` mapping; it cannot fix host publication.

## Graceful shutdown does not complete

**Symptom:** stop exceeds the runtime grace period, the process is killed, or logs contain `Zone Updater thread did not terminate gracefully`.

**Likely boundary:** an in-progress TCP health attempt, too-short container grace period, a stuck updater thread, or a signal not reaching PID 1.

**Evidence:**

```bash
docker stop --time 30 a-healthy-dns
docker inspect -f '{{.State.Status}} {{.State.ExitCode}} {{.State.FinishedAt}}' a-healthy-dns
docker logs --tail 100 a-healthy-dns
```

Look for `Received SIGTERM signal`, then `Stopping Zone Updater...`.

**Interpretation:** the stop event is checked between address operations, not inside an active operating-system connection call. The configured connection timeout plus management margin bounds the updater's join attempt. Docker can send SIGKILL when its own grace period expires.

**Next action:** set the runtime stop grace above `--test-timeout` plus cleanup margin, verify the CLI remains direct PID 1, and investigate backend/network calls that exceed their intended timeout. A persistent warning with adequate grace is an implementation/lifecycle defect.

## Logging is insufficient

**Symptom:** info logs prove lifecycle but do not show why an individual address or owner is absent.

**Likely boundary:** configured log level.

**Evidence and action:** recreate the process with `--log-level debug`. Log level is startup-only.

Debug adds per-IP checks, static-publication decisions, per-record additions/skips, signing times, and handler tracebacks. Avoid leaving debug enabled indefinitely on a busy public listener unless storage and sensitive operational metadata exposure have been assessed.

Use the markers and messages in [log interpretation](#log-interpretation) to select evidence; do not infer a health decision from query-summary logs alone.

## Responses are slow or the host is under pressure

**Symptom:** query latency, CPU/memory, signing work, or rebuild frequency is unexpectedly high.

**Likely boundary:** host saturation, query volume, backend flapping, aggressive refresh input, or DNSSEC signing cost.

**Evidence:**

```bash
time dig @127.0.0.1 -p 53053 www.example.local A
docker stats --no-stream a-healthy-dns
docker logs --since 15m a-healthy-dns | grep -c 'Updating zone'
docker logs --since 15m a-healthy-dns | grep -c 'A records changed'
```

**Interpretation:** query and updater paths are separate, but they share process/host resources. Repeated publication changes indicate backend flapping; rebuilds without A changes can be DNSSEC resign events. The loop waits only the remaining configured minimum interval after work.

**Next action:** stabilize backends first, then verify container resource policy and timing inputs. Use [timing mechanics](implementation/timing-and-dnssec.md) before changing refresh settings.

## CI or tests disagree with observed behaviour

**Symptom:** local/manual output differs from a unit, RFC-conformance, or Docker workflow result.

**Likely boundary:** different checkout/version, different Python/dependency environment, cached container image, unit versus component versus Docker test scope, or a manual query using different configuration.

**Evidence:**

```bash
git rev-parse HEAD
python --version
python -m pip show dnspython cryptography pytest
pytest
docker image inspect a-healthy-dns:local --format '{{.Id}} {{.Created}}'
docker inspect -f '{{json .Config.Image}} {{json .Config.Cmd}}' a-healthy-dns
```

**Interpretation:** unit tests mock time/network; RFC tests use real local UDP with pre-populated state; Docker workflow tests use a built image, real bridge network, and real TCP backend. They do not prove identical boundaries.

**Next action:** reproduce at the same test level with the same commit, dependencies, image, command, and query. Use [testing](testing.md#executable-evidence-map) to locate the contract owner and [workflow](workflow.md) for CI gates.

## Log interpretation

### Traffic markers

| Marker | Meaning | Typical input |
|---|---|---|
| `dns_traffic=normal` | Expected authoritative behaviour | Answers, NODATA, in-zone NXDOMAIN |
| `dns_traffic=noise` | Common traffic not actionable by itself | Out-of-zone REFUSED, unsupported class, unsupported EDNS version |
| `dns_traffic=junk` | Malformed or unusable DNS input | Short/malformed packets, invalid question count, response-build failure |
| `dns_traffic=suspicious` | Unusual traffic retained at warning | Inbound response packet, unsupported opcode |

Markers are operator hints, not incident severity. Volume, source, and deployment context determine action.

### Log levels

| Level | Evidence |
|---|---|
| `debug` | Per-address health/static decisions, per-record writes/skips, signing detail, tracebacks |
| `info` | Startup, listener, rebuilds, ordinary response summaries, and shutdown lifecycle |
| `warning` | Unsupported opcodes, inbound response packets, duplicate lifecycle calls, updater join failure |
| `error` | Startup configuration and key-loading failures |

### High-value messages

| Fragment | Interpretation | Next boundary |
|---|---|---|
| `Initializing zone...` | Synchronous initial build began | Startup |
| `Starting Zone Updater...` | Background loop is starting | Startup/publication |
| `DNS server listening on port ...` | UDP bind and serving loop reached | Transport/query |
| `Checked IP ... on port ...` | TCP result changed or was retained | Backend reachability |
| `has no health port; publishing as standard static entry` | Static path, no TCP probe | Static publication |
| `A records changed` | Candidate publication snapshot differs | Expect rebuild |
| `Updating zone...` | Atomic rebuild is starting | Zone publication |
| `Added A record ... to zone` | Owner has publishable addresses | Query verification |
| `A record ... skipped` | Owner has no publishable address | Health/static diagnosis |
| `Zone signing is near to expire` | Rebuild forced by resign threshold | DNSSEC timing |
| `Zone signed with expiration time ...` | Signing completed in candidate transaction | DNSSEC artifact query |
| `Answered DNS query from hosted zone` | Exact-type/ANY answer returned | Normal |
| `returning NODATA` | Existing name, requested type absent | Protocol interpretation |
| `returning NXDOMAIN` | Name and subtree absent from active view | Publication/name check |
| `Refused DNS query ...` | Origin or class rejected | Configuration/client |
| `returning NOTIMP` | Opcode unsupported | Client/scanner |
| `returning BADVERS` | EDNS version above zero rejected before zone lookup | Client EDNS configuration |
| `replying FORMERR` | Recoverable malformed request | Client/packet generator |
| `Ignoring malformed DNS packet` | Header too short; no response | Client/scan traffic |
| `Ignoring DNS response packet` | `QR=1`; no response | Misdirected/suspicious traffic |
| `Unable to build DNS response` | Parsed request could not become response | Debug traceback/client input |
| `Received ... signal` | Graceful shutdown began | Stop lifecycle |
| `Stopping Zone Updater...` | Updater stop/join began | Stop lifecycle |
| `did not terminate gracefully` | Join window expired | Shutdown diagnosis |

## Live debugging commands

```bash
# Base and negative behaviour
dig @127.0.0.1 -p 53053 example.local SOA
dig @127.0.0.1 -p 53053 example.local NS
dig @127.0.0.1 -p 53053 www.example.local A
dig @127.0.0.1 -p 53053 www.example.local AAAA
dig @127.0.0.1 -p 53053 www.example.local ANY

# Optional signing artifacts
dig @127.0.0.1 -p 53053 example.local DNSKEY
dig @127.0.0.1 -p 53053 example.local NSEC
dig @127.0.0.1 -p 53053 www.example.local RRSIG

# Traffic capture
sudo tcpdump -i any -n udp port 53053
sudo tcpdump -i any -n udp port 53053 -w dns-traffic.pcap

# Recent updater evidence
docker logs --tail 300 a-healthy-dns | grep -E 'Checked IP|has no health port|A records changed|Updating zone|Added A record|skipped'
```

Only `A records changed` and `Updating zone...` in the last command are info-level; the remaining publication detail requires debug.

## Monitoring and incident handoff

There is no built-in metrics or HTTP health endpoint. Monitor:

- process/container liveness;
- SOA response success for service and zone liveness;
- representative static and checked A answers;
- publication changes and rebuild frequency;
- CPU/memory and forced restarts; and
- signature/artifact checks when DNSSEC is enabled.

Collect for handoff: exact git commit or image tag/digest, queried server address/port, zone and QNAME/QTYPE, redacted CLI configuration, last 200 log lines, one complete failing `dig` output, packet-path evidence when transport-related, and backend connectivity evidence when health-related.

```bash
docker logs --tail 200 a-healthy-dns > dns-logs.txt
docker inspect a-healthy-dns > dns-inspect.json
docker version > system-info.txt
uname -a >> system-info.txt
```
