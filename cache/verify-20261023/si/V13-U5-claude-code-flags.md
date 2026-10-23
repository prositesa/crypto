# V13: Claude Code lockdown flags exist

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3378, 1344
- Unverified item: U5
- Access date: 2026-10-23

## Question
Do the Claude Code flags of line 1344 exist (--setting-sources, --safe-mode, --strict-mcp-config, --tools, --permission-prompts none, --no-session-persistence)?

## Answer
Yes, all six are in the current Claude Code CLI reference. --permission-prompts needs v2.1.259 or later; --no-session-persistence is print mode only. --safe-mode keeps built-in tools (WebFetch and WebSearch included), so web tools are off only through --tools; --tools does not cover MCP tools (hence --strict-mcp-config with an empty config). Also documented: --restricted (v2.1.248+), which removes command and code tools and WebFetch unless named and loads only managed settings and --settings. The pinned 2.1.292 is newer than every version gate quoted; SI19 still captures --help on 2.1.292.

## Sources (official, accessed 2026-10-23)
- https://code.claude.com/docs/en/cli-reference (--safe-mode row): "Authentication, model selection, built-in tools, and permissions work normally"
- https://code.claude.com/docs/en/cli-reference (--setting-sources row): "Comma-separated list of setting sources to load"
- https://code.claude.com/docs/en/headless : "The --permission-prompts flag requires Claude Code v2.1.259 or later."

## Verdict
VERIFIED

## What it changes in the plan
No correction. Optional for SI19: evaluate --restricted as a stronger documented lockdown for coder sessions.

## Review correction (2026-10-23)
The cli-reference quote joined two table rows with '...'; it is now two quotes, each labelled with its flag (both re-checked on the page). Verdict unchanged. Original file: pre-review/V13-U5-claude-code-flags.md.
