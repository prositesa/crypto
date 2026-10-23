# D26 Grok, Copilot, Kimi logout commands

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 1460
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **VERIFIED**

## Question

Which commands sign out Grok, Copilot and Kimi?

## Answer

Grok: the subcommand `grok logout` (signs out and clears cached credentials). Copilot: the interactive slash command `/logout`; no `copilot logout` shell subcommand is documented; without a system credential store the token is a plain-text file under ~/.copilot or COPILOT_HOME. Kimi: the interactive `/logout`, or delete `credentials/<name>.json` under ~/.kimi-code (KIMI_CODE_HOME); `/logout` does not clear MCP credentials (credentials/mcp/).

## Sources (accessed 2026-10-23)

- https://docs.x.ai/build/cli/reference
  - quote: "`grok logout` | Sign out and clear cached credentials"
- https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference
  - quote: "If a credential store is not found, the token is stored in a plain text configuration file under `~/.copilot/`"
- https://www.kimi.com/code/docs/en/kimi-code-cli/configuration/data-locations.html
  - quote: "Run `/logout`, or delete the corresponding `credentials/<name>.json`"

## Plan impact

Q12 (line 1460): the commands are now known: `grok logout`; Copilot and Kimi have only the interactive `/logout`. Removing their config dirs (COPILOT_HOME, ~/.kimi-code/credentials) remains a valid non-interactive way; for Kimi also remove credentials/mcp/ if MCP was ever used.
