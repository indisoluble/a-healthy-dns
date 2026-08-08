# Docker Deployment Guide

This is the task-oriented owner for deploying, securing, verifying, stopping, and upgrading the **A Healthy DNS** container. Exact CLI option definitions remain in the [configuration reference](configuration-reference.md); runtime diagnosis remains in [troubleshooting](troubleshooting.md).

Compose commands use `docker compose`. Replace it with `docker-compose` only when operating a legacy standalone installation.

Angle-bracket tokens such as `<version>`, `<host>`, and `<zone>` are operator substitutions; do not pass them literally to the shell or an orchestrator.

## 1. Runtime contract

| Aspect | Contract |
|---|---|
| Image construction | `cgr.dev/chainguard/python:latest-dev` builder and minimal `cgr.dev/chainguard/python:latest` runtime |
| Process | `/app/venv/bin/a-healthy-dns` runs directly as PID 1 and handles `SIGINT` and `SIGTERM` |
| User | Chainguard default non-root uid `65532` |
| CLI | Arguments after the image name are ordinary `a-healthy-dns` flags |
| Listener | Process default is UDP `53053`; `EXPOSE 53/udp` is metadata and does not change or publish the listener |
| Zone state | In-memory only; each container performs its own health checks |
| DNSSEC mount | `/app/keys`, with mounted keys readable by uid `65532` |
| Filesystem | Minimal runtime has Python but no shell or OS package manager; `/app/venv` contains only the application and runtime dependencies, not `pip`, `setuptools`, or `wheel` |
| Port-53 boundary | Prefer host `53` -> container `53053`; use a namespaced sysctl when the process itself must bind `53`; capability is a verified fallback only |

The image relies on the base image's default user rather than adding a `USER` instruction. Current [Chainguard Python image specifications](https://images.chainguard.dev/directory/image/python/specifications) identify uid `65532` and a shell-less/package-manager-less runtime. External key permissions are resolved numerically; no host account named `65532` is required.

Docker `EXPOSE` is descriptive metadata. A listener becomes reachable from outside a bridge container only when a port is published. Docker's [port publishing documentation](https://docs.docker.com/engine/network/port-publishing/) is the platform authority for host/container mapping and exposure.

## 2. Quick local container run

### Published image

**Prerequisites:** Docker is running; local UDP port `53053` is free; `dig` is installed on the host.

```bash
docker run -d \
  --name a-healthy-dns \
  -p 127.0.0.1:53053:53053/udp \
  indisoluble/a-healthy-dns \
  --port 53053 \
  --hosted-zone example.local \
  --zone-resolutions '{"www":["192.168.1.200"],"checked":{"ips":["192.168.1.100","192.168.1.101"],"health_port":8080}}' \
  --ns '["ns1.dns.example.net"]'
```

**Security consequence:** the explicit `127.0.0.1` binding limits this quick start to the Docker host. Omitting the host IP publishes on all host interfaces by default.

**Success criteria:** the container remains running; the apex responds authoritatively; the static record appears after the first updater refresh.

```bash
docker ps --filter name=a-healthy-dns
dig @127.0.0.1 -p 53053 example.local SOA
dig @127.0.0.1 -p 53053 www.example.local A
docker logs --tail 50 a-healthy-dns
```

**Expected first-run race:** SOA exists in the synchronous initial zone, while configured A data appears after the background updater's first refresh. Retry the A query briefly.

