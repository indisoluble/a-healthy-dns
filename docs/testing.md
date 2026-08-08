# Testing

Test strategy and validation commands for **A Healthy DNS**.

This document is the canonical home for test taxonomy, local validation commands, test placement, naming, and coverage expectations. Engineering principles live in [`docs/engineering-rules.md`](engineering-rules.md); CI workflow behavior lives in [`docs/workflow.md`](workflow.md).

## Local setup

```bash
python3.11 -m venv venv
source venv/bin/activate
pip install -e ".[test]"
```

Use Python 3.11 or newer. CI currently runs the Python test workflow on Python 3.11.

## Local validation commands

Use the coverage command as the local equivalent of the `test python code` workflow. The full CI gate also includes Docker integration and version checks; see [`docs/workflow.md`](workflow.md).

### Run Python tests

```bash
pytest
```

This runs the configured local pytest suite and default coverage reports from `pyproject.toml`. It does not run Docker end-to-end workflow checks.

### Run tests with coverage

```bash
pytest --cov=indisoluble.a_healthy_dns --cov-report=term --cov-report=xml
```

Coverage is measured over `indisoluble.a_healthy_dns` only. `tests/` is excluded. Coverage and pytest settings are centralized in `pyproject.toml`.

Other local helpers:

- `pytest tests/.../test_foo.py` for a single file.
- `pytest -v` for verbose output.
- `pytest --cov=indisoluble.a_healthy_dns --cov-report=html` for local HTML output in `coverage_html_report/`.

No numeric coverage threshold is configured. Coverage reports are diagnostic evidence, while the repository requirement is that each behavior change receives tests at the lowest level that can observe its contract and broader evidence when protocol, packaging, or real I/O is involved.

## Test categories

### Unit tests

- Framework: `pytest` with standard fixtures and `unittest.mock`.
- Test file location: mirror the source path by default. Example: `indisoluble/a_healthy_dns/records/a_healthy_ip.py` -> `tests/indisoluble/a_healthy_dns/records/test_a_healthy_ip.py`.
- Test file naming: `test_<module_name>.py`.
- No real network calls in unit tests.
- No real time dependencies in unit tests.
- Prefer one behavior per test. Multiple assertions are acceptable when together they document one observable outcome or contract.
- Coverage excludes `tests/` at run time and extends report exclusions with `__repr__`, `raise NotImplementedError`, `raise ImportError`, `if __name__ == '__main__'`, and `pass` via `pyproject.toml`.

Cross-cutting behavior tests that do not map to a single source module may live at `tests/indisoluble/a_healthy_dns/`. Protocol conformance tests that prove the Level 1 RFC contract live under `tests/indisoluble/a_healthy_dns/rfc_conformance/` instead of mirroring a source module. Small, justified exceptions are allowed when a dedicated mirrored test would add noise without improving coverage.

### RFC conformance tests

RFC conformance tests are the executable evidence for [`docs/RFC-conformance.md`](RFC-conformance.md). They live in `tests/indisoluble/a_healthy_dns/rfc_conformance/`.

- Use one `test_rfc_<number>.py` file per Level 1 RFC listed in the conformance document.
- Keep each applicable conformance behavior in the most specific RFC file; when one behavior supports several RFCs, cross-reference the primary test file in `docs/RFC-conformance.md` instead of duplicating broad test matrices.
- Use `support.py` and `conftest.py` in that package for shared DNS wire helpers, fake zone readers, real UDP fixtures, and common response assertions.
- RFC conformance tests may use real UDP sockets with pre-populated in-memory zone state, but must still avoid Docker, external services, backend containers, and live health-check targets.
- Module-focused tests outside `rfc_conformance/` cover implementation contracts that are not themselves the RFC conformance claim.

### Component integration tests

Component integration tests exercise a production component end to end over local real I/O, such as real UDP sockets, but with explicitly constructed in-memory publication state rather than the live health-check lifecycle.

- Test file location: the same directory as the corresponding unit tests, mirroring the source tree.
- Test file naming: `test_<scope>_integration.py`.
- No real health-check lifecycle; tests construct the intended record health state and pre-populate zone state through `DnsServerZoneUpdater.initialize_zone()`.
- No Docker, orchestrator, external service, or real backend dependency.
- Tests that verify dynamic A-record changes driven by TCP health checks belong in Docker end-to-end coverage.

### Docker end-to-end tests

Docker end-to-end tests validate the packaged application. They live in `.github/workflows/test-integration.yml` and use an isolated Docker network with a real nginx backend.

This workflow covers:

- Docker image buildability;
- entrypoint and container-command argument handling;
- hosted-zone and alias-zone answers in the packaged container;
- health-check-driven DNS state transitions over real container networking;
- real TCP health checks against a backend container; and
- `docker-compose.example.yml` syntax.

Use this level when behavior requires the built image, Docker networking, live TCP health checks, or Compose validation. These checks are not part of a local `pytest` run.

The Docker workflow exercises the production container contract reused by ECS Anywhere, but it does not reproduce the AWS control plane, ECS agent, or external-VM networking.

