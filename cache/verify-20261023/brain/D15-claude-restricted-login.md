# D15 Claude: does --restricted keep the subscription login

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 415, 1473
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **NOT WEB-VERIFIABLE (needs one O2 call with --restricted under the signed-in CLAUDE_CONFIG_DIR)**

## Question

Does `--restricted` keep the claude.ai subscription login?

## Answer

The docs list what restricted mode changes (removes command-running tools and WebFetch, confines file tools, loads only managed settings and --settings, refuses bypassPermissions and cloud sessions) and say nothing about authentication; by contrast they state that bare mode does not use the subscription login. The O2 captures did not include a --restricted call.

## Sources (accessed 2026-10-23)

- https://code.claude.com/docs/en/cli-reference
  - quote: "loads only managed settings and `--settings`, refuses `bypassPermissions` ... Requires Claude Code v2.1.248 or later"
- https://code.claude.com/docs/en/headless
  - quote: "bare mode doesn't use your subscription login"

## Plan impact

None; keep "add `--restricted` only if O2 shows it keeps the subscription login". One extra O2 call is still owed.
