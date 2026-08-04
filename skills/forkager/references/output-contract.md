# Forkager output contract

The CLI emits a versioned JSON envelope with a kind field:

- forkager.scan
- forkager.branches
- forkager.compare
- forkager.inspect
- forkager.error

## Shared rules

- schema_version is currently 0.1.
- observed_at is an ISO-8601 UTC timestamp.
- repository values use owner/name.
- ref values are branch names or explicit identifiers supplied by the caller.
- SHA fields are exact Git object IDs when the provider supplies them.
- warnings are structured objects, not free-form log lines.
- deferred means the caller did not request that depth.
- truncated means the provider or output limit may have removed data.
- unavailable means the comparison could not be established or a provider detail was omitted; it does not mean equal.
- scan.truncated.repositories and scan.truncated.branches identify policy-limited discovery/inventory. `max_repositories` counts discovered forks; the root and an addressed input fork can be additional records.

## Scan

Key fields:

- request.input, request.network, request.max_repositories, request.include_branches, request.max_branches, request.compare_defaults, request.include_files, request.max_patch_bytes
- root
- input_repository
- repositories
- comparisons
- warnings
- stats

Each comparison includes:

- relation
- base.repository, base.ref, base.sha
- head.repository, head.ref, head.sha
- merge_base_sha
- status
- ahead_by
- behind_by
- total_commits
- commits
- files.state
- truncated
- unavailable
- urls.compare

When patches are requested, max_patch_bytes is an aggregate UTF-8 output budget. A file whose patch is cut carries patch_state=truncated and patch_truncated=true, and the comparison sets truncated.patches=true. If the provider omits patch text, the file carries patch_state=unavailable and the comparison sets unavailable.patches=true. The GitHub response itself may still be larger before normalization; this limit bounds the agent-facing result.

## Branches

Each branch includes:

- name
- sha
- commit_url
- protected
- is_default

When max_branches is supplied, a one-record lookahead detects whether the list was capped. A capped result has truncated.branches=true, stats.partial=true, and a branch_list_truncated warning.

## Compare

The compare command takes explicit specs:

~~~text
ROOT/REPO:BASE_REF
FORK/REPO:HEAD_REF
~~~

Use three-dot/merge-base semantics because that is the meaning of the GitHub compare endpoint used by the CLI. The output still records the exact base/head refs and SHAs.

## Inspect

The inspect command takes:

~~~text
OWNER/REPO@COMMIT_SHA
~~~

Commit file details may include status, additions, deletions, changes, blob/raw URLs, and an optional patch. Use path to reduce output before asking for patch text. The aggregate patch output is bounded by request.max_patch_bytes; truncated or provider-omitted patches are marked in the file and commit.truncated/unavailable fields.

## Error handling

The error envelope contains:

- error.code
- error.message
- error.retryable
- error.provider_status when available
- error.details when safe

Never expose tokens or authorization headers in an error report.
