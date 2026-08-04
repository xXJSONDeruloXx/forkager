# Roadmap

Research snapshot: 2026-08-04.

The roadmap is ordered around a useful agent loop, not around a particular programming language or UI. Each phase has an exit condition so implementation does not drift into an attractive but shallow fork dashboard.

## Phase 0 — research and contract

Status: complete.

Deliverables:

- repository initialized locally;
- north-star problem and scope written;
- existing solutions inspected from source where possible;
- API and Git techniques recorded with pros and cons;
- output and comparison semantics proposed;
- implementation checklist created.

Exit condition:

- a fresh implementation agent can explain the product gap, choose an MVP architecture, and write a first fixture without redoing the discovery research.

## Phase 1 — provider foundation and scan MVP

Goal: make a cheap, read-only scan useful.

Status: initial slice implemented.

The current implementation provides repository input normalization, GitHub REST access, token discovery, paginated fork discovery, direct and recursive network modes, bounded concurrent default comparisons, exact ref SHA fallback, bounded branch inventory, explicit unavailable/truncated states, structured JSON, text output, warnings, and a repo-local launcher. It still needs broader provider fixtures, persistent caching, and production packaging.

Deliverables:

- project language/runtime and dependency policy;
- GitHub host and repository-input parser;
- token resolution with safe logging;
- repository metadata adapter;
- paginated fork discovery;
- direct, depth-limited, and recursive network policies;
- source/root/parent normalization;
- bounded concurrency and rate-limit handling;
- versioned JSON envelope;
- human-readable summary derived from the same result model.

Recommended first command:

~~~text
forkager scan owner/repo --format json
~~~

The first scan may compare only default branches if it returns exact SHAs, status, ahead/behind counts, URLs, and explicit deferred fields.

Exit condition:

- scanning a fixture repository returns all expected paginated fork records;
- a fork input retains its own identity while exposing parent/source metadata;
- no fork is cloned;
- the JSON output is stable enough for jq or an agent to consume;
- all partial/error states are represented without false “in sync” results.

## Phase 2 — branch inventory and branch matrix

Goal: expose the work hidden outside default branches.

Status: branch inventory and explicit cross-repository comparison implemented; automatic branch-matrix planning remains.

The current implementation can list branches for a selected repository or for scan results, apply an explicit branch cap without hiding partial state, and compare any two explicit repository refs. It does not yet enumerate matching/fork-only branches across every discovered repository automatically.

Deliverables:

- paginated branch inventory;
- exact branch head SHA and last-commit metadata;
- selected-repository and whole-network branch modes;
- matching-branch detection across base/head repositories;
- fork-only and missing-in-fork classifications;
- explicit comparison policy flags;
- concurrency budget that prioritizes selected repositories;
- branch result pagination/streaming for large networks.

Recommended commands:

~~~text
forkager branches owner/repo --network network-id --format json
forkager compare owner/repo:main other/repo:feature/auth --format json
~~~

Exit condition:

- an agent can discover a useful non-default branch without opening GitHub;
- same-name branches are compared only when both exist;
- missing and fork-only branches are never silently substituted;
- branch inventory exposes enough SHA data to make a later comparison cacheable.

## Phase 3 — lazy graph and code detail

Goal: let an agent go from a promising relationship to the actual change.

Status: changed-file comparison, commit inspection, bounded patch output, and provider-omitted patch states implemented; line-level refinement remains.

The current implementation can request changed-file metadata/patches and inspect a selected commit with an optional path filter. Patch output has an explicit aggregate byte budget and labels incomplete patches. It does not yet render file content or line ranges independently.

Deliverables:

- compare commit summaries;
- changed-file metadata;
- additions/deletions and file status;
- bounded patch retrieval;
- selected file content and line diff;
- rename/copy/binary/LFS/submodule handling;
- compare URLs and file URLs;
- truncation and response-limit warnings;
- inspect command that follows a result ID or explicit base/head refs.

Recommended commands:

~~~text
forkager compare owner/repo:main other/repo:feature/auth --files
forkager inspect comparison-id --path src/auth --patch
~~~

Exit condition:

- an agent can answer “which files changed?” and “show me the relevant patch” without a clone;
- patches are bounded and labeled when incomplete;
- exact source refs and URLs remain attached to every detail object.

## Phase 4 — relevance, search, and prior-art clustering

Goal: reduce noise and identify conceptually related work.

Deliverables:

- path, symbol, string, and diff filters;
- local Git adapter for selected repositories;
- optional Sourcegraph or other search adapter;
- unmerged-commit views;
- patch-id/range-diff equivalence signals;
- modified-path and activity summaries;
- transparent ranking with raw signal breakdown;
- JSONL streaming for large results.

Recommended commands:

~~~text
forkager search "authentication timeout" --network network-id --diff --format jsonl
forkager inspect comparison-id --function "authenticate" --local
~~~

Exit condition:

- an agent can search a question-shaped scope and receive candidate diffs with provenance;
- equivalent changes are clustered only as an explicit inference;
- the tool never claims semantic equivalence from commit count alone.

## Phase 5 — scale, persistence, and operational polish

Goal: make repeated exploration fast and safe on large networks.

Deliverables:

- persistent cache with schema/version migration;
- ETag and conditional request support;
- immutable SHA-pair cache reuse;
- resumable scans;
- request budget and cost preview;
- configurable concurrency and backoff;
- cancellation and partial-result persistence;
- metrics for requests, cache hits, skipped work, and truncation;
- GitHub Enterprise host support;
- packaging as a standalone binary and/or gh extension.

Exit condition:

- a repeated scan does not redo unchanged work;
- a user can set explicit limits and understand what was skipped;
- a rate-limit event produces a useful partial handoff rather than a blank failure;
- cache data never contains credentials.

## Phase 6 — detached-copy and multi-provider research

Goal: extend prior-art discovery beyond GitHub’s explicit fork graph only after the GitHub contract is strong.

Possible work:

- tree/blob similarity for detached copies;
- commit provenance and fork recovery heuristics;
- similarity search across rebranded repositories;
- GitLab/Bitbucket providers;
- external code-search integration;
- repository snapshots or local archive ingestion.

This phase is intentionally later. The 2026 research literature on cross-forge fork provenance suggests the problem is real, but solving it before explicit GitHub fork semantics would multiply uncertainty.

## Delivery gates

Do not advance a phase merely because the command runs. Advance when:

- the output contract is tested;
- the main cost/limit is visible;
- partial failures remain useful;
- the phase strengthens the north-star journey;
- the docs record any changed semantics.

## Decisions to revisit deliberately

- implementation language and binary distribution;
- GraphQL versus REST request mix;
- direct versus recursive network as the default;
- whether scan includes branch inventory by default;
- local Git adapter packaging;
- persistent cache format;
- ranking defaults;
- optional undocumented GitHub network endpoint adapter;
- CLI name and eventual GitHub CLI extension name.
