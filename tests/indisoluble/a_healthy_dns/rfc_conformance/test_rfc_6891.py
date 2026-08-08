#!/usr/bin/env python3

import logging

import dns.edns
import dns.flags
import dns.message
import dns.name
import dns.opcode
import dns.rcode
import dns.rdataclass
import dns.rdatatype
import pytest

from indisoluble.a_healthy_dns.dns_server_udp_handler import (
    _CLASSIC_UDP_PAYLOAD_SIZE,
)
from indisoluble.a_healthy_dns.records.zone_origins import ZoneOrigins

from . import support as s


def _assert_fixed_edns_response(response):
    assert response.edns == 0
    assert response.payload == _CLASSIC_UDP_PAYLOAD_SIZE
    assert response.ednsflags == 0
    assert response.options == ()


def _make_opt_wire():
    query = dns.message.make_query(
        "test.example.com.",
        dns.rdatatype.A,
        use_edns=0,
        payload=1232,
    )
    return query.to_wire()[-11:]


def _make_duplicate_opt_wire():
    query = dns.message.make_query(
        "test.example.com.",
        dns.rdatatype.A,
        use_edns=0,
        payload=1232,
    )
    wire = bytearray(query.to_wire())
    wire[10:12] = (2).to_bytes(2, "big")
    wire.extend(_make_opt_wire())
    return bytes(wire)


def _make_misplaced_opt_wire():
    query = dns.message.make_query("test.example.com.", dns.rdatatype.A)
    wire = bytearray(query.to_wire())
    wire[6:8] = (1).to_bytes(2, "big")
    wire.extend(_make_opt_wire())
    return bytes(wire)


def test_plain_query_response_does_not_add_opt(live_server):
    host, port = live_server
    query = dns.message.make_query(s.SUBDOMAIN_FQDN, dns.rdatatype.A)

    response = s.udp_query(host, port, query)

    s.assert_response_header(
        response,
        query_id=query.id,
        rcode=dns.rcode.NOERROR,
        aa=True,
    )
    assert response.edns == -1


@pytest.mark.parametrize("advertised_payload", [128, 512, 1232, 4096])
def test_edns0_response_advertises_fixed_512_byte_payload(
    live_server, advertised_payload
):
    host, port = live_server
    query = dns.message.make_query(
        s.SUBDOMAIN_FQDN,
        dns.rdatatype.A,
        use_edns=0,
        payload=advertised_payload,
    )

    wire = s.udp_query_wire(host, port, query)
    response = dns.message.from_wire(wire)

    s.assert_response_header(
        response,
        query_id=query.id,
        rcode=dns.rcode.NOERROR,
        aa=True,
    )
    _assert_fixed_edns_response(response)
    assert len(wire) <= _CLASSIC_UDP_PAYLOAD_SIZE


def test_edns0_response_ignores_request_flags_options_and_padding(live_server):
    host, port = live_server
    query = dns.message.make_query(
        s.SUBDOMAIN_FQDN,
        dns.rdatatype.A,
        use_edns=0,
        payload=4096,
        want_dnssec=True,
        options=[
            dns.edns.GenericOption(dns.edns.OptionType.PADDING, b"\x00" * 16),
            dns.edns.GenericOption(65001, b"ignored"),
        ],
    )
    query.ednsflags |= 0x0001

    response = s.udp_query(host, port, query)

    s.assert_response_header(
        response,
        query_id=query.id,
        rcode=dns.rcode.NOERROR,
        aa=True,
    )
    _assert_fixed_edns_response(response)


@pytest.mark.parametrize("ordinary_validation", ["opcode", "question-count", "class"])
def test_unsupported_edns_version_precedes_ordinary_validation_and_zone_lookup(
    ordinary_validation, dns_client_address, caplog
):
    zone_origins = ZoneOrigins("example.com", [])
    zone = s.make_zone(zone_origins, s.FakeTransaction())
    server = s.make_server(zone, zone_origins)
    rdclass = (
        dns.rdataclass.CH
        if ordinary_validation == "class"
        else dns.rdataclass.IN
    )
    query = dns.message.make_query(
        "outside.invalid.",
        dns.rdatatype.A,
        rdclass=rdclass,
        use_edns=1,
        payload=4096,
        want_dnssec=True,
    )
    if ordinary_validation == "opcode":
        query.set_opcode(dns.opcode.STATUS)
    elif ordinary_validation == "question-count":
        query.question.clear()

    with caplog.at_level(logging.INFO):
        mock_sock = s.handle_wire(query.to_wire(), dns_client_address, server)

    response = s.sent_response(mock_sock, dns_client_address)
    s.assert_response_header(
        response,
        query_id=query.id,
        rcode=dns.rcode.BADVERS,
        aa=False,
    )
    s.assert_section_counts(response)
    assert response.edns == 0
    assert response.payload == _CLASSIC_UDP_PAYLOAD_SIZE
    assert not response.ednsflags & dns.flags.DO
    assert response.options == ()
    assert zone.reader_calls == 0
    s.assert_log_record(
        caplog,
        logging.INFO,
        "DNS query uses unsupported EDNS version; returning BADVERS",
        s.DNS_TRAFFIC_NOISE,
    )


@pytest.mark.parametrize(
    "wire_data",
    [_make_duplicate_opt_wire(), _make_misplaced_opt_wire()],
    ids=["duplicate-opt", "misplaced-opt"],
)
def test_invalid_opt_input_retains_parser_formerr(
    wire_data, dns_client_address, caplog
):
    zone_origins = ZoneOrigins("example.com", [])
    zone = s.make_zone(zone_origins, s.FakeTransaction())
    server = s.make_server(zone, zone_origins)

    with caplog.at_level(logging.INFO):
        mock_sock = s.handle_wire(wire_data, dns_client_address, server)

    response = s.sent_response(mock_sock, dns_client_address)
    s.assert_response_header(
        response,
        query_id=int.from_bytes(wire_data[:2], "big"),
        rcode=dns.rcode.FORMERR,
        aa=False,
    )
    s.assert_section_counts(response)
    assert zone.reader_calls == 0
    s.assert_log_record(
        caplog,
        logging.INFO,
        "Malformed DNS query; replying FORMERR",
        s.DNS_TRAFFIC_JUNK,
    )


def test_oversized_edns_answer_remains_512_bytes_with_opt_and_tc(
    dns_client_address,
):
    zone_origins = ZoneOrigins("example.com", [])
    query_name = dns.name.from_text("many", origin=zone_origins.primary)
    relative_name = zone_origins.relativize(query_name)
    addresses = [f"192.0.2.{index}" for index in range(1, 101)]
    rdataset = s.make_a_rdataset(*addresses)
    zone = s.make_zone(
        zone_origins,
        s.FakeTransaction(nodes={relative_name: s.FakeNode(rdataset)}),
    )
    server = s.make_server(zone, zone_origins)
    query = dns.message.make_query(
        query_name,
        dns.rdatatype.A,
        use_edns=0,
        payload=4096,
    )

    mock_sock = s.handle_wire(query.to_wire(), dns_client_address, server)

    wire = s.sent_wire(mock_sock, dns_client_address)
    response = dns.message.from_wire(wire)
    assert len(wire) <= _CLASSIC_UDP_PAYLOAD_SIZE
    s.assert_response_header(
        response,
        query_id=query.id,
        rcode=dns.rcode.NOERROR,
        aa=True,
        tc=True,
    )
    _assert_fixed_edns_response(response)
