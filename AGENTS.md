# forkager implementation context

Before writing implementation code, read the documents in this order:

1. docs/north-star.md
2. docs/competitive-analysis.md
3. docs/architecture-notes.md
4. docs/roadmap.md
5. docs/implementation-checklist.md

The core contract is API-first, lazy, read-only, and agent-friendly:

- Do not clone every fork during an initial scan.
- Keep discovery, branch inventory, comparison, and deep inspection separate so an agent can pay for depth only when it needs it.
- Emit stable JSON with exact repository, ref, commit SHA, merge-base, and source URLs.
- Treat ahead/behind counts as commit-graph facts, not as a substitute for code diff size or usefulness.
- Preserve uncertainty and truncation states in output; never silently turn an unavailable comparison into “in sync.”
- Keep GitHub writes out of the MVP.

When implementation choices are unclear, use the architecture notes and competitive analysis to preserve the north star, then update the docs with the decision and its tradeoffs.
