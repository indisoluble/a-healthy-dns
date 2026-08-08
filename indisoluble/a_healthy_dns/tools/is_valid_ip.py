#!/usr/bin/env python3

"""IPv4 address validation utilities.

Provides functions to validate IPv4 addresses by checking octet format
and numeric ranges.
"""

from typing import Any


def is_valid_ip(ip: Any) -> tuple[bool, str]:
    """Validate IPv4 address format and octet ranges."""
    if not isinstance(ip, str):
        return (False, "It must be a string")

    parts = ip.split(".")
    if len(parts) != 4:
        return (False, "IP address must have 4 octets")

    for part in parts:
        if not part or not all("0" <= character <= "9" for character in part):
            return (False, "Each octet must be a number between 0 and 255")

        normalized_part = part.lstrip("0") or "0"
        if len(normalized_part) > 3 or (
            len(normalized_part) == 3 and normalized_part > "255"
        ):
            return (False, "Each octet must be a number between 0 and 255")

    return (True, "")
