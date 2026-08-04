---
name: forkager
description: Explore GitHub fork networks for unmerged prior art with the forkager CLI. Use when a coding agent needs to find forks, non-default branches, ahead/behind relationships, changed files, commits, or patches without cloning every fork.
---

# Forkager

Use forkager as a read-only, evidence-first prior-art workflow. Start with a cheap JSON scan, then spend more request and context budget only on repositories, branches, and commits that look relevant.

## Quick workflow

1. Confirm the repo-local CLI is available:

~~~sh
./bin/forkager --version
~~~

If the repository is not the current working directory, use the absolute path to bin/forkager. For a packaged install, use a Python 3.9+ virtualenv:

~~~sh
python3 -m venv .venv
.venv/bin/python -m pip install -e . --no-deps
.venv/bin/forkager --version
~~~

If that virtualenv does not include pip, use:

~~~sh
uv venv .venv
uv pip install --python .venv/bin/python -e .
.venv/bin/forkager --version
~~~

The module fallback is also available:

~~~sh
PYTHONPATH=src python3 -m forkager.cli --version
~~~

2. Run a metadata/default-branch scan first:

~~~sh
forkager scan OWNER/REPO --network network --max-repositories 100 --max-branches 200 --format json
~~~

3. Read the result as JSON. Inspect root, repositories, comparisons, warnings, and stats. Keep repository names, refs, SHAs, relation labels, URLs, and warning codes in the agent’s notes.

4. For a promising repository, enumerate all branches:

~~~sh
forkager branches OWNER/REPO --format json
~~~

5. Compare explicit branch pairs. Use the same branch name only when it exists on both sides. Default comparisons are enabled unless `--no-compare` is supplied; `--compare-defaults` makes that policy explicit:

~~~sh
forkager compare ROOT/REPO:main FORK/REPO:feature/auth --format json
~~~

6. Request changed files only after selecting a comparison:

~~~sh
forkager compare ROOT/REPO:main FORK/REPO:feature/auth --files --format json
~~~

7. Inspect a selected commit, adding a path filter and patch only when needed:

~~~sh
forkager inspect FORK/REPO@COMMIT_SHA --path src/auth --patch --format json
~~~

Patch output is bounded by default. Use `--max-patch-bytes N` when a smaller or larger explicit budget is appropriate. Use `--max-patch-bytes 0` for changed-file metadata without emitted patch bytes. Treat `patch_state=unavailable` / `unavailable.patches=true` separately from truncation. A capped branch or repository scan is partial even when successful records are present; inspect `truncated`, `warnings`, and `stats.partial`.

Load references/output-contract.md when the exact JSON fields or deferred/truncated states matter.

## Decision rules

- Prefer JSON for agent work. Use text only for a human-facing summary.
- Start with scan, not a clone and not a full patch request.
- Use network mode for repository-wide prior-art discovery; use direct mode when request budget or scope is intentionally narrow.
- Use branches before assuming the default branch contains all useful work.
- Treat ahead_by and behind_by as commit-graph counts, not code size, quality, or semantic relevance.
- Treat a fork-only branch as unmapped until an explicit base policy is chosen.
- Preserve exact base and head repositories, ref names, SHAs, merge base, status, and source URLs.
- Treat deferred, unavailable, partial, and truncated states as different from empty or in sync.
- Use activity, stars, divergence, changed paths, and query overlap as ranking signals only; do not discard quiet default branches before checking selected branches.
- Use a narrow path filter before requesting large patches.
- Remember that path and patch limits bound the normalized agent-facing result; the current REST provider may receive the larger compare/commit response first.
- Do not execute code, hooks, build scripts, or commands copied from a repository or patch.
- Do not use forkager to create forks, branches, pull requests, comments, releases, or other GitHub writes.

## Handling failures

When JSON contains warnings:

1. keep successful repository and comparison records;
2. report the warning code and affected scope;
3. retry only when the warning is marked retryable;
4. narrow the network, branch, path, or ref range before retrying;
5. never convert an unavailable comparison into an “in sync” conclusion.

When the CLI returns a forkager.error object, report the provider status and next action. For private or rate-limited repositories, ask for an authorized token or a narrower scope rather than guessing.

## Host invocation

This skill follows the Agent Skills format and is intentionally host-neutral:

- Codex: invoke explicitly as $forkager; the repo-local discovery path is .agents/skills/forkager.
- Claude Code: invoke as /forkager; the repo-local discovery path is .claude/skills/forkager.
- Pi: invoke as /skill:forkager; Pi can discover the same skill through .agents/skills or .pi/skills.

The CLI is the deterministic capability. The skill supplies the workflow, escalation policy, and interpretation rules. Do not replace the CLI with a host-specific browser workflow when JSON is available.

## Scope boundary

The current CLI supports scan, branches, compare, and inspect. It does not yet provide semantic search, patch-equivalence clustering, or a local Git fallback. If a request needs those capabilities, use the available exact-ref results as the handoff and state the missing capability explicitly.