**Failure and next diagnostic:** if the container exited, inspect `docker logs --tail 100 a-healthy-dns`; if it is running but queries time out, inspect `docker port a-healthy-dns` and use [queries time out](troubleshooting.md#queries-time-out).

### Build the current checkout

**Prerequisite:** run from the repository root with network access to the configured base images and Python dependencies.

```bash
docker build -t a-healthy-dns:local .

docker run -d \
  --name a-healthy-dns-local \
  -p 127.0.0.1:53053:53053/udp \
  a-healthy-dns:local \
  --port 53053 \
  --hosted-zone example.local \
  --zone-resolutions '{"www":["192.168.1.200"]}' \
  --ns '["ns1.dns.example.net"]'
```

**Success criteria:** the build completes, the container stays up, and the SOA/A verification queries above answer on `127.0.0.1:53053`. Use `docker logs --tail 50 a-healthy-dns-local` for this container.

**Failure and next diagnostic:** a build failure belongs to image/dependency resolution; a post-build startup failure belongs to configuration, keys, or binding. Use the first error from `docker build --progress=plain .` or the container logs rather than attempting to install tools inside the minimal runtime.

## 3. Using Compose

The repository's [`docker-compose.example.yml`](../docker-compose.example.yml) is the executable baseline.

**Prerequisites:** Docker Compose is installed; host UDP port `53` is free and may be published by the Docker daemon; command arguments have been edited for the intended zone.

```bash
cp docker-compose.example.yml docker-compose.yml
# Edit command arguments before startup.
docker compose -f docker-compose.yml config
docker compose up -d
```

The example:

- builds the current checkout;
- maps host UDP `53` to non-privileged container UDP `53053`;
- uses the same CLI configuration surface as direct execution;
- inherits uid `65532`;
- sets `no-new-privileges`, drops all capabilities, and uses a dedicated bridge network;
- illustrates CPU/memory policy through `deploy.resources`; and
- restarts unless explicitly stopped.

**Security consequence:** `53:53053/udp` publishes on all host interfaces. Restrict the host address in the mapping or enforce host/network firewall policy when the service must not be public. Confirm that the chosen Compose implementation enforces `deploy.resources`; implementations differ outside Swarm deployments.

**Success criteria:** configuration renders without error, the service is `Up`, and `dig @<host> example.com SOA` plus a configured A query succeed.

```bash
docker compose ps
docker compose logs --tail 100 a-healthy-dns
dig @127.0.0.1 example.com SOA
```

**Failure and next diagnostic:** `docker compose config` failures are YAML/Compose problems; an exited service is configuration or runtime setup; a live service with no response is port/network policy. Follow the matching symptom in [troubleshooting](troubleshooting.md).

To deploy a release instead of the checkout, replace `build: .` with `image: indisoluble/a-healthy-dns:<version>`.

## 4. DNSSEC deployment

DNSSEC artifact publication is optional.

**Prerequisites:** a PEM private key compatible with the selected algorithm; a host directory readable by numeric uid `65532`; an understanding of the [limited DNSSEC wire scope](RFC-conformance.md#what-level-1-does-not-cover).

```bash
docker run -d \
  --name a-healthy-dns-dnssec \
  --user 65532 \
  --cap-drop=ALL \
  --security-opt=no-new-privileges:true \
  -p 53:53053/udp \
  --mount type=bind,src="$(pwd)/keys",dst=/app/keys,readonly \
  indisoluble/a-healthy-dns:<version> \
  --port 53053 \
  --hosted-zone example.com \
  --zone-resolutions '{"www":["192.168.1.200"]}' \
  --ns '["ns1.dns.example.net"]' \
  --priv-key-path /app/keys/private.pem \
  --priv-key-alg RSASHA256
```

**Security consequence:** the private key is mounted read-only and remains outside the image, but the process must still be able to read it. Do not loosen host permissions beyond the deployment identity that needs access.

**Success criteria:** startup logs contain `Loaded DNSSEC private key`; direct queries for generated artifacts at owners where they exist can return DNSKEY, NSEC, or RRSIG data.

```bash
docker logs --tail 100 a-healthy-dns-dnssec
dig @127.0.0.1 example.com DNSKEY
dig @127.0.0.1 example.com NSEC
```

**Failure and next diagnostic:** unreadable files, a PEM/algorithm mismatch, or an unsupported loader stop startup. Inspect logs, verify numeric permissions with host tools, and follow [DNSSEC signing fails](troubleshooting.md#dnssec-signing-fails-or-artifacts-are-missing).

## 5. Deployment patterns

### High-port local or lab deployment

- **Prerequisites:** a free high UDP port and no requirement to answer on standard DNS port `53`.
- **Configuration:** use the [quick local run](#2-quick-local-container-run) and bind it to `127.0.0.1` for host-only access or an explicit host address for controlled remote access.
- **Security consequence:** no privileged bind path or capability is involved. Exposure depends on the host IP used with `-p`.
- **Success:** `dig @<published-address> -p 53053 <zone> SOA` returns an authoritative answer.
- **Failure / next:** verify `docker port`, host firewall policy, and [query timeout diagnostics](troubleshooting.md#queries-time-out).

### Bridge deployment on host port 53

This is the standard exposure pattern when the process does not need to bind container port `53`.

**Prerequisites:** rootful Docker or another runtime allowed to publish host UDP port `53`; no conflicting host listener; inbound UDP `53` permitted by host and upstream firewalls.

```bash
docker run -d \
  --name a-healthy-dns \
  --user 65532 \
  --cap-drop=ALL \
  --security-opt=no-new-privileges:true \
  -p 53:53053/udp \
  indisoluble/a-healthy-dns:<version> \
  --port 53053 \
  --hosted-zone example.com \
  --zone-resolutions '{"www":{"ips":["10.0.1.100","10.0.1.101"],"health_port":80},"static":["10.0.1.200"]}' \
  --ns '["ns1.dns.example.net","ns2.dns.example.net"]'
```

**Security consequence:** the application stays non-root and has no Linux capabilities. The Docker daemon owns host-port publication. With no explicit host IP, the port is available on all host interfaces.

**Success criteria:** `docker port` reports container `53053/udp` published on host port `53`, and `dig @<host> example.com SOA` succeeds without specifying a non-standard port.

**Failure and next diagnostic:** if container logs show a listener on `53053` but host queries fail, the boundary is Docker publication or firewalling, not application binding. Follow [Docker port 53 is unreachable](troubleshooting.md#docker-port-53-is-unreachable).

### Bridge mode with container port 53

Use this only when the platform requires the process itself to bind container port `53`.

**Prerequisites:** Linux and a runtime that can set `net.ipv4.ip_unprivileged_port_start` in the container network namespace.

```bash
docker run -d \
  --name a-healthy-dns \
  --user 65532 \
  --sysctl net.ipv4.ip_unprivileged_port_start=53 \
  --cap-drop=ALL \
  --security-opt=no-new-privileges:true \
  -p 53:53/udp \
  indisoluble/a-healthy-dns:<version> \
  --port 53 \
  --hosted-zone example.com \
  --zone-resolutions '{"www":["10.0.1.200"]}' \
  --ns '["ns1.dns.example.net"]'
```

**Security consequence:** the non-root process can bind ports at or above the namespaced threshold without receiving a capability. This changes the container network namespace, not the image or host-wide threshold.

**Success criteria:** the container remains running, logs `DNS server listening on port 53`, and the host-port query succeeds.

**Failure and next diagnostic:** a runtime may reject the sysctl or fail the bind. Inspect the container creation error first, then application logs. If the platform cannot set this sysctl, use the capability fallback only after verifying its semantics on that runtime.

#### Runtime-specific `NET_BIND_SERVICE` fallback

**Prerequisites:** the platform cannot set the namespaced sysctl, its runtime is known to grant `CAP_NET_BIND_SERVICE` effectively to uid `65532`, and the process itself must bind port `53`. This fallback is not the baseline; the image contains no file capability on Python or the console script.

```bash
docker run -d \
  --name a-healthy-dns \
  --user 65532 \
  --cap-drop=ALL \
  --cap-add=NET_BIND_SERVICE \
  --security-opt=no-new-privileges:true \
  -p 53:53/udp \
  indisoluble/a-healthy-dns:<version> \
  --port 53 \
  --hosted-zone example.com \
  --zone-resolutions '{"www":["10.0.1.200"]}' \
  --ns '["ns1.dns.example.net"]'
```

**Security consequence:** the process receives one additional effective capability. Keep every other capability dropped and retain `no-new-privileges`.

**Success criteria:** runtime inspection shows `CAP_NET_BIND_SERVICE` in the executed process's effective set, logs show a listener on port `53`, and a host query succeeds.

**Failure and next diagnostic:** if only the bounding/permitted set contains the capability or the bind still fails, the runtime does not satisfy this pattern. Use runtime/host capability inspection and return to the high-port mapping or sysctl pattern. Do not add `setcap`, `libcap`, a new build stage, or root execution; those choices change the accepted image contract.

### Host networking

**Prerequisites:** a platform that supports host networking; only one process/task may own host UDP `53`; the host or VM permits non-root port-53 binding through `net.ipv4.ip_unprivileged_port_start=53`, or the runtime-specific capability fallback is known to work.

Host networking shares the host network namespace, so Docker port publishing is ignored. Set the sysctl on the host before startup:

```bash
sudo sysctl -w net.ipv4.ip_unprivileged_port_start=53

docker run -d \
  --name a-healthy-dns \
  --network host \
  --user 65532 \
  --cap-drop=ALL \
  --security-opt=no-new-privileges:true \
  indisoluble/a-healthy-dns:<version> \
  --port 53 \
  --hosted-zone example.com \
  --zone-resolutions '{"www":["10.0.1.200"]}' \
  --ns '["ns1.dns.example.net"]'
```

Persist the host setting through the operating system's sysctl configuration when required. Docker confirms that host mode shares the host network namespace and [ignores published-port flags](https://docs.docker.com/engine/network/drivers/host/).

**Security consequence:** network isolation is reduced and the sysctl affects the host namespace. There is no Docker NAT port boundary.

**Success criteria:** host UDP `53` is owned by the container process and an external query reaches it.

**Failure and next diagnostic:** check the host sysctl, existing port owner, host firewall, and container logs. Do not add `-p`; it has no effect in host mode.

### Redundant authoritative nodes

**Prerequisites:** two or more hosts, identical startup configuration and key material where applicable, delegated NS records for each node, and health-check reachability from every node.

Run one instance per host and publish all authoritative nodes in the zone's NS set. Each instance checks backends and builds state independently.

**Consequence:** there is no cross-node state synchronization, transfer, or consensus. Concurrent nodes can temporarily publish different A sets when their network observations differ.

**Success criteria:** direct SOA and representative A queries to every authoritative node succeed; delegation includes each intended node.

**Failure and next diagnostic:** compare exact image tags, redacted CLI arguments, backend reachability, and logs on each node before attributing answer differences to DNS caching.

## 6. Runtime hardening

Baseline controls:

- retain uid `65532`;
- set `no-new-privileges`;
- publish host `53` to non-privileged container `53053` where possible;
- drop all capabilities when using that mapping or the sysctl strategy;
- mount DNSSEC keys read-only;
- pin a versioned image for production; and
- apply CPU/memory policy appropriate to zone size, query load, and signing work.

The Dockerfile declares `/app/keys` as a volume. Docker can otherwise create a writable anonymous volume there. A strict deployment should mount the real read-only key directory or an explicit empty read-only directory when DNSSEC is disabled.

**Prerequisites for a read-only root:** an explicit `/app/keys` mount and a constrained writable temporary filesystem if the runtime environment or dependencies require temporary files.

```bash
mkdir -p empty-keys

docker run -d \
  --name a-healthy-dns \
  --user 65532 \
  --cap-drop=ALL \
  --read-only \
  --tmpfs /tmp:rw,noexec,nosuid \
  --security-opt=no-new-privileges:true \
  -p 53:53053/udp \
  --mount type=bind,src="$(pwd)/empty-keys",dst=/app/keys,readonly \
  indisoluble/a-healthy-dns:<version> \
  --port 53053 \
  --hosted-zone example.com \
  --zone-resolutions '{"www":["10.0.1.200"]}' \
  --ns '["ns1.dns.example.net"]'
```

**Success criteria:** the container starts, DNS queries succeed, and `docker inspect` reports the intended user, read-only root, dropped capabilities, security option, mounts, and port mapping.

**Failure and next diagnostic:** a permission error identifies a missing writable path or unreadable bind mount. Inspect mounts and numeric ownership from the host; do not expect shell tools inside the runtime image.

## 7. Container shutdown and runtime verification

### Graceful stop

Docker sends `SIGTERM` and later `SIGKILL` when the grace period expires, as specified by [`docker container stop`](https://docs.docker.com/reference/cli/docker/container/stop/). Choose a grace period longer than the configured health-check timeout plus updater and server cleanup margin.

```bash
docker stop --time 30 a-healthy-dns
docker inspect -f '{{.State.Status}} {{.State.ExitCode}}' a-healthy-dns
docker logs --tail 50 a-healthy-dns
```

**Success criteria:** logs show the received signal and updater stop, the container exits without forced-kill evidence, and the exit code is zero for a normal stop.

**Failure and next diagnostic:** `Zone Updater thread did not terminate gracefully`, an exit code associated with forced termination, or a container still stopping indicates the shutdown boundary. Follow [graceful shutdown does not complete](troubleshooting.md#graceful-shutdown-does-not-complete).

### Health and log verification

There is no HTTP or container `HEALTHCHECK`. Combine process/container liveness with a representative authoritative query:

```bash
docker inspect -f '{{.State.Running}}' a-healthy-dns
dig @127.0.0.1 -p 53053 example.local SOA
dig @127.0.0.1 -p 53053 www.example.local A
docker logs --since 5m a-healthy-dns
```

Use SOA for service/zone liveness and an A query for publication liveness. A health-checked A name is also a backend-health assertion; select probes accordingly.

## 8. Production image pinning and upgrades

Use a version-specific tag in deployment configuration rather than the moving `latest` tag. Record or pin the resolved digest where the deployment platform requires an immutable reference.

```bash
docker pull indisoluble/a-healthy-dns:<version>
docker image inspect indisoluble/a-healthy-dns:<version> --format '{{index .RepoDigests 0}}'
```

Upgrade procedure:

1. Record the currently deployed tag/digest and redacted startup arguments.
2. Pull the target version.
3. Review release notes and configuration/documentation changes between versions.
4. Recreate one instance with the same mounts, network/security settings, and new pinned image.
5. Verify container state, SOA, one static A name, each critical health-checked name, alias zones, logs, and DNSSEC artifacts when enabled.
6. Roll out remaining instances only after the selected checks pass.

**Success criteria:** every direct authoritative node passes the same post-deploy query set and runs the expected digest.

**Failure and rollback:** recreate the failed instance with the previously recorded pinned tag/digest and unchanged configuration, then repeat verification. Do not use `latest` as a rollback target.

Release production and correction mechanics are in [release](release.md).

## 9. Orchestrator notes

Preserve these boundaries in Kubernetes, ECS, Nomad, Swarm, or equivalent platforms:

- UDP listener and service exposure;
- CLI arguments rather than a separate environment-variable mapping;
- uid `65532` and non-root enforcement;
- `no-new-privileges` or the platform equivalent;
- `/app/keys` read-only when signing is enabled;
- external/service port `53` targeting container port `53053` where possible; and
- a stop grace period that permits the signal and updater join sequence.

### Kubernetes

Use a Service with `port: 53`, `protocol: UDP`, and `targetPort: 53053` when the process need not bind port `53`. This avoids a capability or sysctl.

For a non-hostNetwork pod whose process must bind port `53`, set the pod-level network sysctl:

```yaml
spec:
  securityContext:
    runAsNonRoot: true
    runAsUser: 65532
    sysctls:
      - name: net.ipv4.ip_unprivileged_port_start
        value: "53"
  containers:
    - name: a-healthy-dns
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop: ["ALL"]
```

Kubernetes lists `net.ipv4.ip_unprivileged_port_start` as a safe sysctl from 1.22 and states that `net.*` pod sysctls are not allowed with host networking; see the official [sysctl documentation](https://kubernetes.io/docs/tasks/administer-cluster/sysctl-cluster/). For `hostNetwork: true`, set the node/VM sysctl or use a platform-verified capability fallback.

**Success criteria:** pod security context is accepted, endpoints are ready by the platform's selected DNS probe, and direct UDP queries to the Service and pod path behave as intended.

**Failure and next diagnostic:** a rejected pod indicates security policy/sysctl admission; a running pod with an unreachable Service indicates selector, endpoint, UDP service, or network-policy configuration.

### AWS ECS Anywhere / external VMs

Use `EXTERNAL` compatibility. AWS documents that external instances do not support `awsvpc`, service load balancing, or service discovery; tasks use `bridge`, `host`, or `none` networking. See [Amazon ECS clusters for external instances](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/ecs-anywhere.html).

For authoritative inbound traffic, publish the external VM addresses in delegation and permit UDP `53` through VM and upstream firewalls.

#### Bridge task

Use bridge mode to keep container networking and map VM UDP `53` to process UDP `53053`:

```json
{
  "family": "a-healthy-dns",
  "requiresCompatibilities": ["EXTERNAL"],
  "networkMode": "bridge",
  "cpu": "256",
  "memory": "256",
  "containerDefinitions": [
    {
      "name": "a-healthy-dns",
      "image": "indisoluble/a-healthy-dns:<version>",
      "essential": true,
      "user": "65532",
      "readonlyRootFilesystem": true,
      "dockerSecurityOptions": ["no-new-privileges"],
      "linuxParameters": {"capabilities": {"drop": ["ALL"]}},
      "portMappings": [
        {"containerPort": 53053, "hostPort": 53, "protocol": "udp"}
      ],
      "command": [
        "--port", "53053",
        "--hosted-zone", "example.com",
        "--zone-resolutions", "{\"www\":[\"10.0.1.200\"]}",
        "--ns", "[\"ns1.dns.example.net\"]"
      ]
    }
  ]
}
```

This task requires no `systemControls` or added capability. If bridge mode must use container port `53`, use ECS `systemControls` for the namespaced sysctl only where the external launch environment supports it.

#### Host-network task

Host mode answers directly on VM UDP `53`. Set `net.ipv4.ip_unprivileged_port_start=53` on the VM before task startup; task-level network `systemControls` do not provide a separate host-mode network namespace.

```json
{
  "family": "a-healthy-dns",
  "requiresCompatibilities": ["EXTERNAL"],
  "networkMode": "host",
  "cpu": "256",
  "memory": "256",
  "containerDefinitions": [
    {
      "name": "a-healthy-dns",
      "image": "indisoluble/a-healthy-dns:<version>",
      "essential": true,
      "user": "65532",
      "readonlyRootFilesystem": true,
      "dockerSecurityOptions": ["no-new-privileges"],
      "linuxParameters": {"capabilities": {"drop": ["ALL"]}},
      "portMappings": [
        {"containerPort": 53, "hostPort": 53, "protocol": "udp"}
      ],
      "command": [
        "--port", "53",
        "--hosted-zone", "example.com",
        "--zone-resolutions", "{\"www\":[\"10.0.1.200\"]}",
        "--ns", "[\"ns1.dns.example.net\"]"
      ]
    }
  ]
}
```

If the VM sysctl cannot be changed, add `NET_BIND_SERVICE` only when that ECS/Docker combination grants it effectively to uid `65532` and verify the running process. Only one host-mode task per VM can own UDP `53`.

`readonlyRootFilesystem` is optional hardening, not an application requirement. When DNSSEC is enabled, add a read-only host key mount readable by uid `65532`; otherwise omit key volumes or mount an explicit empty read-only directory according to the filesystem policy.

**Success criteria:** the task remains `RUNNING`, the expected VM UDP mapping/listener exists, direct SOA/A queries to the VM succeed, and the task can reach configured backend health ports.

**Failure and next diagnostic:** inspect ECS task stop reason, Docker/container logs on the external VM, port ownership, VM sysctl, inbound firewalls, and outbound access to ECS/SSM regional endpoints. CloudWatch logging additionally requires its task role and logging driver configuration.
