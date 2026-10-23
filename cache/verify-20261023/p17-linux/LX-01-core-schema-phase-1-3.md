# LX-01 Whether Phase 1-3 defines a core schema for the service to open

- Plan line(s): .cache/linux-design/PLAN.md :402, :735
- Plan text: :402 "If Phase 1-3 defines no core schema to open, open and grade only: UNVERIFIED, the engineer checks."
- Question: Is there a core.db schema (tables, migrations) the L8 service must open?
- Answer: A repository fact, not a web fact. REPO src/trader/store/__init__.py:9-10 (this worktree, 2026-10-23): "No schema, repository, migration, audit chain or backup exists yet."
- Sources: none (no public source can settle this; see the verdict).
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (repository fact; the REPO read says no schema exists today)
- What it changes in the plan: None; L8's fallback "open and grade only" applies until a phase adds the schema.
