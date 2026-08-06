# Release

Versioning, changelog, release publication, artifact publication, and compatibility rules for **A Healthy DNS**.

This document is the canonical home for version policy, release steps, and published artifact rules. CI validation gates and documentation update workflow live in [`docs/workflow.md`](workflow.md).

## Versioning

The single source of truth for the package version is the `version` field in `pyproject.toml`.

Rules:

- Every merge result on `master` must increase the version relative to its first parent.
- Version checks are enforced by `.github/workflows/test-version.yml`, which compares the current `pyproject.toml` version against `HEAD~1` using `packaging.version`.
- Use PEP 440 version strings, for example `0.1.39`.
- The release version must not already exist as either a git tag or a GitHub release. The `release version` workflow fails when `v<version>` already exists.
- Do not create git tags or GitHub releases manually; the `release version` CI workflow handles this automatically after all required checks pass on `master`.

## Publication prerequisites

Release publication requires:

- GitHub Actions `contents: write` permission for the `release version` workflow so it can create the annotated git tag and GitHub release.
- `DOCKER_HUB_USERNAME` set to the Docker Hub namespace that owns the public image. For the intended public artifact, this must publish `indisoluble/a-healthy-dns`.
- `DOCKER_HUB_ACCESS_TOKEN` with permission to push images and update the Docker Hub repository description.

## Release publication

Releases are fully automated. No manual tagging or Docker Hub pushes are required.

Steps triggered on every merge to `master`:

1. Before merging, update `version` in `pyproject.toml` to a new PEP 440 value higher than the current version on `master`.
2. Merge to `master`.
3. CI runs `test python code`, `test integration`, and `test version` in parallel.
4. If all three pass, `validate tests` succeeds.
5. `release version` creates the git tag and GitHub release.
6. `release docker` pushes both `latest` and version-tagged Docker images for `linux/amd64` and `linux/arm64`, then updates the Docker Hub description from `README.md`.

## Artifacts

Each release produces two artifacts:

| Artifact | Location | Tag convention |
|---|---|---|
| GitHub release | GitHub Releases page | `v<version>` from `pyproject.toml` |
| Docker image | `indisoluble/a-healthy-dns` on Docker Hub, published through `DOCKER_HUB_USERNAME` | `latest` and version from `pyproject.toml` |

Release notes are generated automatically from the commit and PR history by the `release version` workflow.

## Changelog

The GitHub Releases page is the canonical changelog. Each release entry corresponds to one version increment merged to `master`.

## Release verification

After automation completes, verify all of the following against the same version and commit:

- the `validate tests` run passed after all three required validation workflows completed;
- the annotated `v<version>` tag and GitHub release exist;
- generated release notes describe the intended change;
- Docker Hub contains both `latest` and the version-specific tag for the published version;
- the published image supports both `linux/amd64` and `linux/arm64`; and
- a focused container smoke test can start the image and resolve the configured zone as described in [Docker deployment](docker.md#health-and-log-verification).

The accepted post-publication platform-verification constraint is tracked in [TD-001](technical-debt.md#td-001-multi-architecture-image-verification-occurs-after-publication).

If validation fails before publication, correct the cause and let the workflow chain run for the corrected commit. If artifact delivery fails after a sound tag and release were created, diagnose and rerun the failed publication workflow against that same release. Do not move an existing git tag, retarget a GitHub release, or replace a version-specific Docker tag with different application content: a content correction requires a higher version in `pyproject.toml` and a new automated release. Deployment rollback should use the last verified version-specific tag and, where the platform supports it, its recorded digest.

## Compatibility and migration

No formal compatibility policy is defined yet. This accepted future-change constraint is tracked in [TD-002](technical-debt.md#td-002-compatibility-policy-is-undefined). When a change breaks existing configuration or behavior:

- Note the breaking change in the commit message.
- Note it in the PR description so it appears in the auto-generated release notes.
- Use [`docs/table-of-contents.md`](table-of-contents.md) to identify affected canonical owners.
- Update affected documentation in the same change. Depending on the break, this may include [`docs/requirements.md`](requirements.md), [`docs/architecture.md`](architecture.md), [`docs/RFC-conformance.md`](RFC-conformance.md), [`docs/configuration-reference.md`](configuration-reference.md), [`docs/docker.md`](docker.md), [`docs/troubleshooting.md`](troubleshooting.md), or project scope documents.
