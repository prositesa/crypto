# V15: Copilot, Grok, Kimi, Gemini lockdown flags

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3378
- Unverified item: U5
- Access date: 2026-10-23

## Question
Do Copilot, Grok, Kimi and Gemini CLIs have flags that turn off project settings, hooks, MCP and web tools?

## Answer
Partly documented. Copilot: --disable-builtin-mcps, --disable-mcp-server, --available-tools, --excluded-tools, --deny-tool, --no-custom-instructions, --deny-url. Grok Build: --tools, --disallowed-tools, --allow/--deny, --sandbox. Gemini: --allowed-mcp-server-names and --extensions, but no documented flag that skips GEMINI.md, project settings or hooks. Kimi Code: no documented flag for MCP, project config or web tools (only --skills-dir).

## Sources (official, accessed 2026-10-23)
- https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference : "Disable loading of custom instructions from AGENTS.md and related files."
- https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/cli-reference.md : "If not provided, all extensions are enabled"
- https://docs.x.ai/build/cli/reference : "--tools <LIST>, --disallowed-tools <LIST> | Allow or remove built-in tools"
- https://moonshotai.github.io/kimi-code/en/reference/kimi-command.html : "Run a single prompt non-interactively and stream the Assistant output to stdout."

## Verdict
STILL UNVERIFIED

## What it changes in the plan
No text change. Expect SI19 to find no full lockdown for Gemini and Kimi; under the plan's rule they then review only.
