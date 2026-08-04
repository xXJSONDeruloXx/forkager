# Architecture notes

Research snapshot: 2026-08-04.

This document translates the research into an implementation shape. It is a decision guide, not a promise that every detail is final.

## Current MVP decision

The first executable slice uses Python 3.9+ with the standard library for the provider, service layer, CLI, and tests. Setuptools metadata provides an editable/installable package, while `bin/forkager` keeps a checkout runnable before installation. This keeps the dependency and audit surface small while preserving straightforward HTTP, concurrency, JSON, and future `git` subprocess integration. A standalone binary or `gh` extension remains a later distribution decision; the current code is intentionally a portable Python CLI.

## Guiding architecture

The system should be a layered read-only pipeline:

~~~text
input
  ↓
identity normalization
  ↓
network discovery ──→ repository metadata
  ↓
branch inventory ───→ refs and exact SHAs
  ↓
comparison planner ─→ bounded compare requests
  ↓
lazy detail ────────→ commits, files, patches, content, line history
  ↓
stable JSON / terminal views / agent handoff
~~~

Each arrow is an explicit boundary. The scan command should not accidentally invoke every deep inspection feature.

## Proposed command surface

The names are provisional, but the separation is important:

~~~text
forkager scan OWNER/REPO [options]
forkager branches OWNER/REPO [options]
forkager compare BASE REPO:HEAD [options]
forkager inspect COMPARISON-ID [options]
forkager search QUERY [scope options]
forkager cache [subcommand]
~~~

Suggested behavior:

- scan discovers repositories, default branches, cheap metadata, and default-branch relationships.
- branches inventories refs for selected repositories or the entire discovered network.
- compare performs one explicit comparison and can request commit/file/patch depth.
- inspect follows a previously emitted result without recomputing discovery.
- search searches selected refs or delegates to an external search adapter.
- cache reports or clears local read-through data without changing GitHub.

The first executable milestone may expose only scan and compare. The command boundaries should still be reflected in the internal interfaces.

## Provider boundary

Start with a GitHub provider interface, even if only one provider is implemented:

~~~text
Provider
  resolve_repository(input)
  get_repository(owner, name)
  list_forks(owner, name, cursor/page)
  list_branches(owner, name, page)
  compare(base, head, detail_level)
  get_commit(owner, name, sha)
  get_tree(owner, name, ref)
  get_blob(owner, name, sha)
  make_web_url(...)
~~~

This keeps GitHub-specific pagination, authentication, media types, and error mapping out of comparison semantics. A future GitLab or Bitbucket adapter can then decide which capabilities are genuinely available instead of pretending all providers have GitHub fork networks.

## Identity normalization

Accept:

- owner/name;
- HTTPS or SSH GitHub repository URLs;
- a local path whose Git remote points to GitHub.

Normalize into:

~~~text
{
  host,
  owner,
  name,
  canonical_slug,
  web_url,
  api_url,
  input_kind
}
~~~

Then request repository metadata. For a fork, preserve:

- the addressed repository;
- its direct parent, if available;
- its source/root, if available;
- whether the relationship is verified by GitHub or inferred.

Do not silently replace a fork input with its root. The input repository can itself contain unique branches and is often the object the agent cares about.

## Discovery plan

### Repository metadata

The first metadata request should resolve:

- repository ID and canonical full name;
- visibility, archived, disabled, and empty states;
- default branch name and default branch commit if available;
- fork flag, parent, source, and network identity fields where available;
- stars, forks, watchers, open issues, open pull requests, size, pushed-at, and created-at;
- permissions or access errors without exposing secrets.

### Fork enumeration

Use the official paginated forks endpoint for the addressed node. Add a recursive mode that follows discovered fork nodes and deduplicates by immutable repository ID or canonical slug. Keep these policies explicit:

- direct: only forks returned for the addressed repository;
- network: recursively follow fork relationships until exhausted;
- depth N: follow at most N edges;
- selected: only a supplied allowlist of repositories.

The scan result must state which policy ran and how many pages/nodes were observed. A partial network is not equivalent to a complete network.

