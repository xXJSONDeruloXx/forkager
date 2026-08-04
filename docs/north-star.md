# North star and product contract

Research snapshot: 2026-08-04.

## North star

> Given a GitHub repository, let an AI agent quickly discover, compare, and inspect useful work across its fork network—even when that work never reached upstream—without cloning the entire network first.

The phrase “useful work” is intentionally broader than “a fork is ahead.” It can include a bug fix, a feature, a compatibility patch, a deployment adaptation, a reverted change, a better implementation, or a branch that contains a relevant solution but is not the fork’s default branch.

Every result must remain inspectable. An agent should be able to answer:

- Which repository and branch produced this result?
- Which exact commit was compared?
- Which base, head, and merge base were used?
- Is this a true fork-network comparison or only a content-level similarity?
- What files and lines changed?
- Is the result complete, paginated, truncated, stale, or inferred?
- What can the agent open in GitHub to verify it?

## The problem

GitHub exposes useful pieces of this workflow, but they are disconnected:

- the fork page helps enumerate repositories and activity;
- the network graph shows fork lineage and commits;
- compare pages and APIs can compare two refs;
- branch APIs can list branches;
- code-search products can search content or diffs.

An agent still has to discover the network, decide which refs are comparable, spend API budget on many comparisons, interpret ahead/behind correctly, and then fetch the relevant code. Today that usually means browser hopping, ad hoc GitHub CLI API calls, or cloning a large amount of history before the question is even known.

## Primary users

### AI coding agents

An agent investigating an issue or feature needs a compact, stable, evidence-backed way to find prior art. It should be able to begin with metadata and progressively request only the branches, diffs, files, or lines that matter.

### Maintainers and researchers

A human may want to discover active forks, identify valuable unmerged work, understand divergence, or compare several implementations without manually opening every fork.

### Tool builders

Other agents, IDEs, or search systems should be able to consume **forkager** as a library, CLI, or JSON-producing subprocess rather than screen-scraping a terminal UI.

## Canonical journeys

### Journey A: broad scan

Input: owner/repo

Expected flow:

1. resolve repository identity, default branch, fork parent, and source/root;
2. enumerate the requested fork network with pagination and a declared depth policy;
3. collect cheap metadata: stars, activity, archive state, default branch, branch count, PR hints, and exact default-branch SHA where available;
4. compare default branches using a declared three-dot/merge-base policy;
5. return ranked JSON plus URLs, but no full patches by default.

### Journey B: branch archaeology

Input: a selected fork and a user request such as “look for authentication work.”

Expected flow:

1. list branches for that fork, with exact head SHAs and last-commit metadata;
2. identify matching upstream branch names and fork-only branches;
3. compare selected branch pairs;
4. return changed paths and commit summaries;
5. fetch patches or selected file/line ranges only after the agent narrows the search.

### Journey C: deep prior-art inspection

Input: one result from a scan or branch comparison.

Expected flow:

1. fetch a bounded patch, file diff, or commit range;
2. optionally search a path, symbol, string, or diff across selected refs;
3. normalize or cluster equivalent changes;
4. present provenance and confidence so the agent can decide whether the idea is applicable.

## Product principles

### API first, local Git second

The default path should use GitHub metadata and compare APIs. Local Git is valuable for exact history mining and difficult diff cases, but it should be a deliberate escalation, not an implicit cost of discovery.

### Lazy depth

The scan should be cheap enough to run before the agent knows which fork matters. Branch lists, comparisons, patches, file contents, and line history are separate levels of work.

### Evidence over scoring

Ranking may help an agent prioritize, but a score must never hide the facts that produced it. Preserve the raw counts, timestamps, SHAs, paths, patch status, and source URLs.

### Explicit semantics

“Ahead,” “behind,” “different,” “active,” “matching branch,” and “useful” are not interchangeable. The CLI must label which relation it measured and against which refs.

### Read-only by default

The MVP discovers and reads public or authorized repository data. It must not create forks, branches, issues, comments, pull requests, or releases.

### Graceful incompleteness

Large comparisons, rate limits, private forks, deleted refs, GitHub’s indexed-search limits, and fork-network ambiguity are normal. Report these states explicitly and keep partial results useful.

### Agent-native output

Human-readable output is helpful, but JSON/JSONL is a first-class interface. Stable field names, exact IDs, bounded payloads, and actionable URLs matter more than terminal decoration.

## Vocabulary

| Term | Meaning in this project |
| --- | --- |
| source/root | The canonical root repository of a GitHub fork network, when GitHub exposes it |
| parent | The repository directly forked by a repository; it may be another fork |
| network | The connected GitHub fork graph, not merely the direct children of the input |
| repo | A concrete owner/name repository node in the network |
| ref | A branch, tag, or commit identifier resolved to an exact SHA |
| base | The left-hand ref used for a comparison |
| head | The right-hand ref whose changes are being investigated |
| merge base | The common ancestor used for a three-dot comparison |
| ahead/behind | Counts of commits reachable only from head or only from base |
| changed files | A path-level diff result; it is not the same as commit count |
| patch | The line-level representation of changes, potentially truncated |
| branch matrix | Comparisons between selected branches across repositories |
| prior art | A code or history artifact relevant to the question, whether or not it was upstreamed |

## MVP boundary

### In scope

- GitHub repositories and GitHub fork networks.
- Public repositories and repositories visible to the configured token.
- Input as owner/name, a GitHub URL, or a local repository remote.
- Network discovery with pagination and an explicit direct-vs-recursive policy.
- Default-branch and selected-branch inventory.
- Ahead/behind/diverged/equal comparisons with exact SHAs and merge-base data where available.
- Lazy changed-file, commit, patch, and bounded line-level inspection.
- Stable JSON and useful terminal output.
- Caching and bounded concurrency.

### Not in the MVP

- Writing to GitHub.
- Automatically cloning every fork or downloading every blob.
- A general-purpose semantic code-search index.
- An LLM embedded in the core comparison engine.
- Complete discovery of detached copies or rebranded descendants that GitHub no longer identifies as forks.
- A requirement to support every Git hosting provider before GitHub behavior is reliable.

## Success criteria

The first usable release should make these statements true:

1. A user can scan a large fork network without a local clone of every fork.
2. An agent can request JSON and know exactly what was compared.
3. A fork’s non-default branch can be found and compared without opening the browser manually.
4. A result can be drilled from repository → branch → commit range → file → patch.
5. Truncation, rate limits, unavailable refs, and uncertainty are visible in the response.
6. Re-running a scan reuses stable metadata and compare results without serving obviously stale data forever.
7. Every interesting result links back to GitHub and includes enough provenance for independent verification.

## Product decision to preserve

The differentiator is not another fork list. It is the combination of:

**network discovery + all-relevant-branch visibility + lazy diff depth + agent-grade provenance**

If a proposed feature does not strengthen that chain, it should not displace the core work in the first implementation phases.