## Executable evidence map

Documentation remains the normative owner of product requirements and protocol scope; these tests are the corresponding executable evidence.

| Contract | Primary executable evidence |
|---|---|
| Wire semantics, negative answers, `ANY`, malformed input, and UDP behavior | `tests/indisoluble/a_healthy_dns/rfc_conformance/` |
| Static A-record publication | `tests/indisoluble/a_healthy_dns/test_dns_server_zone_updater.py` |
| Health transitions and publication/removal | `tests/indisoluble/a_healthy_dns/records/test_a_healthy_ip.py`; updater tests; Docker integration workflow |
| Atomic zone replacement and transaction ownership | `tests/indisoluble/a_healthy_dns/test_dns_server_zone_updater.py` and `test_dnspython_transaction.py` |
| Hosted and alias-zone behavior | zone-updater tests, RFC integration fixtures, and Docker integration workflow |
| DNSSEC key loading, artifacts, signing, and timing | `test_dns_server_config_factory.py`, `test_dns_server_zone_updater.py`, `records/test_dnssec.py`, and `records/test_time.py` |
| CLI parsing and startup validation | `tests/indisoluble/a_healthy_dns/test_main.py` and `test_dns_server_config_factory.py` |
| Docker packaging and live networking | `.github/workflows/test-integration.yml` |

The [RFC conformance matrix](RFC-conformance.md#6-test-coverage-mapping) maps individual protocol claims to their primary test files. The [workflow reference](workflow.md#ci-workflows) defines how the Python, Docker, and version checks become the CI gate.

## Manual validation boundaries

Manual `dig`, container-log, packet-path, and deployment checks complement automation; they do not replace the Python or Docker suites. Public delegation, upstream firewalls, runtime-specific privileged-port behavior, ECS Anywhere task placement and external-VM networking, multi-node convergence, and resolver-side DNSSEC validation depend on an operator environment and are not reproduced by the repository's local unit/component tests. The repository has no live AWS or ECS CI environment. Use [Docker deployment](docker.md) for deployment success criteria and [Troubleshooting](troubleshooting.md) for evidence collection.

## Tests as documentation

Automated tests are part of the repository's executable documentation. They must verify behavior and make the expected contract clear through their name, setup, action, and assertions.

- Prefer test names that state the behavior or contract being protected, not the implementation step being exercised.
- Structure unit tests around a clear Given/When/Then flow: set up the relevant state, execute one public behavior, and assert observable results. Literal Given/When/Then comments are optional; use them only when they improve readability.
- Assert public behavior and boundary effects: return values, raised exceptions, DNS response codes, DNS response sections and flags, log messages, or calls to injected dependencies when that dependency is the boundary under test.
- Keep fixtures and helper functions descriptive enough that the test body can be read as the behavior contract.
- For regression coverage, name the contract being preserved rather than the bug mechanism or internal implementation detail.

## Test maintainability

Test code is production code for the repository quality gate. Keep it organized, explicit, and reviewable with the same discipline as runtime code.

- Group tests by behavior or responsibility using pytest-compatible classes when a module has several distinct concerns.
- Prefer class names that describe the purpose under test, such as `TestInitializationValidation`, `TestUpdateRefresh`, or `TestRejectedQueries`.
- Keep shared setup in fixtures or small helper functions when it removes meaningful repetition.
- Keep helper functions local to the test module unless several modules need the same behavior.
- Avoid adding edge cases as an unstructured list of top-level tests. Put the new case in the behavior group it belongs to, or create a new group when the behavior is distinct.
- Do not introduce broad abstractions in tests just to reduce a few lines of setup. Readability at the assertion site matters more than minimizing line count.

## Parametrized tests

Use parametrization when the same behavior should hold for several inputs. Do not use parametrization when separate test names would make materially different behavior easier to understand.

Default rules:

- Use plain parameter values by default.
- Treat `ids` as reporting-only labels. They must not carry behavior, expectations, or hidden test meaning.
- Omit `ids` when pytest's generated case name is already clear from the raw parameter values.
- Use `ids=[...]` only when failure output would otherwise be noisy, opaque, unstable, or less meaningful than the scenario name.
- Do not use `pytest.param(...)` just to attach IDs to ordinary cases.
- Use `pytest.param(...)` only when an individual case needs per-case metadata, such as `marks=pytest.mark.xfail`, `marks=pytest.mark.skip`, or another case-specific pytest option.

Good reasons to use `ids` include:

- long JSON strings or DNS wire payloads
- lambdas, function objects, or generated objects whose `repr` does not explain the case
- dense multi-field matrices where the business scenario is clearer than the raw tuple
- booleans or integers whose domain meaning is not obvious from the test name

Do not add `ids` only to restate simple values such as `None`, `False`, `0`, short strings, IP address strings, or small tuples that pytest already renders clearly.

When every case needs a readable scenario name, prefer `ids=[...]` on `@pytest.mark.parametrize` instead of wrapping every case in `pytest.param(..., id=...)`.
