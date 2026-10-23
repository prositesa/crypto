# D14 Claude: `--tools ""` with --json-schema and --system-prompt-file

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 415, 1472
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **NOT WEB-VERIFIABLE (needs a live call; already done by O2 capture S01 on 2026-10-15)**

## Question

Does `--tools ""` still allow --json-schema structured output with --system-prompt-file?

## Answer

The docs explain the mechanism (structured output is a `StructuredOutput` tool that Claude Code adds to the session) but do not state the combination. It was settled on the router: O2 capture S01 with the full production flags shows init tools ["StructuredOutput"], result success and a structured_output (REPO .cache/brain-design/captures/claude/s01-schema-valid.txt).

## Sources (accessed 2026-10-23)

- https://code.claude.com/docs/en/agent-sdk/structured-outputs
  - quote: "Claude Code adds this tool to the session, and the agent calls it to return its answer."
- https://code.claude.com/docs/en/cli-reference
  - quote: "Restrict which built-in tools Claude can use. Use `""` to disable all"

## Plan impact

Line 415's "the combination with `--tools ""` is UNVERIFIED until O2" and line 1472 are settled by the REPO capture.
