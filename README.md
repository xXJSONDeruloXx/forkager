# forkager

**forkager** is a research-first scaffold for an agent-oriented GitHub fork-network prior-art explorer.

The intended input is a GitHub repository. The intended output is a progressively deeper, machine-readable view of its fork network:

1. discover the network and its repositories;
2. inventory branches without cloning every fork;
3. compare upstream and fork refs by exact commit identity;
4. rank or filter interesting divergence;
5. fetch file, commit, patch, and line-level detail only when requested.

The product north star is:

> Help an AI agent find useful work that exists somewhere in a repository's fork network, even when that work never made it upstream, while making every conclusion traceable to a repository, ref, commit SHA, and diff.

The first implementation is intentionally read-only and uses the GitHub REST API. It does not create a remote, publish a release, or make GitHub writes.

## Quick start

Install the local CLI:

~~~sh
./bin/forkager --version
~~~

For a packaged install, use a Python 3.9+ virtualenv:

~~~sh
python3 -m venv .venv
.venv/bin/python -m pip install -e . --no-deps
.venv/bin/forkager --version
~~~

If the system virtualenv has no pip, the equivalent uv setup is:

~~~sh
uv venv .venv
uv pip install --python .venv/bin/python -e .
.venv/bin/forkager --version
~~~

Authenticate with an existing GitHub CLI session, GITHUB_TOKEN, or GH_TOKEN. Then scan:

~~~sh
forkager scan OWNER/REPO --network network --max-repositories 100 --max-branches 200 --format json
~~~

Progressively inspect a result:

~~~sh
forkager branches OWNER/REPO --format json
forkager compare ROOT/REPO:main FORK/REPO:feature/auth --format json
forkager inspect FORK/REPO@COMMIT_SHA --path src --patch --max-patch-bytes 50000 --format json
~~~

The CLI is read-only. Use JSON for agent workflows and text for quick human triage. Patch output is bounded by default; `--max-patch-bytes 0` requests changed-file metadata without emitted patch bytes. Path and patch limits currently bound the normalized result, not the provider response size.

## Agent skill

The canonical Agent Skills package is [skills/forkager](skills/forkager). Repo-local discovery adapters are provided for:

- Codex: .agents/skills/forkager
- Claude Code: .claude/skills/forkager
- Pi: .pi/skills/forkager

Invoke it explicitly as $forkager, /forkager, or /skill:forkager, depending on the host. The skill teaches agents how to escalate from scan to branches to exact diffs while preserving provenance.

## Tests

Run the standard-library test suite without installing anything:

~~~sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
~~~

## Start here

- [Documentation index](docs/README.md)
- [North star and product contract](docs/north-star.md)
- [Competitive analysis](docs/competitive-analysis.md)
- [Architecture notes](docs/architecture-notes.md)
- [Roadmap](docs/roadmap.md)
- [Implementation checklist](docs/implementation-checklist.md)
- [Research log and fresh-context handoff](docs/research-log.md)

## Name

The project name is **forkager**. Its CLI and Agent Skills package are intentionally separate so the same evidence-first workflow can travel across agent hosts.
