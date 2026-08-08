# Zone Update and Query Processing

This implementation reference owns the current source-level publication, transaction, background-loop, and UDP query algorithms. The [architecture](../architecture.md) remains authoritative for component boundaries and invariants; [RFC conformance](../RFC-conformance.md) remains authoritative for wire behaviour.

## Source anchors

| Concern | Current symbol |
|---|---|
| Publication service | `dns_server_zone_updater.DnsServerZoneUpdater` |
| Background wrapper | `dns_server_zone_updater_threaded.DnsServerZoneUpdaterThreaded` |
| Active state | `dns.versioned.Zone` created by `DnsServerZoneUpdater` |
| UDP request handler | `dns_server_udp_handler.DnsServerUdpHandler` |
| Zone-origin matching | `records.zone_origins.ZoneOrigins` |
| Health aggregate | `records.a_healthy_record.AHealthyRecord` |
| Address health value | `records.a_healthy_ip.AHealthyIp` |
| TCP probe | `tools.can_create_connection.can_create_connection` |

## Publication state

`AHealthyIp` stores normalized IPv4 text, an optional health port, and a boolean publication/health state. `AHealthyRecord` stores one absolute owner name and a `frozenset` of those address values.

Both objects are immutable by convention:

- `AHealthyIp.updated_status()` returns `self` when the boolean is unchanged or a new value when it changes.
- `AHealthyRecord.updated_ips()` returns `self` when the IP-state set is equal or a new record when it changes.

Configuration constructs every address with `is_healthy=False`. The updater then owns all interpretation:

- `health_port is None` means a static address and becomes `True` during refresh without a TCP call;
- a numeric health port means `_can_create_connection(ip, port)` supplies the new boolean.

The current implementation uses value comparison of prior and candidate `healthy_ips` sets to detect changes. Object identity is an optimization of the update methods, not the change-detection contract.

## Updater construction

`DnsServerZoneUpdater.__init__()`:

