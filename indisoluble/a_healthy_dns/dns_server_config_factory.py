#!/usr/bin/env python3

"""DNS server configuration factory and validation.

Creates and validates DNS server configurations from command-line arguments,
handling zone setup, DNSSEC key management, and health check parameters.
"""

import json
import logging

import dns.dnssec
import dns.dnssecalgs
import dns.name

from typing import Any, NamedTuple

from indisoluble.a_healthy_dns.records.a_healthy_ip import AHealthyIp
from indisoluble.a_healthy_dns.records.a_healthy_record import AHealthyRecord
from indisoluble.a_healthy_dns.records.dnssec import ExtendedPrivateKey
from indisoluble.a_healthy_dns.records.zone_origins import ZoneOrigins
from indisoluble.a_healthy_dns.tools.is_valid_subdomain import (
    is_valid_fqdn,
    is_valid_subdomain,
)


class DnsServerConfig(NamedTuple):
    """DNS server configuration containing zone data and security settings."""

    zone_origins: ZoneOrigins
    primary_name_server: str
    name_servers: frozenset[str]
    a_records: frozenset[AHealthyRecord]
    ext_private_key: ExtendedPrivateKey | None


ARG_ALIAS_ZONES = "alias_zones"
ARG_DNSSEC_ALGORITHM = "priv_key_alg"
ARG_DNSSEC_PRIVATE_KEY_PATH = "priv_key_path"
ARG_HOSTED_ZONE = "zone"
ARG_NAME_SERVERS = "name_servers"
ARG_SUBDOMAIN_HEALTH_PORT = "health_port"
ARG_SUBDOMAIN_IP_LIST = "ips"
ARG_ZONE_RESOLUTIONS = "resolutions"


def _make_zone_origins(args: dict[str, Any]) -> ZoneOrigins | None:
    hosted_zone = args[ARG_HOSTED_ZONE]

    try:
        alias_zones = json.loads(args[ARG_ALIAS_ZONES])
    except json.JSONDecodeError as ex:
        logging.error("Failed to parse alias zones: %s", ex)
        return None

    if not isinstance(alias_zones, list):
        logging.error("Alias zones must be a list, got %s", type(alias_zones).__name__)
        return None

    try:
        zone_origins = ZoneOrigins(hosted_zone, alias_zones)
    except ValueError as ex:
        logging.error("Failed to create zone origins: %s", ex)
        return None

    return zone_origins


def _make_healthy_a_record(
    origin_name: dns.name.Name, subdomain: Any, sub_config: Any
) -> AHealthyRecord | None:
    success, error = is_valid_subdomain(
        subdomain, origin_name.to_text(omit_final_dot=True)
    )
    if not success:
        logging.error(
            "Zone resolution subdomain '%s' is not valid: %s", subdomain, error
        )
        return None

    subdomain_name = dns.name.from_text(subdomain, origin=origin_name)

    if isinstance(sub_config, list):
        ip_list = sub_config
        health_port = None
    elif isinstance(sub_config, dict):
        ip_list = sub_config.get(ARG_SUBDOMAIN_IP_LIST)
        if ip_list is None:
            logging.error(
                "Zone resolution for '%s' must include '%s' key",
                subdomain,
                ARG_SUBDOMAIN_IP_LIST,
            )
            return None

        if not isinstance(ip_list, list):
            logging.error(
                "IP list for '%s' must be a list, got %s",
                subdomain,
                type(ip_list).__name__,
            )
            return None

        if ARG_SUBDOMAIN_HEALTH_PORT not in sub_config:
            logging.error(
                "Zone resolution for '%s' must include '%s' key",
                subdomain,
                ARG_SUBDOMAIN_HEALTH_PORT,
            )
            return None

        health_port = sub_config[ARG_SUBDOMAIN_HEALTH_PORT]
        if health_port is None:
            logging.error(
                "Zone resolution for '%s' has invalid '%s': must not be null",
                subdomain,
                ARG_SUBDOMAIN_HEALTH_PORT,
            )
            return None
    else:
        logging.error(
            "Zone resolution for '%s' must be a list or a dictionary, got %s",
            subdomain,
            type(sub_config).__name__,
        )
        return None

    if not ip_list:
        logging.error("IP list for '%s' cannot be empty", subdomain)
        return None

    try:
        healthy_ips = [AHealthyIp(ip, health_port, False) for ip in ip_list]
    except ValueError as ex:
        logging.error("Invalid IP/port address in '%s': %s", subdomain, ex)
        return None

    return AHealthyRecord(subdomain_name, healthy_ips)


