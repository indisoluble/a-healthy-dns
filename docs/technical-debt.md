# Technical Debt

This document records current, accepted internal-quality deficiencies or compromises that increase future cost, risk, or change difficulty.

It does not track feature requests, project non-goals, ordinary defects, unselected alternatives, resolved history, or speculative improvements.

## Entry lifecycle

- Add an entry only when the compromise is explicitly accepted or already exists and is confirmed by repository evidence.
- Update an entry when its scope, mitigation, or evidence changes.
- Remove an entry when the debt is resolved.
- Do not preserve resolved entries as history; Git owns the history.

## TD-001: Multi-architecture image verification occurs after publication

**Status:** Accepted

**Area:** Release / testing

**Evidence:** Confirmed by [`.github/workflows/test-integration.yml`](../.github/workflows/test-integration.yml), which builds and runs one native image before release; [`.github/workflows/release-docker.yml`](../.github/workflows/release-docker.yml), which directly builds and pushes `linux/amd64` and `linux/arm64`; and [release verification](release.md#release-verification), which requires both platforms and a published-image smoke test to be checked after automation completes.

**Current compromise:** Platform coverage and the final registry artifact are manually verified only after the version-specific image and GitHub release have been published.

**Impact:** A platform-specific build, manifest, or runtime problem can be detected only after publication; the documented immutable-artifact rule then requires correction through a new version rather than replacement of the affected version tag.

**Current mitigation:** Native Docker integration runs before release, post-publication verification checks both platforms and a focused container query, and rollback uses the last verified version-specific tag or digest.

**Remediation direction:** Add automated same-SHA validation of both target platforms and the candidate manifest/runtime before promoting immutable version and `latest` tags as the release artifacts.

**Retirement evidence:** Automated release evidence verifies both published target platforms and a representative container query for the exact candidate image before immutable release promotion; manual verification is no longer the first check of those properties.

## TD-002: Compatibility policy is undefined

**Status:** Accepted

**Area:** Compatibility / release

**Evidence:** Confirmed by [Compatibility and migration](release.md#compatibility-and-migration), which states that no formal compatibility policy is currently defined and provides only per-change communication steps.

**Current compromise:** The repository has no canonical definition of its compatibility surface, breaking-change criteria, deprecation expectations, migration obligations, or version-signaling rules.

**Impact:** Changes to existing behavior or configuration require case-by-case judgment, increasing review ambiguity and future migration risk for maintainers and operators.

**Current mitigation:** Breaking changes must be called out in commit messages and pull-request descriptions, included in generated release notes, and synchronized with affected canonical documentation.

**Remediation direction:** Define the supported compatibility surfaces and the rules for breaking changes, migration guidance, deprecation, and version signaling in the release policy.

**Retirement evidence:** The release document contains an enforceable compatibility and migration policy that replaces the statement that no formal policy exists and provides objective review criteria for compatibility-affecting changes.
