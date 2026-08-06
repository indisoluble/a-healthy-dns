# Python Conventions

This implementation reference owns Python-specific naming, import, declaration, class-layout, validation, logging, and annotation conventions for source and test code.

Repository-wide engineering constraints live in [engineering rules](../engineering-rules.md); package placement lives in [package and module layout](package-and-module-layout.md); test-specific conventions live in [testing](../testing.md). If a convention is itself the scoped problem, follow the pattern-change rules in [engineering rules](../engineering-rules.md#changing-established-patterns).

## Naming

| Context | Convention |
|---|---|
| Source modules | `snake_case.py` |
| Test modules | `test_<source_module>.py` |
| Classes | `PascalCase` |
| Functions and methods | `snake_case` |
| Constants | `UPPER_SNAKE_CASE` |
| Private helpers | Prefix `_` |
| CLI option names | `kebab-case`, such as `--hosted-zone` |
| `argparse` destinations and internal keys | `snake_case`, matching `ARG_*` constants where applicable |

## Import ordering

Organize imports into these groups, separated by blank lines:

1. standard-library direct imports (`import X`);
2. third-party direct imports (`import X`);
3. standard-library from-imports (`from X import Y`);
4. third-party from-imports (`from X import Y`);
5. local imports (`from indisoluble.a_healthy_dns... import Y`).

Within each group, sort statements alphabetically by full statement text. Skip unused groups without collapsing the remaining group boundaries.

```python
import json

import dns.dnssectypes
import dns.name
import pytest

from unittest.mock import patch

from dns.dnssecalgs.rsa import PrivateRSASHA256

from indisoluble.a_healthy_dns import dns_server_config_factory as dscf
from indisoluble.a_healthy_dns.records.a_healthy_ip import AHealthyIp
```

Local imports normally use `from ... import ...`; aliases are acceptable when they reduce repeated access noise.

## Module-level declarations

A **constant** is a module-level `UPPER_SNAKE_CASE` or `_UPPER_SNAKE_CASE` assignment intended to stay stable. Lowercase module-level assignments are not constants.

A **simple declaration** defines a type shape or lightweight local control-flow signal without owning domain, service, framework, I/O, lifecycle, or mutation behaviour. This includes `TypeVar`, `ParamSpec`, type aliases, `NamedTuple`, `Enum`, and local exception classes used only to redirect helper flow. Such an exception may define `__init__` solely to initialize its diagnostic message and store payload used by its catcher.

A **runtime class** has ordinary behaviour: public methods or properties, domain state, service orchestration, framework inheritance, resource lifecycle, I/O, mutation, or reusable API surface.

Use this module-level order:

1. simple declarations;
2. private constants;
3. public constants;
4. private helper functions (`def _...`);
5. public functions;
6. runtime classes.

Keep simple declarations directly after imports and sort them alphabetically by identifier using case-insensitive ordering. Do not subdivide them by declaration type. Separate declaration groups with blank lines and sort constants alphabetically within their private and public groups.

```python
class RRSigLifetime(NamedTuple):
    resign: int
    expiration: int


class _DropQuery(Exception):
    ...


_P = ParamSpec("_P")


_MAX_TTL = (1 << 31) - 1

DEFAULT_TTL = 60
```

Classification examples:

| Declaration | Group |
|---|---|
| `ShouldAbortOp = Callable[[], bool]` | Simple type alias |
| `class RRSigAction(NamedTuple): ...` | Simple immutable data shape |
| `class RefreshARecordsResult(Enum): ...` | Simple named state set |
| `class _DropQuery(Exception): ...` | Simple local control-flow signal |
| `class _QuestionRejected(Exception): ...` with a payload-only initializer | Simple local control-flow signal |
| `class AHealthyIp: ...` | Runtime domain class |
| `class DnsServerUdpHandler(socketserver.BaseRequestHandler): ...` | Runtime framework class |

If a module-level constant must be constructed from a runtime class in the same module, define that class first and keep the ordering exception local. Do not otherwise move a runtime class above constants merely because it is a class.

## Module headers

Every non-empty source module starts with a shebang and a module docstring:

```python
#!/usr/bin/env python3

"""Short description of what this module provides.

Optional longer explanation of scope and design intent.
"""
```

Non-empty test files include `#!/usr/bin/env python3` but omit the module docstring. Empty package `__init__.py` files in source and tests are exempt from both requirements.

## Primitive validator signature

Primitive validators in `tools/` accept `Any` because input is untrusted and return `tuple[bool, str]`: `(True, "")` on success or `(False, error_message)` on failure.

```python
from typing import Any


def is_valid_ip(ip: Any) -> tuple[bool, str]:
    if not isinstance(ip, str):
        return (False, "It must be a string")

    return (True, "")
```

Domain assembly may translate failed validator results into logged configuration failure or `ValueError`, depending on the boundary.

## Class member layout

This order applies to source classes and class-based test helpers:

1. class-owned `@property` accessors;
2. `__init__`;
3. dunder methods for equality, hashing, representation, or ordering when they are not the primary protocol surface;
4. private methods;
5. protocol-conformance members, such as context-manager hooks;
6. inheritance-conformance members, such as framework-required hooks;
7. ordinary public methods.

Add a single-line comment before each protocol or inheritance section and name the exact contract. If both occur, protocol conformance comes first. Properties required by a protocol or inherited class belong under that section comment, not above `__init__`. Add `# Public methods.` only when ordinary public API follows one of those conformance sections.

```python
class ExampleService:
    @property
    def name(self) -> str: ...

    def __init__(self, state: str) -> None: ...

    def __repr__(self) -> str: ...

    def _load_state(self) -> str: ...

    # Implements context manager protocol.
    def __enter__(self) -> ExampleService: ...

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> bool:
        ...

    # Implements BaseWorker inheritance contract.
    def run(self) -> None: ...

    # Public methods.
    def refresh(self) -> None: ...
```

When a class has no protocol or inheritance section, place public methods after private methods without adding a public-method section comment.

## Immutable containers and runtime values

Use `NamedTuple` for immutable data containers with no behaviour beyond construction, such as configuration, key inputs, and signature timing.

```python
class DnsServerConfig(NamedTuple):
    zone_origins: ZoneOrigins
    primary_name_server: str
    name_servers: frozenset[str]
    a_records: frozenset[AHealthyRecord]
    ext_private_key: ExtendedPrivateKey | None
```

Use runtime classes for values with validation or update behaviour, including `AHealthyIp`, `AHealthyRecord`, and `ZoneOrigins`. Those classes still follow the architectural immutability invariant: update methods return `self` for an equal state or a replacement object for a changed state.

## Logging

Use deferred `%`-style formatting with `logging` calls, not f-strings or `str.format()`:

```python
logging.error("Invalid IP address '%s': %s", ip, error)
logging.debug("Created A record with ttl: %d, and IPs: %s", ttl, ips)
```

The runtime's traffic markers and operator-facing message interpretation are documented in [troubleshooting](../troubleshooting.md#log-interpretation).

## Type annotations

Every source function and method signature includes parameter and return annotations. Use `Any` only when a boundary intentionally accepts unvalidated external input.

Use Python 3.11 spelling:

- built-in generics such as `list[str]`, `tuple[bool, str]`, `dict[str, Any]`, and `frozenset[AHealthyRecord]`;
- union syntax such as `str | None` rather than `Optional[str]`;
- `from __future__ import annotations` when forward references are required, with the type name written directly rather than quoted; and
- `typing` imports only for constructs without built-in syntax, such as `Any`, `Callable`, `NamedTuple`, and `ParamSpec`.

```python
from __future__ import annotations

from typing import Any


def is_valid_ip(ip: Any) -> tuple[bool, str]:
    ...


def updated_status(self, is_healthy: bool) -> AHealthyIp:
    ...
```
