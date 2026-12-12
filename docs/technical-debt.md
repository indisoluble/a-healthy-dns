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

**Area:** Release, security, and testing

**Evidence.** The integration workflow tests a native build. The security workflow builds and scans a separate native image on pushes to `master` and runs `aquasecurity/trivy-action@master`. The Docker release workflow independently builds and publishes `linux/amd64` and `linux/arm64`. [Integration workflow](../.github/workflows/test-integration.yml) · [Security workflow](../.github/workflows/security-scan.yml) · [Docker release workflow](../.github/workflows/release-docker.yml)

**Current compromise.** Docker publication can proceed without vulnerability scan results for the exact platform digests it publishes. Platform coverage and a smoke test of the published image are checked manually after publication. [Release verification](release.md#release-verification)

**Impact.** Separate builds can resolve different dependency versions from the same commit. A package vulnerability or runtime problem specific to one release image can therefore reach Docker Hub even if the separate scan succeeds. The push-only trigger leaves newly disclosed CVEs unreported by this workflow until the next scan. The mutable Trivy ref also allows upstream code changes between runs. Correcting published content requires a new version under the immutable-artifact rule.

**Current mitigation.** Native Docker integration runs before release. The separate Trivy scan reports findings to GitHub Security. Post-publication verification checks both platforms and runs a focused container query. Rollback uses the last verified version-specific tag or digest.

**Remediation direction.** Scan and smoke-test both candidate platform digests before assigning the version and `latest` tags. Pin the scanner action to a reviewed commit and periodically rescan published images.

**Retirement evidence.** Both Docker tags resolve to the index whose platform digests passed the required vulnerability scans and a representative DNS query. Published digests have recurring scan results from a scanner action pinned to a reviewed commit.

## TD-002: Compatibility policy is undefined

**Status:** Accepted

**Area:** Compatibility / release

**Evidence:** Confirmed by [Compatibility and migration](release.md#compatibility-and-migration), which states that no formal compatibility policy is currently defined and provides only per-change communication steps.

**Current compromise:** The repository has no canonical definition of its compatibility surface, breaking-change criteria, deprecation expectations, migration obligations, or version-signaling rules.

**Impact:** Changes to existing behavior or configuration require case-by-case judgment, increasing review ambiguity and future migration risk for maintainers and operators.

**Current mitigation:** Breaking changes must be called out in commit messages and pull-request descriptions, included in generated release notes, and synchronized with affected canonical documentation.

**Remediation direction:** Define the supported compatibility surfaces and the rules for breaking changes, migration guidance, deprecation, and version signaling in the release policy.

**Retirement evidence:** The release document contains an enforceable compatibility and migration policy that replaces the statement that no formal policy exists and provides objective review criteria for compatibility-affecting changes.

## TD-003: Missing DNS owner lookups can scan the active zone

**Status:** Accepted

**Area:** DNS query performance and availability

**Evidence.** When an in-zone lookup misses, the handler checks for descendants to distinguish an empty non-terminal from a nonexistent name. If the name has no descendants, the check visits every published owner. [Owner classification](implementation/zone-update-and-query-processing.md#origin-and-owner-classification)

**Impact.** The work for these queries grows with the number of published owners. The single UDP serving thread does the scan, so repeated misses can delay other queries, particularly for larger zones. Source inspection established this behavior. The traffic and zone sizes that would cause noticeable degradation have not been measured. [Concurrency and active-zone ownership](architecture.md#concurrency-and-active-zone-ownership)
