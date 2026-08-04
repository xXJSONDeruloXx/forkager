# Competitive analysis

Research snapshot: 2026-08-04.

## Executive finding

The pieces exist, but no mature single tool found in this research combines all of the north-star workflow:

**GitHub repository input → full fork-network discovery → branch inventory across forks → ranked ahead/behind comparisons → lazy file/commit/line inspection → stable agent-readable output.**

The closest conceptual match is hbt/git-forks-analysis: it materializes a fork network locally and then uses Git history mining to search files, functions, lines, and unmerged commits. The closest lightweight CLI matches are nuri-yoo/branch-watch and shigaichi/gh-forks, but they stop at shallow synchronization views. GitHub itself provides most of the raw primitives, while Sourcegraph provides stronger code and diff search, but neither product is the requested fork-relative exploration layer.

That leaves a credible product gap: a read-only, API-first fork-archaeology tool that starts cheaply and escalates depth on demand.

## Evaluation lens

Each comparable was evaluated against these questions:

1. Can it discover the whole fork network or only a user’s forks/direct children?
2. Can it see all branches, not only each repository’s default branch?
3. Does it compare exact refs with meaningful provenance?
4. Can it expose file, commit, patch, or line-level detail?
5. Does it avoid cloning or downloading large amounts of data up front?
6. Can an AI agent consume stable structured output?
7. Is it actively maintained, and what operational costs or limits apply?

## At-a-glance matrix

| Solution | Network discovery | Branch depth | Compare depth | Agent output | Main strength | Main gap |
| --- | --- | --- | --- | --- | --- | --- |
| GitHub fork/network/compare UI | Native fork and commit network views | Partial; network graph is not a branch matrix | Pairwise UI and commit/file views | No stable bulk contract | Authoritative GitHub provenance | Manual, fragmented, and not designed for cross-fork branch exploration |
| GitHub REST and GraphQL APIs | Strong primitives; recursive traversal is client work | REST branch listing | Cross-network compare with ahead/behind, commits, files | JSON | Best official foundation | Pagination, rate limits, compare truncation, and N×M orchestration |
| gh-forks | Direct fork list | Default branch only | Nested GraphQL ahead/behind | TUI | Fast fork triage in terminal | No branch inventory, patches, JSON contract, or full-network traversal |
| branch-watch | Authenticated user/org forks | All branches in one repository | REST ahead/behind | Simple JSON | Good pagination, bounded workflow, and parallel calls | Fork command is account-centric; no fork-network branch matrix or deep diffs |
| git-forks-analysis | Direct or recursive network | All refs after aggregation | Native Git history and diffs | HTML/CLI Git output | Strongest file/function/line archaeology | Heavy Docker, local materialization, old dependencies, and no lazy API-first path |
| forkizard | Fork-page scrape | Default branch status only | Scraped ahead/behind text | Human text | Small proof of fork ranking | HTML scraping, fork-chain bug, stale technique, no deep inspection |
| active-forks / Useful Forks | Direct fork metadata | Default branch metadata | Activity/ahead-oriented filtering | Table/CSV-like web output | Helps find active or interesting forks | No branch-level or patch-level exploration |
| Git Graph for GitHub | Whole network commit graph | Heads and graph navigation | Per-commit file summary on demand | Visual UI | No-clone graph exploration and lazy details | Browser-only, undocumented network endpoints, no JSON or search contract |
| fork·diff | Two-repository snapshot compare | Default branches | Tree/blob identity and inline file diff | Web UI | No-clone detached-fork compare | No network discovery or branch matrix |
| gh-compare | Local repo and upstream remote awareness | Local current/selected branch | Generates GitHub compare URL | URL | Correct cross-fork compare-link ergonomics | Delegates all discovery and diff rendering to the browser |
| Sourcegraph | Search-selected repositories/forks | Branch/revision-aware search | Diff and commit search | API/UI query results | Strong content and diff search | Does not model GitHub fork lineage or relative branch status |

