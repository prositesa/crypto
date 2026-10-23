# D13 Claude CLI production flags exist

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 415, 1471
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **VERIFIED**

## Question

Does the official Claude Code CLI reference list every flag of the line-415 command, and is `--bare` really unusable with a subscription login?

## Answer

Yes. The reference lists -p, --output-format, --verbose, --json-schema, --model, --system-prompt-file, --tools, --disallowedTools, --strict-mcp-config, --settings, --permission-mode dontAsk, --permission-prompts none (v2.1.259 or later), --no-session-persistence, --disable-slash-commands and --max-turns; --restricted exists (v2.1.248 or later). `--tools` does not remove MCP tools, which is why `--disallowedTools "mcp__*"` is paired with it. The headless page says bare mode does not use the subscription login, so "NEVER --bare" is right. The docs describe the current release; the O2 capture showed 2.1.292 accepts the full set.

## Sources (accessed 2026-10-23)

- https://code.claude.com/docs/en/cli-reference
  - quote: "The flag doesn't affect MCP tools; to deny those too, use `--disallowedTools "mcp__*"`. ... Requires Claude Code v2.1.259 or later"
- https://code.claude.com/docs/en/headless
  - quote: "because bare mode doesn't use your subscription login"

## Plan impact

None.
