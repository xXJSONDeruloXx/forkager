# forkager documentation

Research snapshot: 2026-08-04.

This directory is the implementation handoff for an agent-first fork-network explorer. The project is deliberately starting with a written contract because the difficult part is not making one GitHub comparison request; it is defining useful, honest semantics across a large, partially visible network.

## Read in this order

1. [North star](north-star.md) — the user problem, boundaries, vocabulary, and success criteria.
2. [Competitive analysis](competitive-analysis.md) — what already exists, how it works, and what to adopt or avoid.
3. [Architecture notes](architecture-notes.md) — API choices, comparison semantics, output shape, caching, and failure modes.
4. [Roadmap](roadmap.md) — staged delivery with explicit exit criteria.
5. [Implementation checklist](implementation-checklist.md) — concrete work items and test coverage.
6. [Research log](research-log.md) — source snapshots, research method, and handoff assumptions.

## The one-sentence product thesis

**forkager** should make the GitHub fork network behave like a searchable, drillable corpus of prior art without requiring a full local clone up front.

## Current status

- Research and repository scaffold: complete.
- Runtime implementation: initial CLI and Agent Skills slice complete; local-project validation in progress.
- Remote repository: [xXJSONDeruloXx/forkager](https://github.com/xXJSONDeruloXx/forkager).
- GitHub writes: intentionally out of scope.