The source/root fields from GitHub can help normalize a fork input, but they are not a reason to discard intermediate parent relationships. Parent edges explain how a change may have traveled.

### Branch inventory

Use the official paginated branches endpoint for each selected repository. Store, at minimum:

- branch name;
- head SHA;
- protected flag if available;
- commit URL and branch URL;
- last commit date/message/author when available;
- whether the branch is the repository default branch;
- discovery timestamp.

Do not assume main, master, or the fork’s default branch is the only useful ref. Do not enumerate every branch for every repository during the cheapest scan unless the user asks for it; branch inventory should be a selectable depth.

### No-clone baseline

The initial path must not clone repositories. If a low-cost SHA check is needed, git ls-remote can list remote refs without creating a working tree. This is optional and should not replace the official API when the API already supplies an exact SHA.

## Comparison semantics

### Canonical default-branch comparison

For an upstream repository U with default ref B and a fork F with default ref H:

~~~text
base = U:B
head = F:H
relation = cross-fork-default
comparison = three-dot / merge-base semantics
~~~

The compare result should retain:

- base repository, ref name, and SHA;
- head repository, ref name, and SHA;
- merge-base SHA;
- status;
- ahead_by and behind_by;
- commit count returned and whether more pages exist;
- changed-file count returned and whether files are truncated;
- additions/deletions if available;
- source URL and compare URL.

The implementation should prefer an exact default branch ref on both sides. Comparing upstream main to fork HEAD is a useful explicit fallback, but it must be labeled as fork-head rather than default-branch.

### Branch matrix comparison

For a selected branch name X:

~~~text
base = U:X
head = F:X
relation = cross-fork-matching-branch
~~~

Only create this pair if both refs exist. If the fork has X but upstream does not, classify it as fork-only/unmapped. If upstream has X but the fork does not, classify it as missing-in-fork. Never silently substitute a default branch for a missing same-name branch.

Offer explicit alternative policies later:

- fork-only versus the upstream default branch;
- fork-only versus the fork parent default branch;
- an explicitly supplied base ref;
- a local or detached snapshot.

Each policy needs a distinct relation label because the resulting numbers answer different questions.

### What ahead and behind mean

For base B, head H, and merge base M:

~~~text
ahead_by  = commits reachable from H but not B
behind_by = commits reachable from B but not H
~~~

These are commit-graph counts. They are not:

- lines added;
- lines removed;
- files changed;
- semantic usefulness;
- proof that a feature is absent from upstream.

Use a separate status field such as equal, ahead, behind, diverged, unrelated, unavailable, or truncated. A comparison with no shared ancestry must not be rendered as an ordinary diverged result without an explanatory warning.

### Two-dot and three-dot

The product should expose the distinction:

- three-dot compares each side to their merge base and is the default for “what did the head introduce relative to the base?”;
- two-dot compares the current trees directly and includes changes on both sides.

GitHub’s compare page and API are usually used for pull-request-like three-dot reasoning. A user who requests two-dot semantics should see that choice in JSON and terminal output.

### Equivalent or cherry-picked work

Two forks may contain the same conceptual fix under different commit SHAs. Later ranking/deduplication can use:

- Git patch-id for patch-equivalent commits;
- git range-diff for comparing commit series;
- normalized diff fingerprints;
- changed-path and symbol overlap;
- commit message and author metadata as weak signals only.

Never collapse exact Git identity and inferred equivalence into the same field. Emit an equivalence relation with a method and confidence.

## Depth model

The provider and output should make cost visible:

| Level | Purpose | Typical data | Default |
| --- | --- | --- | --- |
| 0 | identity | repository, parent/source, default ref, timestamps | scan |
| 1 | network triage | fork metadata and default-branch SHA | scan |
| 2 | branch visibility | branch names, heads, last commits | explicit |
| 3 | graph comparison | status, ahead/behind, merge base, commit summaries | scan for selected defaults |
| 4 | path comparison | changed files, status, additions, deletions | explicit or selected |
| 5 | code inspection | patches, file contents, selected line ranges | explicit |
| 6 | archaeology | function history, pickaxe, range-diff, clustering | local/search adapter |

