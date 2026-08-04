# Research log and fresh-context handoff

Research snapshot: 2026-08-04.

## Scope and method

The research searched for tools that answer one or more of these questions:

- Which forks of a repository contain work that is ahead of or different from upstream?
- Which branches exist inside those forks?
- Can the changes be compared without cloning the entire network?
- Can an investigator go from a repository-level signal to files, lines, or prior-art search?
- Can an AI agent consume the result without parsing a human-only UI?

The most relevant repositories were cloned with shallow history into a disposable directory under /tmp for source inspection. The implementation observations in competitive-analysis.md are based on those source snapshots, not only marketing pages. The temporary clones are removed after the documentation pass.

## Inspected source snapshots

| Project | Snapshot | What was inspected |
| --- | --- | --- |
| [hbt/git-forks-analysis](https://github.com/hbt/git-forks-analysis) | 1d78a4b, 2021-07-23 | README, Docker setup, fork-ingest scripts, Git mining workflow |
| [hbbio/forkizard](https://github.com/hbbio/forkizard) | e92e904, 2021-04-06 | README and Go scraper/comparison implementation |
| [shigaichi/gh-forks](https://github.com/shigaichi/gh-forks) | 77e43ea, 2025-09-21 | README and GraphQL/TUI implementation |
| [nuri-yoo/branch-watch](https://github.com/nuri-yoo/branch-watch) | 372baac, 2026-04-20 | README, Rust commands, REST client, pagination, concurrency, JSON |
| [wassimk/gh-compare](https://github.com/wassimk/gh-compare) | 67554ce, 2026-07-16 | README and local-repository/cross-fork URL logic |
| [pr-kzk/github-network-graph](https://github.com/pr-kzk/github-network-graph) | c00af69, 2026-06-20 | README, network endpoint adapter, lazy commit detail, caching |
| [techgaun/active-forks](https://github.com/techgaun/active-forks) | 74ad691, 2025-10-12 | README and REST/DataTables frontend |

The snapshot date is important: repositories and GitHub behavior can change. Re-run the research before making a release claim about an external project.

## Official and adjacent references

- [GitHub repository network documentation](https://docs.github.com/en/repositories/viewing-activity-and-data-for-your-repository/understanding-connections-between-repositories)
- [GitHub cross-fork compare documentation](https://docs.github.com/en/pull-requests/how-tos/commit-changes/comparing-commits)
- [GitHub REST fork endpoints](https://docs.github.com/en/rest/repos/forks)
- [GitHub REST branch endpoints](https://docs.github.com/en/rest/branches/branches)
- [GitHub REST commit comparison](https://docs.github.com/en/rest/commits/commits)
- [GitHub CLI API command](https://cli.github.com/manual/gh_api)
- [GitHub CLI extensions](https://cli.github.com/manual/gh_extension)
- [git ls-remote](https://git-scm.com/docs/git-ls-remote)
- [git diff](https://git-scm.com/docs/git-diff)
- [git range-diff](https://git-scm.com/docs/git-range-diff)
- [git clone filtering](https://git-scm.com/docs/git-clone)
- [Sourcegraph code search](https://sourcegraph.com/docs/code-search)
- [Sourcegraph query syntax](https://sourcegraph.com/docs/code-search/queries)
- [fork·diff](https://forkdiff.com/)
- [Useful Forks](https://useful-forks.github.io/)

## Verified implementation insight

The official comparison API can compare refs across repositories in the same GitHub fork network. A live authenticated API probe during research used the form:

~~~text
GET repos/OWNER/REPO/compare/BASE...HEAD_OWNER:HEAD_BRANCH
~~~

The probe returned status, ahead/behind fields, and file metadata for a public repository. The implementation now covers the basic mapping; broader provider fixtures and error-shape tests remain follow-up work.

## Implementation validation

Fresh-context agents exercised the CLI and skill read-only against public networks after the initial slice was implemented. Their findings shaped the current handoff:

- `cli/cli`: a network scan found a useful non-default branch, `offbyone/cli:wm/host-categorization-telemetry`. The explicit comparison reported a diverged branch with 3 commits ahead, 435 behind, and 10 changed files totaling +499/-189. The selected branch was inspectable without cloning the fork network.
- `PancakeTAS/lsfg-vk`: the agents selected `xXJSONDeruloXx/lsfg-vk:fix/decky-dynamic-cxx-runtime`. Against `PancakeTAS/lsfg-vk:develop`, the result was 7 ahead, 0 behind, with base/merge-base `8b0da2661c6f3473a7fccc8ba643880050e71642` and head `2b4960dbf62f2681070ae0f58eca45f05cca9776`. The tip commit, `fix: use dynamic C++ runtime for Decky layers`, narrowed to two files and a concrete build/runtime change. [Branch](https://github.com/xXJSONDeruloXx/lsfg-vk/tree/fix/decky-dynamic-cxx-runtime), [commit](https://github.com/xXJSONDeruloXx/lsfg-vk/commit/2b4960dbf62f2681070ae0f58eca45f05cca9776), and [comparison](https://github.com/PancakeTAS/lsfg-vk/compare/develop...xXJSONDeruloXx:fix/decky-dynamic-cxx-runtime) were preserved.
- A separate `cli/cli` pass intentionally found no useful unmerged prior art in its selected historical branch. That negative result was still useful: the workflow preserved `ahead_by: 0`, `behind_by: 498`, an empty changed-file list, and the warning that the network scan was limited rather than claiming the network was exhausted.
- The only repeated operator friction was that a fresh environment did not have a globally installed `forkager` command. The repo-local `bin/forkager` launcher now makes the skill runnable from a checkout, with the module invocation retained as a fallback.

These runs also found a GitHub edge case: a compare response can omit `head_commit` for an equal/behind ref. Forkager fills that missing SHA from branch metadata and emits a warning if the fallback cannot resolve it. Patch requests are now bounded by an explicit aggregate byte budget and label partial patch output.

## Local-project validation wave

On 2026-08-04, six fresh maximum-reasoning Luna agents exercised the checkout from outside its directory against local projects in `/Users/kurt/Developer`: `decky-lsfg-vk`, `pi-mono`, `N64Recomp`, `OptiScaler`, `gamescope-valve`, and `bionic-fg`. They did not clone, edit, build, or execute those projects.

The common workflow succeeded across all six: repository URL/slug normalization, bounded scan, branch inventory, explicit slash-ref comparison, changed-file retrieval, exact-SHA inspection, path filtering, patch budgets, and JSON error envelopes. The agents found useful prior art such as `The412Banner/bionic-fg:feat/fsr3-on-main`, `MVH26-Optiscaler/OptiScaler:feat/ml-scaler`, `ogdanimal/N64Recomp:chore/small-cmake-updates`, and `eugeniosegala/decky-lsfg-vk-experimental:main`.

The wave exposed and drove fixes for:

- exact-cap scans falsely emitting `network_limit`; direct scans now use one-record lookahead and only mark the cap when extra data is observed;
- silent `--max-branches` truncation; selected and scan-level inventories now expose `truncated.branches`, `stats.partial`, and `branch_list_truncated`;
- provider-omitted patch text; files now carry `patch_state=unavailable`, aggregate `unavailable.patches` is set, and `patch_unavailable` is warned separately from output truncation;
- scan-level patch/file truncation warnings; default comparisons now pass through the same warning classifier as explicit comparisons;
- missing `repository.default_sha` in selected branch inventory; it is now copied from the default branch record;
- ambiguous default-compare control and argparse failures; `--compare-defaults`/`--no-compare` are explicit and JSON format errors remain machine-readable;
- concurrent warning order; scan warnings are sorted by scope/code/message before emission.

Known intentional boundaries remain: path/patch budgets bound the normalized result after the GitHub REST response arrives, no semantic branch ranking or branch matrix exists yet, and no persistent request/rate-limit budget or backoff layer is implemented. Network root promotion for fork inputs is intentional; agents must retain both `root` and `input_repository` and use explicit refs when the addressed repository must remain the comparison base.

## Fresh-context continuation brief

The first safe vertical slice is implemented. A continuation agent should run the local suite and then extend the existing boundaries rather than replacing them:

1. parse a GitHub repository input;
2. fetch metadata and default branch;
3. paginate forks;
4. resolve each fork’s default SHA;
5. compare selected default branches;
6. emit the versioned JSON envelope;
7. preserve the versioned JSON envelope and add fixtures for equal, ahead, behind, pagination, and errors.

The current code lives under `src/forkager`, is exposed through `bin/forkager`, and has a host-neutral Agent Skills package under `skills/forkager`. The next high-value additions are branch matching across the network, provider fixtures for pagination/error drift, selected blob/line retrieval, and a cache with exact-SHA keys.

Do not begin with:

- an all-forks local clone;
- a browser extension;
- an opaque LLM relevance score;
- undocumented GitHub network endpoints;
- broad code indexing.

After the first slice passes, add branch inventory as a separate capability. That is the most important gap between a fork synchronization dashboard and the north star.

## Open questions

These should be decided in implementation ADRs rather than guessed silently:

- Which language gives the best balance of standalone distribution, HTTP ergonomics, and Git subprocess support?
- Should GraphQL be used for the first metadata scan, or should REST be the only provider surface initially?
- Is recursive fork discovery the default, or should the default be direct with an explicit network flag?
- Should branch inventory be part of scan by default, or a follow-up command?
- What is the default maximum repository count, branch count, patch size, and request budget?
- Should the first persistent cache be SQLite, a content-addressed filesystem, or a small embedded key/value store?
- Is a local Git adapter bundled or invoked as an optional executable?
- When should a detached-copy similarity adapter be considered trustworthy enough to surface?
- Should the eventual CLI be standalone, a GitHub CLI extension, or both?

## Handoff principle

The implementation is successful when a fresh agent can start with a cheap, factual network scan and then spend depth deliberately on one promising branch or comparison. The tool should make the path from “this fork looks interesting” to “these exact lines implement the relevant idea” short, reproducible, and honest about uncertainty.
