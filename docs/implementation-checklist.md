# Implementation checklist

Research snapshot: 2026-08-04.

This is the working checklist for the first implementation agent. Keep the boxes honest: a feature is not complete until its contract, failure behavior, and tests are covered.

## Repository foundation

- [x] Initialize a local Git repository on a semantic default branch.
- [x] Keep the initial repository documentation-only.
- [x] Add a project-level implementation handoff file.
- [x] Add a disposable-research pattern to the ignore file.
- [x] Choose implementation language and record the decision.
- [ ] Add formatting and linting commands.
- [x] Add a reproducible build or package command.
- [ ] Decide whether the first distribution is a standalone binary, a gh extension, or both.

## Contract and domain model

- [x] Define a versioned result envelope.
- [x] Define repository, parent, source/root, network, branch, ref, comparison, file, patch, warning, and error shapes.
- [x] Define null/deferred/unavailable/truncated semantics.
- [x] Define status values: equal, ahead, behind, diverged, unrelated, unavailable, and truncated where applicable.
- [ ] Define automatic fork-only and missing-in-fork comparison classifications.
- [x] Require exact SHAs wherever the provider supplies them.
- [x] Include source URLs and observed timestamps.
- [x] Include request policy, depth, partial state, and warning codes.
- [x] Add schema fixtures and a compatibility policy for future schema versions.

## Input and authentication

- [x] Parse owner/name safely.
- [x] Parse HTTPS and SSH GitHub URLs.
- [ ] Resolve a local Git remote without assuming only one URL form.
- [ ] Support GitHub Enterprise host metadata in the provider boundary.
- [x] Prefer gh auth token when available.
- [x] Support an explicit token environment variable.
- [ ] Define secure config-file permissions if tokens can be persisted.
- [ ] Never put tokens in logs, URLs, cache keys, or JSON.
- [ ] Return a useful anonymous-rate-limit warning rather than requiring a token unnecessarily.

## Network discovery

- [x] Fetch repository metadata.
- [x] Resolve default branch and exact default SHA.
- [x] Preserve addressed repo, parent, and source/root identities.
- [x] Implement paginated fork listing.
- [x] Deduplicate repositories by immutable ID or canonical slug.
- [x] Implement direct mode.
- [ ] Implement depth-limited mode.
- [x] Implement recursive network mode with cycle protection.
- [x] Record whether the network is complete, partial, or policy-limited.
- [x] Preserve direct parent edges rather than flattening all nodes to the root.
- [ ] Add archived, empty, disabled, private, renamed, and inaccessible fixtures.
- [x] Add a repository limit before enabling recursive scans.

## Branch inventory

- [x] Implement paginated branch listing.
- [x] Store branch name, head SHA, protected state, and URL.
- [x] Mark the default branch explicitly.
- [x] Mark capped branch inventories as partial without losing the default SHA.
- [x] Handle branch names with slashes and URL encoding.
- [x] Support selected-repository inventory.
- [x] Support network-wide inventory with bounded concurrency.
- [ ] Represent branch deletion/race conditions.
- [ ] Distinguish matching, fork-only, and missing-in-fork branches.
- [ ] Do not use default-branch activity as a hard filter for branch-only work.

## Comparison engine

- [x] Implement one explicit base/head pair first.
- [x] Use three-dot/merge-base semantics by default through GitHub compare.
- [ ] Preserve two-dot semantics as an explicit option if supported.
- [x] Store base repository/ref/SHA.
- [x] Store head repository/ref/SHA.
- [x] Store merge-base SHA when available.
- [x] Store ahead_by and behind_by with tests that catch swapped labels.
- [x] Derive status from the graph result without conflating it with file size.
- [ ] Detect no common ancestor.
- [x] Compare default branches across forks.
- [x] Compare explicit matching or non-matching branches.
- [x] Never silently substitute a default branch for an absent same-name branch.
- [x] Add compare URL generation.
- [ ] Add compare pagination/commit-limit warnings.
- [ ] Add request cancellation and per-comparison timeouts.

## Deep diff and inspection

