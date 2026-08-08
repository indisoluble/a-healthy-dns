#!/usr/bin/env python3

import pytest

from indisoluble.a_healthy_dns.records.time import (
    _RFC8767_RECOMMENDED_TTL_CAP as RFC8767_RECOMMENDED_TTL_CAP,
    calculate_a_ttl,
    calculate_dnskey_ttl,
    calculate_ns_ttl,
    calculate_rrsig_lifetime,
    calculate_soa_expire,
    calculate_soa_min_ttl,
    calculate_soa_refresh,
    calculate_soa_retry,
    calculate_soa_ttl,
)

_MAX_INTERVAL = 60
_OVERSIZED_INTERVAL = 1_500_000_000
_NON_POSITIVE_INTERVALS = [0, -60]
_NON_POSITIVE_INTERVAL_IDS = ["zero-interval", "negative-interval"]

_TIMING_CASES = [
    ("a-ttl", calculate_a_ttl, 120),
    ("ns-ttl", calculate_ns_ttl, 3600),
    ("soa-ttl", calculate_soa_ttl, 3600),
    ("soa-refresh", calculate_soa_refresh, 1200),
    ("soa-retry", calculate_soa_retry, 120),
    ("soa-expire", calculate_soa_expire, 600),
    ("soa-min-ttl", calculate_soa_min_ttl, 120),
    ("dnskey-ttl", calculate_dnskey_ttl, 1200),
]

_TIMING_EXPECTATION_PARAMS = [
    (calculator, expected) for case_id, calculator, expected in _TIMING_CASES
]
_TIMING_CALCULATORS = [
    calculator for case_id, calculator, expected in _TIMING_CASES
]
_TIMING_IDS = [case_id for case_id, calculator, expected in _TIMING_CASES]
_TTL_CALCULATORS = [
    calculate_a_ttl,
    calculate_dnskey_ttl,
    calculate_ns_ttl,
    calculate_soa_min_ttl,
    calculate_soa_ttl,
]


class TestTimingCalculations:
    @pytest.mark.parametrize(
        "calculator,expected", _TIMING_EXPECTATION_PARAMS, ids=_TIMING_IDS
    )
    def test_timing_calculators_derive_values_from_max_interval(
        self, calculator, expected
    ):
        assert calculator(_MAX_INTERVAL) == expected

    @pytest.mark.parametrize(
        "max_interval,expected",
        [
            (302_399, 604_798),
            (302_400, RFC8767_RECOMMENDED_TTL_CAP),
            (302_401, RFC8767_RECOMMENDED_TTL_CAP),
        ],
    )
    def test_a_ttl_uses_rfc8767_recommended_seven_day_cap(
        self, max_interval, expected
    ):
        assert calculate_a_ttl(max_interval) == expected

    @pytest.mark.parametrize("calculator", _TTL_CALCULATORS)
    def test_ttl_calculators_cap_oversized_values_to_seven_days(self, calculator):
        assert calculator(_OVERSIZED_INTERVAL) == RFC8767_RECOMMENDED_TTL_CAP

    def test_soa_maintenance_timers_remain_derived_from_capped_ttls(self):
        assert calculate_soa_refresh(_OVERSIZED_INTERVAL) == (
            RFC8767_RECOMMENDED_TTL_CAP
        )
        assert calculate_soa_retry(_OVERSIZED_INTERVAL) == (
            RFC8767_RECOMMENDED_TTL_CAP
        )
        assert calculate_soa_expire(_OVERSIZED_INTERVAL) == (
            RFC8767_RECOMMENDED_TTL_CAP * 5
        )

    @pytest.mark.parametrize(
        "max_interval", _NON_POSITIVE_INTERVALS, ids=_NON_POSITIVE_INTERVAL_IDS
    )
    @pytest.mark.parametrize(
        "calculator", _TIMING_CALCULATORS, ids=_TIMING_IDS
    )
    def test_timing_calculators_return_zero_for_non_positive_interval(
        self, calculator, max_interval
    ):
        assert calculator(max_interval) == 0


class TestRRSigLifetimeCalculation:
    def test_rrsig_lifetime_derives_resign_and_expiration_from_soa_timing(self):
        lifetime = calculate_rrsig_lifetime(_MAX_INTERVAL)

        assert lifetime.resign == 1200
        assert lifetime.expiration == 3120

    def test_oversized_interval_preserves_composite_signature_lifetime(self):
        lifetime = calculate_rrsig_lifetime(_OVERSIZED_INTERVAL)

        assert lifetime.resign == RFC8767_RECOMMENDED_TTL_CAP
        assert lifetime.expiration == RFC8767_RECOMMENDED_TTL_CAP * 8

    @pytest.mark.parametrize(
        "max_interval", _NON_POSITIVE_INTERVALS, ids=_NON_POSITIVE_INTERVAL_IDS
    )
    def test_rrsig_lifetime_returns_zero_timing_for_non_positive_interval(
        self, max_interval
    ):
        lifetime = calculate_rrsig_lifetime(max_interval)

        assert lifetime.resign == 0
        assert lifetime.expiration == 0