The output should say which level was requested and which level was actually completed.

## GitHub request strategy

### Official requests for MVP

Use the documented APIs first:

1. repository metadata;
2. paginated forks;
3. paginated branches;
4. compare refs;
5. commit detail;
6. contents, trees, and blobs when a selected file needs inspection.

GraphQL is useful for combining fork metadata, cursors, and nested default-branch comparisons. REST is easier to reason about for branch pagination and compare detail. Start with the simplest provider implementation that can enforce the output contract; optimize request shape after fixtures and rate-limit measurements exist.

### Cross-fork compare

The compare endpoint supports refs in different repositories in the same GitHub fork network. Preserve the owner-qualified head form and URL-encode branch names safely. If GitHub rejects a comparison, return a typed unavailable result with the HTTP status and a retry/next-action hint.

### Patches and changed files

Request path-level metadata before downloading patches. Fetch a patch only when:

- the comparison is selected;
- the user supplies a path/filter;
- a size budget allows it;
- the response is known not to exceed the selected limit.

When the endpoint reports a truncated file list or patch, return the truncation flag and the aggregate stats separately. Never present the visible file list as complete without evidence.

For a selected file:

- use the compare/commit file patch when present;
- use tree/blob SHA comparison to identify changes when a patch is unavailable;
- retrieve old and new blob content only for bounded line-level rendering;
- classify binary, LFS, submodule, renamed, copied, and deleted files explicitly.

## Agent-facing output contract

The first schema should be versioned and stable. A representative scan shape:

~~~json
{
  "schema_version": "0.1",
  "request": {
    "input": "owner/repo",
    "mode": "network",
    "depth": "graph",
    "branch_policy": "default-and-matching"
  },
  "observed_at": "2026-08-04T00:00:00Z",
  "root": {
    "full_name": "owner/repo",
    "default_branch": "main",
    "default_sha": "abc123"
  },
  "repositories": [
    {
      "id": "R_...",
      "full_name": "other/repo",
      "relation": "direct-fork",
      "parent": "owner/repo",
      "default_branch": "main",
      "default_sha": "def456",
      "activity": {
        "pushed_at": "2026-07-01T00:00:00Z",
        "stars": 12,
        "archived": false
      },
      "comparisons": [
        {
          "relation": "cross-fork-default",
          "base": {
            "repository": "owner/repo",
            "ref": "main",
            "sha": "abc123"
          },
          "head": {
            "repository": "other/repo",
            "ref": "main",
            "sha": "def456"
          },
          "merge_base_sha": "abc000",
          "status": "diverged",
          "ahead_by": 4,
          "behind_by": 8,
          "files": {
            "state": "deferred"
          },
          "urls": {
            "repository": "https://github.com/other/repo",
            "compare": "https://github.com/owner/repo/compare/main...other:main"
          }
        }
      ]
    }
  ],
  "warnings": []
}
~~~

Important schema rules:

- exact ref SHAs are preferred over names alone;
- deferred, unavailable, empty, truncated, and failed are distinct states;
- warning objects should include a stable code, human detail, affected object, and suggested next action;
- fields that are not requested should be explicitly deferred rather than omitted when omission could be confused with “none”;
- URLs are evidence links, not the sole representation of a result;
- JSONL may be added for streaming large scans, with one envelope record followed by repository/comparison records.

## Caching and rate limits

### Cache keys

Use immutable inputs wherever possible:

- repository metadata: repository ID plus response version/ETag;
- branch inventory: repository ID plus observed timestamp/ETag;
- comparison: base repository ID, base SHA, head repository ID, head SHA, comparison semantics, and requested detail level;
- commit detail: repository ID plus commit SHA;
- tree/blob: repository ID plus tree/blob SHA;
- search: provider, query, repository/ref scope, and index version.

Do not key a comparison only by branch names. Branch names move.

### Freshness

Return cache age and source timestamp. A scan can use a short metadata TTL, while an immutable SHA-pair comparison can be cached much longer. A refresh flag should invalidate metadata without throwing away immutable detail unnecessarily.