def _make_a_records(
    origin_name: dns.name.Name, args: dict[str, Any]
) -> frozenset[AHealthyRecord] | None:
    try:
        raw_resolutions = json.loads(args[ARG_ZONE_RESOLUTIONS])
    except json.JSONDecodeError as ex:
        logging.error("Failed to parse zone resolutions: %s", ex)
        return None

    if not isinstance(raw_resolutions, dict):
        logging.error(
            "Zone resolutions must be a dictionary, got %s",
            type(raw_resolutions).__name__,
        )
        return None

    if not raw_resolutions:
        logging.error("Zone resolutions cannot be empty")
        return None

    a_records = []
    source_subdomain_by_owner = {}
    for subdomain, sub_config in raw_resolutions.items():
        a_record = _make_healthy_a_record(origin_name, subdomain, sub_config)
        if a_record is None:
            logging.error("Failed to create A record for '%s'", subdomain)
            return None

        previous_subdomain = source_subdomain_by_owner.get(a_record.subdomain)
        if previous_subdomain is not None:
            logging.error(
                "Zone resolution subdomains '%s' and '%s' identify the same case-insensitive DNS owner '%s'",
                previous_subdomain,
                subdomain,
                a_record.subdomain,
            )
            return None

        source_subdomain_by_owner[a_record.subdomain] = subdomain
        a_records.append(a_record)

    return frozenset(a_records)


def _make_name_servers(args: dict[str, Any]) -> tuple[str, frozenset[str]] | None:
    try:
        name_servers = json.loads(args[ARG_NAME_SERVERS])
    except json.JSONDecodeError as ex:
        logging.error("Failed to parse name servers: %s", ex)
        return None

    if not isinstance(name_servers, list):
        logging.error(
            "Name servers must be a list, got %s", type(name_servers).__name__
        )
        return None

    if not name_servers:
        logging.error("Name server list cannot be empty")
        return None

    abs_name_servers = []
    for ns in name_servers:
        success, error = is_valid_fqdn(ns)
        if not success:
            logging.error("Name server '%s' is not a valid FQDN: %s", ns, error)
            return None

        abs_name_servers.append(f"{ns}.")

    return (abs_name_servers[0], frozenset(abs_name_servers))


def _load_dnssec_private_key(key_path: str) -> bytes | None:
    try:
        with open(key_path, "rb") as key_file:
            private_key = key_file.read()
            logging.info("Loaded DNSSEC private key from %s", key_path)
            return private_key
    except Exception as ex:
        logging.error("Failed to load DNSSEC private key: %s", ex)
        return None


def _make_private_key(args: dict[str, Any]) -> ExtendedPrivateKey | None:
    priv_key_pem = _load_dnssec_private_key(args[ARG_DNSSEC_PRIVATE_KEY_PATH])
    if priv_key_pem is None:
        return None

    try:
        alg = dns.dnssec.algorithm_from_text(args[ARG_DNSSEC_ALGORITHM])

        priv_key = dns.dnssecalgs.get_algorithm_cls(alg).from_pem(priv_key_pem)
        dnskey = dns.dnssec.make_dnskey(priv_key.public_key(), alg)
    except Exception as ex:
        logging.error("Failed to load private key: %s", ex)
        return None

    return ExtendedPrivateKey(private_key=priv_key, dnskey=dnskey)


def make_config(args: dict[str, Any]) -> DnsServerConfig | None:
    """Create complete DNS server configuration from command-line arguments."""
    zone_origins = _make_zone_origins(args)
    if zone_origins is None:
        return None

    a_records = _make_a_records(zone_origins.primary, args)
    if a_records is None:
        return None

    name_servers_result = _make_name_servers(args)
    if name_servers_result is None:
        return None
    primary_name_server, name_servers = name_servers_result

    ext_private_key = None
    if args[ARG_DNSSEC_PRIVATE_KEY_PATH]:
        ext_private_key = _make_private_key(args)
        if ext_private_key is None:
            return None

    return DnsServerConfig(
        zone_origins=zone_origins,
        primary_name_server=primary_name_server,
        name_servers=name_servers,
        a_records=a_records,
        ext_private_key=ext_private_key,
    )