1. rejects non-positive `min_interval` or `connection_timeout`;
2. calculates the timing workload bound described in [timing and DNSSEC](timing-and-dnssec.md#workload-bound);
3. constructs the stable NS dataset and SOA iterator;
4. constructs a DNSSEC signature iterator and epoch resign threshold only when a key is configured;
5. copies configured A-record aggregates into updater-owned state;
6. binds A-record and TCP-probe helpers to the derived timing/timeout values; and
7. creates an empty `dns.versioned.Zone` rooted at the primary origin.

Constructing an updater does not populate the zone or perform a health check.

## Refresh algorithm

`update(should_abort=...)` delegates to `_refresh_a_recs()` and returns one of three internal outcomes:

- `NO_CHANGES`: every owner completed and the candidate value sets equal the prior sets;
- `CHANGES`: every owner completed and at least one value set differs; or
- `ABORTED`: the stop callback became true before an address was processed.

For each configured owner, `_refresh_a_record()` checks the abort callback before each address. It then either marks a static address publishable or performs one TCP probe for a checked address. Candidate records accumulate in local lists. An abort observed before a remaining address discards the candidate snapshot. Once the final address completes, the complete candidate replaces `_a_recs` and may be published even if a stop arrived during that final check.

After a complete refresh:

1. `CHANGES` requests a rebuild.
2. `_is_zone_sign_near_to_expire()` also requests a rebuild when signing is enabled and the resign threshold has arrived.
3. The first direct call to `update()` rebuilds even without a state change if no zone has yet been created.
4. Otherwise the current committed zone remains unchanged.

## Zone rebuild transaction

`initialize_zone()` owns the complete write path:

```text
zone.writer()
    -> _clear_zone()
    -> _add_records_to_zone()
         -> apex NS
         -> next apex SOA serial
         -> one A rdataset for each owner with publishable IPs
    -> _sign_zone() when configured
    -> context-manager commit
```

`_clear_zone()` deletes every existing node in the transaction. `_add_a_record_to_zone()` skips an owner when `make_a_record()` returns `None`. Signing occurs before transaction exit and therefore succeeds or fails with the same atomic rebuild.

The `dns.versioned.Zone` writer context commits on normal exit and rolls back on exception. Code must not explicitly commit inside this context and then continue using the transaction; `tests/indisoluble/a_healthy_dns/test_dnspython_transaction.py` records the relevant dnspython behaviour.

All future zone mutations must join this single transaction rather than open a parallel writer path.

## Initial publication

`DnsServerZoneUpdaterThreaded.start()` calls `initialize_zone()` synchronously before starting the daemon loop. Because all configured addresses initially have false state, that first version contains apex NS/SOA, optional signing artifacts, and no configured A data.

The new background thread runs `update()` immediately. Static addresses become publishable and checked addresses receive their first TCP result in that cycle. If the snapshot changes, the updater commits the first A-bearing version. The main process proceeds to bind and serve UDP after `start()` returns, so the background refresh and listener setup can overlap.

This detail explains why startup verification may need to retry an A query while an SOA query already succeeds.

## Background loop and stop behaviour

`DnsServerZoneUpdaterThreaded._update_zone_loop()` records the start time with `time.monotonic()`, calls `update()` with a callback backed by `threading.Event.is_set()`, and subtracts monotonic elapsed work from the configured `min_interval`. System wall-clock corrections therefore do not alter the calculated wait.

- If work finishes early, `Event.wait(remaining_seconds)` provides an interruptible delay.
- If work takes at least the minimum interval, the next cycle starts without an extra wait.
- A stop event observed before an address aborts the candidate refresh.
- A TCP connection already in progress cannot be interrupted by the callback; its configured timeout bounds that wait.
- A stop event arriving during the final address check may allow the completed candidate to be published.

`stop()` sets the event and joins for `connection_timeout + DELTA_PER_RECORD_MANAGEMENT`. It returns `False` and logs a warning if the daemon thread remains alive after that window. Calling `start()` on a live updater or `stop()` on an inactive updater is idempotent with a warning rather than a second lifecycle transition.

## Query processing

`DnsServerUdpHandler.handle()` processes one datagram in this order:

1. `_drop_inbound_response_packet()` inspects a readable header and drops packets with `QR=1`.
2. `_parse_query()` calls `dns.message.from_wire()`.
   - `ShortHeader` drops the packet because a complete transaction header is unavailable.
   - Other `DNSException` parse failures recover the ID plus opcode/RD header bits and raise an internal response carrying `FORMERR`.
3. `_make_response_message()` builds a base response with dnspython, sets `our_payload=512`, and passes `pad=0` to disable automatic response padding. A plain query still produces no OPT record; a parsed EDNS query produces one EDNS(0) OPT record advertising 512 bytes with no flags or options. An unbuildable response is logged and dropped.
4. `_validate_edns_version()` runs before ordinary question validation. A request version above zero produces non-authoritative `BADVERS` in the fixed EDNS(0) envelope and skips opcode, question-count, class, and zone processing.
5. `_validated_question()` requires standard QUERY opcode, exactly one question, and class IN, producing NOTIMP, FORMERR, or REFUSED before zone classification when those checks fail.
6. `_update_response()` delegates the valid question to `_classify_query()` and applies its rcode, AA state, answer, and authority data.
7. `_response_to_udp_wire()` serializes with `max_size=512` and `prefer_truncation=True`, including for clients that advertise a larger EDNS payload.
8. The server socket sends the wire response to `client_address`.

`dns.message.from_wire()` remains the only EDNS parser. Malformed, duplicate, or misplaced OPT records therefore follow the same parser-failure `FORMERR` path as other recoverable malformed messages. Valid request DO/reserved flags and options do not affect response construction; the response OPT carries neither flags nor options.

The [Level 1 protocol target](../RFC-conformance.md#3-level-1-protocol-target) is normative if this implementation outline and the declared wire contract ever disagree.

### Origin and owner classification

`ZoneOrigins` stores the primary and aliases as absolute names sorted from most-specific to least-specific. `origin_for()` returns the matching origin, and `relativize()` converts an absolute query to the relative node name stored in the primary zone.

`_classify_query()` refuses an unmatched origin without opening a zone reader. For a match, it opens one `zone.reader()` transaction and classifies the relative name:

1. An existing node goes to `_classify_existing_node_query()`.
2. A missing node with any descendant from `txn.iterate_names()` is an empty non-terminal and goes to `_classify_empty_non_terminal_query()`.
3. A missing node with no descendant is NXDOMAIN.

An existing node returns:

- synthesized HINFO for `ANY`;
- an RRset built from the exact matching rdataset; or
- NODATA with matched-apex SOA authority when the type is absent.

An empty non-terminal returns synthesized HINFO for `ANY` or NODATA with SOA authority for other types. NXDOMAIN also receives matched-apex SOA authority. `_build_apex_soa()` centralizes the negative TTL as `min(stored SOA TTL, SOA.MINIMUM)`, and RFC 8482 HINFO reuses that same value.

Alias queries read the same relative node but build answer and authority owner names from the alias query/matched origin.

## Changing publication behaviour

When changing health or static publication:

1. keep `AHealthyIp` passive and immutable;
2. keep mode interpretation in the updater;
3. preserve all-or-nothing candidate replacement on abort;
4. rebuild only through `initialize_zone()` and its single writer transaction;
5. update requirements if observable publication changes; and
6. cover static behaviour, health transitions, abort, and atomic output at their existing test levels.

## Changing query behaviour

When changing request handling:

1. identify whether parsing, question validation, origin matching, name existence, type lookup, response construction, or serialization owns the change;
2. preserve non-authoritative handling before zone classification;
3. keep the reader transaction and query path free of writes and health I/O;
4. update the canonical [RFC conformance document](../RFC-conformance.md) before duplicating semantics elsewhere; and
5. add or adjust the most-specific `test_rfc_<number>.py` evidence plus any focused handler test.

Operator-facing log interpretation belongs in [troubleshooting](../troubleshooting.md#log-interpretation), not in this algorithm reference.
