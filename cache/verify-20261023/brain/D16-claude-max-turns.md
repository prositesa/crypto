# D16 Claude: max-turns value (1 or 2)

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 415, 1474
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **VERIFIED**

## Question

Is `--max-turns 1` enough for a schema answer, or must it be 2?

## Answer

It must be 2. The answer is returned through a `StructuredOutput` tool call (a tool round trip), and the CLI exits with an error when the turn limit is reached. The O2 capture confirms it: success had num_turns 2; the unsatisfiable schema with --max-turns 2 ended error_max_turns (REPO captures/claude/README.md). With 2 there is no in-call retry; the program's own repair call (C24, episode.max_repair = 1) handles an invalid answer.

## Sources (accessed 2026-10-23)

- https://code.claude.com/docs/en/agent-sdk/structured-outputs
  - quote: "the agent calls `StructuredOutput` again, so your stream can hold several calls for one query."
- https://code.claude.com/docs/en/cli-reference
  - quote: "Limit the number of agentic turns (print mode only). Exits with an error when the limit is reached."

## Plan impact

Line 415 `--max-turns <1or2>` becomes `--max-turns 2` (the B5 claude spec argv); line 1474 settled.
