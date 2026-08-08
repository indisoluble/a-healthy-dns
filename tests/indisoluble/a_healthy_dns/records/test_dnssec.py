#!/usr/bin/env python3

import datetime
import unittest.mock

import dns.dnssec

from indisoluble.a_healthy_dns.records.dnssec import ExtendedPrivateKey, iter_rrsig_key
from indisoluble.a_healthy_dns.records.time import (
    _RFC8767_RECOMMENDED_TTL_CAP as RFC8767_RECOMMENDED_TTL_CAP,
)

_MAX_INTERVAL = 60
_DNSKEY_TTL = 1200
_RRSIG_RESIGN_SECONDS = 1200
_RRSIG_EXPIRATION_SECONDS = 3120
_FIXED_NOW = datetime.datetime(2025, 6, 21, 12, 0, 0, tzinfo=datetime.timezone.utc)


def _make_extended_private_key():
    mock_private_key = unittest.mock.Mock(spec=dns.dnssec.PrivateKey)
    mock_dnskey = unittest.mock.Mock(spec=dns.dnssec.DNSKEY)

    return ExtendedPrivateKey(
        private_key=mock_private_key,
        dnskey=mock_dnskey,
    )


def _configure_datetime_mock(mock_datetime, timestamps):
    mock_datetime.datetime.now.side_effect = timestamps
    mock_datetime.timezone = datetime.timezone
    mock_datetime.timedelta = datetime.timedelta


def _assert_rrsig_key(
    result,
    *,
    ext_private_key,
    inception,
    dnskey_ttl=_DNSKEY_TTL,
    resign_seconds=_RRSIG_RESIGN_SECONDS,
    expiration_seconds=_RRSIG_EXPIRATION_SECONDS,
):
    assert result.resign == inception + datetime.timedelta(seconds=resign_seconds)
    assert result.key.keys == [(ext_private_key.private_key, ext_private_key.dnskey)]
    assert result.key.dnskey_ttl == dnskey_ttl
    assert result.key.inception == inception
    assert result.key.expiration == inception + datetime.timedelta(
        seconds=expiration_seconds
    )


class TestRRSigKeyGeneration:
    @unittest.mock.patch("indisoluble.a_healthy_dns.records.dnssec.datetime")
    def test_first_iteration_sets_key_ttl_and_signature_lifetime(self, mock_datetime):
        ext_private_key = _make_extended_private_key()
        _configure_datetime_mock(mock_datetime, [_FIXED_NOW])

        rrsig_key_iterator = iter_rrsig_key(_MAX_INTERVAL, ext_private_key)
        result = next(rrsig_key_iterator)

        _assert_rrsig_key(result, ext_private_key=ext_private_key, inception=_FIXED_NOW)

    @unittest.mock.patch("indisoluble.a_healthy_dns.records.dnssec.datetime")
    def test_multiple_iterations_use_current_timestamp(self, mock_datetime):
        timestamps = [
            datetime.datetime(2025, 6, 21, 12, 0, 0, tzinfo=datetime.timezone.utc),
            datetime.datetime(2025, 6, 22, 12, 0, 0, tzinfo=datetime.timezone.utc),
            datetime.datetime(2025, 6, 23, 12, 0, 0, tzinfo=datetime.timezone.utc),
        ]
        ext_private_key = _make_extended_private_key()
        _configure_datetime_mock(mock_datetime, timestamps)

        rrsig_key_iterator = iter_rrsig_key(_MAX_INTERVAL, ext_private_key)
        results = [next(rrsig_key_iterator) for _ in timestamps]

        assert len(results) == len(timestamps)
        for result, timestamp in zip(results, timestamps):
            _assert_rrsig_key(
                result,
                ext_private_key=ext_private_key,
                inception=timestamp,
            )

    @unittest.mock.patch("indisoluble.a_healthy_dns.records.dnssec.datetime")
    def test_oversized_interval_caps_ttl_without_capping_signature_expiration(
        self, mock_datetime
    ):
        ext_private_key = _make_extended_private_key()
        _configure_datetime_mock(mock_datetime, [_FIXED_NOW])

        rrsig_key_iterator = iter_rrsig_key(1_500_000_000, ext_private_key)
        result = next(rrsig_key_iterator)

        _assert_rrsig_key(
            result,
            ext_private_key=ext_private_key,
            inception=_FIXED_NOW,
            dnskey_ttl=RFC8767_RECOMMENDED_TTL_CAP,
            resign_seconds=RFC8767_RECOMMENDED_TTL_CAP,
            expiration_seconds=RFC8767_RECOMMENDED_TTL_CAP * 8,
        )