Use ETags and conditional requests where the provider supports them. Cache failures briefly to avoid retry storms, but do not turn a transient failure into a long-lived empty result.

### Concurrency

Use a bounded scheduler rather than unbounded join_all-style fan-out. The scheduler should:

- cap in-flight requests;
- prioritize metadata and selected repositories;
- stop optional deep calls when the request budget is exhausted;
- honor rate-limit headers, Retry-After, and backoff;
- preserve partial results and per-item errors.

The output should report request counts and a reason when work was skipped.

### Authentication

Prefer the GitHub CLI token when available, then an explicit environment variable or secure config mechanism. Do not require a token for public requests if the API allows anonymous access, but tell the user that rate limits are lower. Never print tokens, embed them in URLs, or pass them through shell snippets that may appear in process listings.

Support GitHub Enterprise Server later through a host-aware provider, not by string replacement scattered through the code.

## Local Git escalation

Local Git is a deliberate deep-inspection adapter:

1. call git ls-remote first if only ref discovery is needed;
2. use a shallow or partial clone when full history is unnecessary;
3. prefer blobless filtering such as clone filter blob:none for a selected repository;
4. fetch only selected refs and deepen history when the requested operation needs ancestry;
5. run line/function history and range-diff operations in a scoped temporary directory;
6. clean temporary material after the operation, unless the user explicitly asks to retain it;
7. record the local adapter, command policy, and source SHAs in the result.

Useful primitives include git diff, git log, git log -L, git log -S, git range-diff, and git patch-id. They are powerful but must be bounded by repository, ref, path, line, and output-size limits.

## Ranking and relevance

Ranking should be optional, transparent, and decomposable. Expose raw signals such as:

- ahead_by and behind_by;
- unique commit count;
- changed-file count and additions/deletions;
- last pushed date;
- branch recency;
- stars and fork count;
- open pull request count;
- overlap with a requested path, symbol, or query;
- patch-equivalence or similarity evidence.

Do not use a single opaque score as the only output. If a score is included, return its version, component weights, and the raw inputs.

Activity filters must not discard branch-only work. A fork with a quiet default branch can still contain the requested solution on a feature branch.

## Failure and edge-case model

Handle these as first-class states:

- empty repository or missing default branch;
- repository deleted, renamed, archived, disabled, or inaccessible;
- private fork visible to one token but not another;
- branch deleted between inventory and comparison;
- fork relationship unavailable or changed;
- no common ancestor;
- comparison larger than API limits;
- changed-file list or patch truncated;
- binary, LFS, submodule, rename, or copy;
- branch names containing slashes or characters requiring encoding;
- GitHub network graph pending or unavailable;
- API rate limit or secondary abuse limit;
- partial recursive traversal;
- a repository that is similar to the root but no longer a GitHub fork.

Every error should have:

~~~text
code
message
scope
retryable
partial_result_available
provider_status
next_action
~~~

## Security and privacy

- Default to read-only requests.
- Minimize token scopes and document the required scope for private repositories.
- Keep tokens out of logs, cache keys, URLs, crash reports, and JSON output.
- Treat repository names, branch names, commit messages, and patches as untrusted text in terminal/UI renderers.
- Apply output-size limits before writing patches to stdout or cache.
- Do not execute repository code, hooks, build scripts, or untrusted diff content.
- Make cache location and retention visible.

## Test strategy

Build fixtures before implementing the full scan:

1. equal refs;
2. head-only commits;
3. base-only commits;
4. diverged refs with a merge base;
5. unrelated histories;
6. same patch under different commit SHAs;
7. matching branch and fork-only branch;
8. paginated forks and branches;
9. a 301-plus-file comparison;
10. renamed, binary, deleted, copied, LFS, and submodule paths;
11. 202 pending network response followed by 200;
12. rate limit and retryable errors;
13. private/inaccessible fork;
14. detached or non-fork repository content comparison.

Contract tests should assert that ahead and behind labels are not swapped. This specifically protects against the field-mapping error observed in gh-forks.