## Detailed findings

### 1. GitHub native surfaces

Sources:

- [Understanding connections between repositories](https://docs.github.com/en/repositories/viewing-activity-and-data-for-your-repository/understanding-connections-between-repositories)
- [Comparing commits](https://docs.github.com/en/pull-requests/how-tos/commit-changes/comparing-commits)
- [REST: forks](https://docs.github.com/en/rest/repos/forks)
- [REST: branches](https://docs.github.com/en/rest/branches/branches)
- [REST: commits and comparisons](https://docs.github.com/en/rest/commits/commits)

#### Techniques

- The repository network graph represents the repository and its fork branches. GitHub documents that the graph may display only the 100 most recently pushed branches, so the UI is not a guarantee of exhaustive branch coverage.
- The Forks view supplies repository-level metadata such as stars, direct forks, open issues, open pull requests, last update, creation date, and filtering/sorting options.
- GitHub compare supports cross-fork refs by qualifying the head with an owner, for example a source branch compared to a fork owner’s branch.
- The REST forks endpoint supplies paginated fork metadata and can be sorted by newest, oldest, stargazers, or watchers.
- The REST branches endpoint supplies paginated branch records for an addressed repository.
- The REST compare endpoint accepts branches, tags, or SHAs and can compare repositories within the same fork network. It can return status, ahead_by, behind_by, merge_base_commit, commits, and changed files.

#### Pros

- Official, durable source of GitHub fork and commit provenance.
- Cross-fork comparison avoids downloading every repository just to establish graph distance.
- Exact SHAs and GitHub URLs make results independently verifiable.
- REST, GraphQL, and Git media types allow the implementation to choose a request shape based on depth.

#### Cons and limits

- The APIs expose primitives, not the orchestration the product needs. A complete network and branch matrix requires pagination, normalization, concurrency control, and deduplication in the client.
- The compare response is not an unlimited diff store. The documented response and pagination behavior requires explicit handling for large commit histories; changed-file data is populated only on the first page and is limited to 300 files for an entire comparison.
- Rate limits make an eager repository × branch comparison matrix impractical for large networks.
- A fork input may have a parent and a source/root; resolving and traversing those relationships is client responsibility.
- A branch with the same name in two repositories is not automatically semantically related. The tool must report its chosen base/head policy.

#### Decision

Use GitHub REST and GraphQL as the authoritative MVP substrate. Treat the native web network endpoints as an optional, unsupported enhancement rather than the core contract because the latter are not documented public APIs.

### 2. gh-forks

Source: [shigaichi/gh-forks](https://github.com/shigaichi/gh-forks), inspected at source snapshot 77e43ea (2025-09-21).

#### Techniques observed in source

- A Bubble Tea terminal UI stores pages of fork rows locally and supports keyboard navigation.
- A GraphQL query requests repository forks in cursor pages of ten, with sorting by repository fields such as updated time or stars.
- Each fork node requests name/owner, stars, fork count, update time, URL, and a nested default-branch comparison.
- The nested comparison uses a head ref qualified as owner:default-branch, which is the right shape for a cross-fork default-branch comparison.
- Pages are cached in memory while the user navigates.

#### Pros

- Excellent compact interaction model for quickly sorting and opening forks.
- GraphQL can combine fork metadata and a default-branch comparison in one page request.
- Cursor pagination and a total count are exposed.
- It demonstrates that a useful first scan can avoid local clones.

#### Cons and lessons

- It only asks for each fork’s default branch. It does not enumerate branches, retrieve changed files, retrieve commits, or produce JSON.
- Its fork traversal is the direct forks connection in the addressed repository. It does not recursively build a complete network.
- The source maps GraphQL AheadBy to the displayed Behind field and GraphQL BehindBy to Ahead, which appears reversed. This is a concrete reminder that field naming needs contract tests with known fixtures.
- The request page size is ten, which may be appropriate for a TUI but is not a general bulk-scan strategy.
- Errors terminate through logging rather than returning structured partial results.

#### Reuse

The nested GraphQL metadata-plus-default-compare idea and cursor pagination are useful for a fast summary. The display model and field mapping should not be copied without tests.

### 3. branch-watch

Source: [nuri-yoo/branch-watch](https://github.com/nuri-yoo/branch-watch), inspected at source snapshot 372baac (2026-04-20).

#### Techniques observed in source

- Rust CLI with subcommands for forks, branches, pull requests, authentication, and ignore lists.
- REST API client using Octocrab.
- Fork mode paginates authenticated user repositories with type=fork, or organization repositories with type=fork.
- For each fork, it reads parent metadata and compares upstream owner/default-branch to the fork’s HEAD.
- Branch mode paginates all branches in one repository and compares each branch against the repository default branch or a user-provided base.
- Concurrent comparison calls use futures join_all and a progress bar.
- JSON mode emits small arrays containing repository, upstream, branch, base, behind, and ahead fields.
- It can reuse the GitHub CLI token through gh auth token, or read a configured token/environment variable.

#### Pros

- The clearest existing example of a practical no-clone REST CLI.
- Pagination and parallel requests address the two most obvious usability problems.
- The base-branch override is a good primitive for branch archaeology.
- The JSON option demonstrates the minimum useful scripting contract.
- Authentication fallback through the GitHub CLI reduces setup friction.

#### Cons and lessons

- Fork mode is account-centric: it lists forks owned by the authenticated user or an organization, not every fork in the target repository’s network.
- Its fork comparison uses upstream default branch versus fork HEAD, so the fork’s configured default branch is not independently inventoried.
- Branch mode compares branches within one repository against one base; it does not compare a branch matrix across repositories.
- The JSON schema omits exact SHAs, merge base, status, URLs, file counts, commit summaries, truncation, and errors.
- Parallelizing every call with join_all needs a bounded semaphore and rate-limit-aware scheduler before applying the pattern to a large network.
- The program stores a token in a config file. A future implementation should document permissions, prefer existing gh auth when possible, and avoid leaking tokens in logs or process arguments.

#### Reuse

Adopt the subcommand separation, pagination, user-selectable base, and machine-readable output. Expand them with network identity, exact refs, lazy depth, and explicit partial-result states.

### 4. git-forks-analysis

Source: [hbt/git-forks-analysis](https://github.com/hbt/git-forks-analysis), inspected at source snapshot 1d78a4b (2021-07-23).

#### Techniques observed in source

- The project either finds direct forks or recursively calls a fork-backup workflow to gather the whole network.
- It aggregates forks and branches into a single local repository.
- It uses Git mining commands across all refs:
  - git log --all path for file history;
  - git log --all -p path for file patches;
  - git log --all -p -L for function or line-range history;
  - git log -p --all --not master --no-merges for unmerged commits;
  - path frequency counting to find heavily modified files.
- It feeds the aggregate repository to gitinspector and git_stats to create HTML statistics.
- It runs through Docker and depends on an old Ubuntu/Ruby/Python stack.

#### Pros

- It directly addresses the original prior-art problem rather than only fork synchronization.
- Native Git history enables file, function, line-range, pickaxe, and branch-wide searches that GitHub’s REST compare endpoint does not provide in one request.
- A single aggregate repository makes cross-fork Git commands simple.
- It offers useful ranking signals such as stars, commit counts, insertions, deletions, and most-modified paths.

#### Cons and lessons

- It pays the maximum materialization cost up front: network retrieval, local objects, full or broad history, and generated reports.
- The aggregate-repository model can collide or obscure remote/branch names unless the ingest process carefully namespaces refs.
- Docker and old runtime dependencies make reproducibility and maintenance harder than an API-first client.
- The scripts expose HTML and shell-oriented outputs rather than a stable agent schema.
- The README’s advice is powerful but assumes a human who can formulate Git commands after the data is already downloaded.
- It is not a good default for a large network, but it is an excellent fallback or a design reference for deep local analysis.

#### Reuse

Keep the search vocabulary—file history, function history, line ranges, pickaxe, unmerged commits, and modified-file frequency—as later-stage capabilities. Trigger them only for selected repositories/refs, or provide an explicit local-materialization mode.

### 5. forkizard

Source: [hbbio/forkizard](https://github.com/hbbio/forkizard), inspected at source snapshot e92e904 (2021-04-06).

#### Techniques observed in source

- Scrapes the GitHub network members page to discover repository links.
- Visits each fork’s repository page and parses a CSS-selected info element.
- Uses a regular expression to extract “N commits ahead” and “M commits behind.”
- Sorts displayed forks by ahead minus behind and prints a progress bar.

#### Pros

- Small and easy to understand.
- Shows the historical user need for a bulk ahead/behind view before official API support was convenient.
- A relevance sort based on divergence can be useful as one raw signal.

#### Cons and lessons

- HTML/CSS scraping is brittle and is obsolete when official endpoints exist.
- It only retains forks with a positive ahead count.
- The source marks fork chains as a known bug.
- It has no branch inventory, patch retrieval, provenance schema, or graceful API error model.

#### Decision

Do not reuse the scraping technique. Retain the lesson that a bulk view should filter noise and sort by useful divergence, but make the sort explainable and configurable.

### 6. active-forks and Useful Forks

Sources:

- [active-forks source](https://github.com/techgaun/active-forks)
- [active-forks web app](https://techgaun.github.io/active-forks/index.html)
- [Useful Forks](https://useful-forks.github.io/)

#### Techniques

- active-forks calls the REST forks endpoint with a stargazers sort and page size of 100, then displays repository metadata in a searchable DataTables table.
- The table includes default branch, stars, forks, open issues, size, and last push.
- Useful Forks uses GitHub API data to filter out forks with no default-branch activity, sort by stars, and expose filters such as ahead and behind thresholds.

#### Pros

- Activity and social metadata are useful triage signals before spending diff budget.
- A human can quickly remove inactive forks from consideration.
- The approach is simple, transparent, and cheap compared with full history ingestion.

#### Cons and lessons

- These are fork-activity dashboards, not prior-art explorers.
- active-forks does not paginate beyond its one 100-item request and does not inspect branches or patches.
- A default-branch activity filter can hide exactly the work the north star cares about: work left on a feature branch.
- Stars, forks, and recency are noisy proxies for code relevance.

#### Reuse

Include these as optional metadata and ranking signals. Never use them as a hard gate for whether a fork can contain useful prior art.

### 7. Git Graph for GitHub

Source: [pr-kzk/github-network-graph](https://github.com/pr-kzk/github-network-graph), inspected at source snapshot c00af69 (2026-06-20).

#### Techniques observed in source

- Chrome extension with a dedicated graph tab and a “main only” versus “include forks” mode.
- Fetches GitHub’s network meta and chunk endpoints directly from the browser.
- Handles GitHub’s 202 pending state with bounded exponential backoff because the graph may be generated asynchronously.
- Loads graph chunks incrementally, newest first, and virtualizes the graph for large histories.
- Fetches per-commit detail lazily from the REST commit endpoint.
- Caches commit details by repository and SHA in memory.
- Treats network endpoint responses as unstable and normalizes several observed response-shape variants.
- Uses commit author/repository fallback when a commit from a fork is not found through the focus repository.

#### Pros

- It proves that a rich fork-aware commit graph can be explored without cloning.
- Lazy detail retrieval and in-memory SHA caching are exactly the right interaction principles.
- Explicit handling of asynchronous graph generation and response-shape drift is unusually thoughtful.
- Per-commit file summaries provide a useful middle depth between metadata and full patches.

#### Cons and lessons

- The network endpoints are GitHub web internals, not the documented API contract. They may change or require browser cookies.
- It is a visual browser extension, not a bulk JSON interface.
- Unauthenticated REST detail requests are subject to low rate limits.
- A graph of commits is not the same thing as a branch-by-branch comparison matrix.

#### Reuse

Reuse the lazy graph/detail pattern, pending-state handling, SHA-keyed cache, and defensive parser strategy. Keep these behind an optional adapter; do not make the MVP depend on undocumented endpoints.

### 8. fork·diff

Source: [fork·diff](https://forkdiff.com/).

#### Technique

The prototype fetches default-branch trees from two repositories through GitHub’s Git data endpoints, compares paths and blob SHAs, and loads file contents only for changed paths. It can scan recent upstream commits to choose a best match for a detached snapshot.

#### Pros

- No clone is required.
- Tree and blob SHA comparison avoids downloading unchanged content.
- The UI exposes a compact file list and inline diff.
- The best-match idea is relevant to rebranded or detached copies.

#### Cons and lessons

- It compares two snapshots rather than reasoning about a full fork network.
- It focuses on default branches.
- Detached-copy matching is an inference and needs confidence/provenance labels.
- Tree/blob requests can become expensive without caching and path limits.

#### Reuse

Use tree/blob identity as a fallback for content-level comparison when commit ancestry is unavailable. Clearly distinguish it from a true Git ahead/behind comparison.

### 9. gh-compare

Source: [wassimk/gh-compare](https://github.com/wassimk/gh-compare), inspected at source snapshot 67554ce (2026-07-16).

#### Techniques observed in source

- Reads a local repository using go-git.
- Detects the current branch, remotes, and an upstream remote.
- Resolves the default branch from the origin remote’s symbolic HEAD when possible.
- Generates a GitHub compare URL, including owner-qualified cross-fork head syntax when the local repository has an upstream remote.
- Supports explicit two-dot and three-dot arguments and commit comparisons.

#### Pros

- Good ergonomics for turning local context into the correct GitHub compare URL.
- Makes the two-dot versus three-dot distinction visible to users.
- Small, focused implementation.

#### Cons and lessons

- It delegates discovery, comparison execution, and detail rendering to the browser.
- It requires a local clone and assumes a conventional upstream remote name.
- It is not a bulk network tool or an agent data source.

#### Reuse

Preserve explicit comparison notation and cross-fork URL generation in the human output. Do not make a local clone a prerequisite for remote exploration.

### 10. Sourcegraph and adjacent code search

Sources:

- [Sourcegraph code search](https://sourcegraph.com/docs/code-search)
- [Sourcegraph code-search features](https://sourcegraph.com/docs/code-search/features)
- [Sourcegraph query syntax](https://sourcegraph.com/docs/code-search/queries)
- [GitHub code-search syntax](https://docs.github.com/en/search-github/github-code-search/understanding-github-code-search-syntax)
- [GitHub code-search overview](https://docs.github.com/en/search-github/github-code-search/about-github-code-search)

#### Techniques

- Sourcegraph searches across branches and commits and supports repository/path filters.
- Sourcegraph has explicit fork controls such as fork:yes and fork:only.
- Sourcegraph supports commit and diff search through type:commit and type:diff, plus revision-qualified repository queries.
- GitHub code search supports fork qualifiers, but its indexing model and coverage limits mean it is not an exhaustive branch/history corpus.

#### Pros

- Strongest adjacent capability for searching the content of many repositories or diffs.
- Can find a symbol or textual pattern when an agent does not know which file to inspect.
- Commit/diff search is a valuable later integration or fallback.

#### Cons and lessons

- Search inclusion does not establish GitHub fork lineage or tell the agent how a result relates to the upstream ref.
- Index freshness, repository coverage, permissions, and branch indexing policy become external variables.
- A search hit is not a replacement for an exact compare result and patch provenance.

#### Decision

Design an adapter boundary for external code/diff search, but keep GitHub network and compare semantics in forkager. Search should narrow candidates; exact refs and patches should confirm them.

### 11. Smaller and historical adjacent tools

These tools are not as close to the complete north star, but they contain useful ideas or help define the boundary:

| Tool or research | Technique | Useful lesson | Limitation |
| --- | --- | --- | --- |
| [Finding active GitHub forks from the command line](https://blog.kowalczyk.info/a-6qmq/finding-active-github-forks-from-the-command-line.html) | GitHub API script finds forks with recent ahead commits and prints active branch SHA, author, date, and message | Matching fork branches to upstream and filtering by recent activity can make a large result set actionable | Text output only; no full branch matrix, patch, or network traversal |
| [ForkLens](https://forklens.vercel.app/) | Visual network, timeline/heatmap, and dead-fork view | Activity over time is a useful triage dimension | Visualization only; no agent contract or deep code diff |
| [GitHubForks](https://github.com/ChillerDragon/GitHubForks) | Archived browser extension added stars and ahead/behind signals to GitHub’s network | Small overlays can make GitHub’s existing fork view more useful | Archived and made obsolete by GitHub UI changes |
| [OctoCounts](https://octocounts.com/) | Compares SLOC and language breakdown between two refs/repositories | Size and language deltas can complement a code diff | Pairwise metrics; no fork discovery or history |
| [Bug-Fix Variants](https://arxiv.org/abs/2208.04074) | Visualizes unique source changes across forks | Forks can preserve alternative bug-fix variants that are valuable research objects | Research visualization, not a maintained CLI workflow |
| [VisFork](https://jacobkrueger.github.io/assets/papers/Chen2025ForkVisTool.pdf) | Generates a static website for fork-network visualization | A static artifact can make a large network shareable and repeatable | Focuses on visualization rather than branch/diff retrieval |
| [Deforking the World of Code](https://arxiv.org/abs/2606.29550) | Studies fork provenance across forges and detached copies | GitHub’s explicit fork graph will miss some relevant descendants; provenance is a later opportunity | Future-facing research, not an MVP implementation |

The command-line active-forks script is particularly relevant to ranking: it compares a matching branch rather than assuming every repository uses master or main, and it prints the commit evidence behind the “active” label. The right lesson is to make that an explicit optional filter, not to make recency a hard eligibility gate.

## Techniques worth carrying forward

### Strong candidates

- REST or GraphQL pagination for repository discovery.
- Parent/source normalization for fork inputs.
- Bounded concurrent compare calls.
- Default-branch summary followed by on-demand branch enumeration.
- Exact SHA and merge-base storage.
- GitHub compare for commit graph status.
- Git media types or bounded patch endpoints for deeper inspection.
- Tree/blob SHA comparison when ancestry is unavailable.
- SHA-keyed and pair-keyed caches.
- Optional local Git escalation for function and line history.
- Explainable activity and divergence signals.
- URL generation back to GitHub.

### Techniques to avoid as core dependencies

- Scraping HTML pages or CSS selectors.
- Relying on undocumented network endpoints for the MVP.
- Eagerly cloning every fork.
- Treating a repository’s default branch as the whole repository.
- Treating stars or recent pushes as proof of useful code.
- Treating ahead/behind as code size or semantic quality.
- Returning only a terminal table when an agent needs structured data.

## The product gap in one sentence

Existing tools specialize in one of four layers—fork metadata, synchronization counts, local Git archaeology, or content search. **forkager** should be the thin orchestration layer that connects those layers while preserving exact provenance and paying for depth progressively.

## Recommended differentiation

1. Make the scan useful before any clone.
2. Make branch visibility first-class, including fork-only branches.
3. Make every comparison a typed object with exact base/head/merge-base metadata.
4. Make changed files and patches lazy and bounded.
5. Make JSON the stable contract and terminal output a view of it.
6. Add local Git and external search only as explicit adapters.
7. Use ranking to prioritize inspection, never to conceal evidence.