- [x] Add commit-summary depth.
- [x] Add changed-file metadata depth.
- [x] Add additions/deletions and file statuses.
- [x] Add bounded patch retrieval through selected file/commit requests.
- [x] Distinguish provider-omitted patches from output-truncated patches.
- [x] Add path filtering before patch retrieval.
- [ ] Add selected old/new blob content retrieval.
- [ ] Add line-level diff rendering.
- [ ] Handle added, modified, deleted, renamed, copied, binary, LFS, and submodule files.
- [x] Represent truncated file lists and patches.
- [ ] Provide file and commit URLs.
- [x] Keep full patches out of the default scan.
- [ ] Add a result ID or reproducible explicit ref form for inspect follow-up.

## Search and prior-art relevance

- [ ] Define path, symbol, string, and diff search scopes.
- [ ] Search selected refs before considering a broad network search.
- [ ] Add a local Git adapter only for selected repositories/refs.
- [ ] Bound local clone size, history depth, paths, and output.
- [ ] Use git log -L, pickaxe, range-diff, and patch-id behind explicit capabilities.
- [ ] Add optional external search adapter support without making it authoritative.
- [ ] Distinguish exact fork provenance from content similarity.
- [ ] Cluster equivalent patches only with method and confidence.
- [ ] Return raw ranking signals with any derived ranking.
- [ ] Preserve branch-only matches.

## Cache and rate-limit behavior

- [ ] Define cache keys using repository IDs and exact SHAs.
- [ ] Use separate freshness for mutable metadata and immutable comparisons.
- [ ] Store cache age and source timestamp.
- [ ] Add ETag/conditional request support where possible.
- [ ] Bound in-flight requests.
- [ ] Honor rate-limit headers and Retry-After.
- [ ] Back off transient errors.
- [ ] Stop optional depth when the budget is exhausted.
- [ ] Persist partial results only when they are clearly marked partial.
- [ ] Add cache clear and refresh controls.
- [ ] Confirm credentials cannot enter the cache.

## Agent-facing behavior

- [x] Make JSON a first-class output mode.
- [ ] Add JSONL for large scans if needed.
- [ ] Keep terminal output derived from the same domain model.
- [x] Emit stable warning codes.
- [x] Include next actions for unavailable or deferred data.
- [x] Show the requested depth and partial-result state.
- [ ] Show request counts, cache hits, skipped work, and truncation.
- [ ] Avoid an opaque relevance score as the only result.
- [ ] Document one worked agent workflow from scan to patch.

## Testing

- [x] Unit-test input normalization.
- [x] Unit-test pagination and page termination.
- [x] Unit-test fork graph deduplication and cycle protection.
- [ ] Unit-test branch matching policies.
- [ ] Unit-test equal, ahead, behind, diverged, and unrelated histories.
- [x] Unit-test exact ahead/behind field mapping.
- [x] Unit-test unavailable comparisons, exact repository caps, and capped branch inventories.
- [ ] Unit-test two-dot versus three-dot labels.
- [x] Unit-test changed-file and patch truncation.
- [ ] Unit-test branch names requiring encoding.
- [ ] Unit-test rate-limit, 401, 403, 404, 409, 202, and 5xx mapping.
- [ ] Unit-test partial-result serialization.
- [ ] Add provider fixtures for pagination and response-shape drift.
- [ ] Add integration tests against a small public repository only when they are opt-in and rate-limit safe.
- [ ] Test cancellation and bounded concurrency.
- [ ] Test output-size limits and untrusted text rendering.

## Security and operations

- [x] Keep all MVP operations read-only.
- [ ] Do not execute repository code or hooks.
- [ ] Sanitize terminal/UI output.
- [ ] Set patch, file, and aggregate output limits.
- [ ] Document token scope and retention.
- [ ] Document cache location and deletion.
- [ ] Add diagnostics that omit secrets.
- [ ] Add user-agent identification if required by the provider.
- [ ] Make external search and undocumented endpoint adapters opt-in.
- [ ] Add a support matrix for GitHub.com versus Enterprise Server.

## Documentation and release

- [x] Document the north star and non-goals.
- [x] Document existing comparable solutions and their tradeoffs.
- [x] Document explicit comparison semantics.
- [x] Document the staged roadmap.
- [x] Provide this checklist for fresh implementation context.
- [x] Add CLI help examples after commands exist.
- [x] Add a schema reference after the model stabilizes.
- [ ] Add an architecture decision record for major provider/cache changes.
- [ ] Add a threat model and token-handling guide.
- [ ] Add installation and upgrade instructions.
- [ ] Add a changelog policy.
- [ ] Confirm no remote, release, or GitHub write is created without explicit user direction.
