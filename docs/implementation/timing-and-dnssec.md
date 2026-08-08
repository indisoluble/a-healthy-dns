# Timing and DNSSEC Implementation

This implementation reference owns the exact refresh workload calculation, DNS timing formulas, SOA serial mechanics, and optional signing sequence for **A Healthy DNS**.

The [requirements](../requirements.md) state the durable timing and DNSSEC constraints. [Architecture](../architecture.md#dnssec-integration-boundary) owns the integration boundary. [RFC conformance](../RFC-conformance.md#what-level-1-does-not-cover) owns what the generated artifacts do and do not mean on the wire.

## Workload bound

`dns_server_zone_updater._calculate_max_interval()` derives a conservative workload value used as the input to record and signature timing. Let:

- `m` be the configured positive minimum update interval;
- `t` be the configured positive TCP connection timeout;
- `h(r)` be the number of health-checked IPs for configured owner `r` (static IPs do not count);
- `d` be `DELTA_PER_RECORD_MANAGEMENT` (`1`); and
- `s` be `_DELTA_PER_RECORD_SIGN` (`2`) when DNSSEC is enabled, otherwise `0`.

Then:

```text
per_record_overhead = d + s

max_loop_duration = sum(
    h(record) * t + per_record_overhead
    for every configured A-record owner
)

max_interval = max(m, max_loop_duration)
```

The overhead is included once for every configured owner, including a static-only owner. The connection term counts only health-checked addresses because static addresses do not open TCP connections.

Despite its source name, `max_interval` is a TTL/signature sizing input, not the background thread's sleep target. The thread targets the configured `m`: after a refresh it waits `max(0, m - elapsed)`. If work exceeds `m`, it starts the next cycle without an additional delay.

## DNS timing formulas

`records/time.py` is the single code owner of formulas. Given `M = max_interval`, let `TTL_CAP = 604800` seconds (seven days) and `cap_ttl(value) = min(max(value, 0), TTL_CAP)`:

| Value | Current expression |
|---|---|
| A TTL | `cap_ttl(2 * M)` |
| NS TTL | `cap_ttl(30 * A_TTL)` |
| SOA RR TTL | `NS_TTL` |
| DNSKEY TTL | `cap_ttl(10 * A_TTL)` |
| SOA refresh | `DNSKEY_TTL` |
| SOA retry | `A_TTL` |
| SOA expire | `5 * SOA_RETRY` |
| SOA minimum / negative-cache input | `A_TTL` |
| RRSIG resign delay | `SOA_REFRESH` |
| RRSIG expiration delay | `2 * SOA_REFRESH + SOA_EXPIRE + SOA_RETRY` |

`_ttl_clamped()` applies [RFC 8767's recommended seven-day cap](https://www.rfc-editor.org/rfc/rfc8767.html#section-4) to generated TTL values. A, NS, SOA RR, DNSKEY, SOA minimum, negative-response SOA, and synthesized HINFO TTLs therefore remain between `0` and `604800` seconds. Updater construction rejects non-positive inputs, so zero values occur only when calculators are tested directly or reused outside that boundary.

SOA refresh, retry, and expire are [RFC 1035 SOA maintenance intervals](https://www.rfc-editor.org/rfc/rfc1035.html#section-3.3.13), not TTL fields, so they are not independently passed through `_ttl_clamped()`. Their existing formulas reuse capped TTL values: refresh and retry reach at most seven days, while expire reaches at most 35 days.

RRSIG resign and expiration delays produce [RFC 4034 signature-validity timestamps](https://www.rfc-editor.org/rfc/rfc4034.html#section-3.1.5), not TTL fields. They retain their existing composite formula rather than receiving the TTL cap directly. With oversized timing input, resign reaches at most seven days and expiration reaches at most 56 days.

### Synthesized HINFO timing

RFC 8482 HINFO is not stored in the zone. The query handler reads the matched apex SOA and uses:

```text
HINFO TTL = min(stored SOA RR TTL, SOA.MINIMUM)
```

That is the same helper and value used for negative-response SOA authority, so `ANY` minimization introduces no independent timing constant.

## SOA generation

`records.soa_record.iter_soa_record()` constructs a new SOA dataset for each rebuild with:

- the configured first nameserver as MNAME;
- `hostmaster.<primary-origin>` as RNAME;
- the next serial from `_iter_soa_serial()`; and
- the derived refresh, retry, expire, and minimum fields above.

`tools.uint32_current_time.uint32_current_time()` returns the integer Unix timestamp and raises `OverflowError` above `2^32 - 1`. `_iter_soa_serial()` retains the previous emitted value and waits one second when the clock would produce a duplicate consecutive serial. This guarantees distinct consecutive process-local serials without implementing secondary-server serial comparison or replication.

## DNSSEC key assembly

When `--priv-key-path` is present, configuration assembly:

1. reads PEM bytes from the configured path;
2. converts the selected algorithm text through dnspython;
3. asks dnspython's algorithm class to load the PEM key;
4. derives the public DNSKEY; and
5. stores the pair as `ExtendedPrivateKey`.

File errors, unsupported loaders, algorithm/key mismatches, and key-construction errors fail startup. The parser's accepted algorithm names are supplied by the installed dnspython enum below `INDIRECT`; parser acceptance alone does not guarantee a usable key.

Exact flags and defaults are in the [configuration reference](../configuration-reference.md#dnssec-parameters-optional); container mount handling is in [Docker deployment](../docker.md#4-dnssec-deployment).

## Signature generation and refresh

`records.dnssec.iter_rrsig_key()` is a stateful generator. For each signing event it:

1. reads current UTC time as inception;
2. calculates expiration and resign timestamps from the derived delays;
3. yields the private-key/DNSKEY pair, DNSKEY TTL, inception, expiration, and resign time; and
4. remains ready to generate the next timestamps at the next signing event.

Updater construction initializes the resign threshold to the Unix epoch, ensuring the synchronous initial zone build signs immediately. `_sign_zone()` obtains the next generated input and calls `dns.dnssec.sign_zone()` inside the active writer transaction. dnspython adds generated DNSKEY, NSEC, and applicable RRSIG datasets.

After signing, the updater stores the yielded resign time. Each background cycle checks it after refreshing A-state. A reached threshold forces a complete zone rebuild and fresh signatures even if publication state did not change.

Signing failure aborts the writer transaction; a partially signed zone is not published.

## Protocol boundary

Generated DNSSEC datasets live in the same zone as base data, and the query handler's generic exact-type lookup can return one when it exists at the queried owner. There is no signing-aware response pipeline:

- the minimal EDNS(0) response envelope does not interpret the DO bit or trigger DNSSEC-specific processing;
- no automatic RRSIG augmentation of ordinary answers;
- no authenticated denial response construction; and
- no repository-enforced DNSSEC algorithm policy beyond parser/loader availability.

Those limitations are normative in [RFC conformance](../RFC-conformance.md#7-out-of-scope-but-related-rfcs). Do not infer full DNSSEC authoritative-server support from successful artifact generation.

## Validation evidence

| Concern | Executable evidence |
|---|---|
| Workload bound and signing overhead | `tests/indisoluble/a_healthy_dns/test_dns_server_zone_updater.py` |
| TTL cap and SOA/signature formulas | `tests/indisoluble/a_healthy_dns/records/test_time.py` |
| SOA data and unique consecutive serials | `tests/indisoluble/a_healthy_dns/records/test_soa_record.py` and RFC 1982 tests |
| Signature timestamp generation | `tests/indisoluble/a_healthy_dns/records/test_dnssec.py` |
| Generated DNSKEY/NSEC/RRSIG data | `tests/indisoluble/a_healthy_dns/test_dns_server_zone_updater.py` |
| TTL protocol range | `tests/indisoluble/a_healthy_dns/rfc_conformance/test_rfc_8767.py` |
| RFC 8482 HINFO TTL reuse | `tests/indisoluble/a_healthy_dns/rfc_conformance/test_rfc_8482.py` |

Any formula change must update this document, focused calculator/updater tests, relevant protocol evidence, and configuration guidance if operator-visible interactions change.
