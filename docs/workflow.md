# Workflow

Development, CI, and documentation workflow for **A Healthy DNS**.

This document is the canonical home for repository change validation, CI gates, documentation synchronization, and review readiness. Versioning and publication rules live in [Release](release.md); local test commands live in [Testing](testing.md); implementation references are indexed in the [documentation index](table-of-contents.md#implementation-references).

## Local development validation

Choose checks according to the affected boundary:

| Change | Minimum relevant validation |
|---|---|
| Python behavior | Full `pytest` run with the configured coverage reports |
| DNS protocol behavior | Full Python suite plus the affected RFC-conformance cases |
| Dockerfile, Compose, entrypoint, or live health networking | Docker image build and the integration workflow behavior |
| CLI or configuration | Parser/configuration tests plus a focused `--help` or startup check where useful |
| Documentation | Relative links and anchors, stale paths, UTF-8, final newlines, trailing whitespace, examples, and semantic ownership |
| Packaging or version | Package metadata/build checks and the version workflow |

The commands and test categories are defined in [Testing](testing.md). A change is ready for review only when affected documentation is synchronized, relevant checks have run, and any unavailable or failed check is reported.

## CI workflows

All workflows target the `master` branch.

The validation workflows `test python code`, `test integration`, and `test version` run on both pushes to `master` and pull requests targeting `master`. The remaining workflows are post-merge `workflow_run` chains on `master`: `validate tests` waits for the three validation workflows, `release version` runs only after successful validation, and `release docker` runs only after a successful GitHub release.

| Workflow | File | Trigger | Purpose |
|---|---|---|---|
| `test python code` | `test-py-code.yml` | push/PR -> master | Runs pytest with coverage, uploads to Codecov |
| `test integration` | `test-integration.yml` | push/PR -> master | Builds Docker image; runs end-to-end tests for alias zones, health-check-driven DNS state transitions, real container networking, and Compose syntax |
| `test version` | `test-version.yml` | push/PR -> master | Verifies version in `pyproject.toml` was increased |
| `validate tests` | `validate-tests.yml` | `workflow_run` on any of the three above | Gate: all three must pass for the same commit |
| `release version` | `release-version.yml` | after `validate tests` succeeds | Creates git tag and GitHub release from `pyproject.toml` version |
| `release docker` | `release-docker.yml` | after `release version` succeeds | Pushes `latest` and version-tagged Docker images for `linux/amd64` and `linux/arm64`, then updates the Docker Hub description from `README.md` |
| `security scan` | `security-scan.yml` | push -> master | Trivy vulnerability scan on Docker image, uploads SARIF to GitHub Security tab |

Gate rules:

- Do not merge or push a commit to `master` unless the required three gate workflows have passed for that commit or PR.
- Workflow names, triggers, workflow dependencies, and release-chain side effects are part of the automation contract. If you change a workflow's `name:`, trigger model, `workflow_run` dependency, release output, published artifact, or required secret, update every dependent workflow plus [`docs/testing.md`](testing.md), [`docs/release.md`](release.md), and this document as applicable.
- `security scan` is important, but it is not part of the three-workflow `validate tests` gate. The release chain depends on `test python code`, `test integration`, and `test version` only.

## `validate tests` trigger model

GitHub Actions `workflow_run` fires each time any one of the listed upstream workflows completes, not once after all three are done. This means `validate tests` may run before the other two upstream workflows have finished.

Early runs that fail because a sibling workflow has not completed yet are expected and are not the final picture. The meaningful result is the run that executes after all three required workflows for the same commit SHA have completed. The intended policy remains: all three required workflows must pass for the same commit.

## Documentation synchronization

- Use the [documentation index](table-of-contents.md) to identify the canonical owner before editing documentation.
- Update canonical documentation in the same change as any behavior, interface, architecture, configuration, operations, workflow, or constraint change.
- Update direct summaries and cross-references when the canonical owner changes; do not create a second detailed owner.
- Keep `README.md` concise and entry-point oriented, with long-form material under `docs/`.
- Avoid exact source line numbers in long-lived documentation; prefer module, class, function, and test references that survive ordinary code movement.
- Validate links, heading anchors, commands, and semantic coverage after moving or renaming documentation.

## Review readiness

Before requesting review:

1. Confirm the change is behaviorally complete and limited to its documented scope.
2. Run the relevant local validation and record exact failures or omissions.
3. Synchronize code, tests, configuration, and canonical documentation affected by the change.
4. Check the diff for unrelated formatting, generated files, dependency changes, or accidental secret material.
5. Explain the decision basis, affected paths, validation, compatibility impact, and only actual unresolved items.

Branch and pull-request conventions beyond the `master` CI target are not defined by repository policy. Do not infer them from one historical branch or pull request.
