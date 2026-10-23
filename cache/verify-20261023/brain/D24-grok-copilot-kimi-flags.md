# D24 Grok, Copilot, Kimi: flag names

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 418-420, 1484
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **VERIFIED**

## Question

Do the flags in the grok_cli, copilot_cli and kimi_cli rows exist?

## Answer

Copilot: -p, -s/--silent, --output-format json, --no-ask-user, --deny-tool with the kinds shell, write, read, url and memory, --disable-builtin-mcps, --no-custom-instructions, COPILOT_HOME, COPILOT_AUTO_UPDATE=false and `copilot login --device-code` are all documented. Grok: --no-auto-update, --cwd, -p, --output-format json, -m, --max-turns, --disable-web-search, --no-subagents, --no-plan, --disallowed-tools and `grok login --device-auth` are documented; --json-schema is not on the reference pages but worked in the O2 grok capture at 1.0.52; GROK_DISABLE_AUTOUPDATER and GROK_MEMORY are not documented. Kimi: -p, --output-format stream-json (only with --prompt), `kimi login` (device code), KIMI_DISABLE_TELEMETRY and KIMI_CODE_NO_AUTO_UPDATE are documented. The pages describe current releases, not the pins.

## Sources (accessed 2026-10-23)

- https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference
  - quote: "Disable all built-in MCP servers (currently: `github-mcp-server`). ... Disable loading of custom instructions from `AGENTS.md` and related files."
- https://docs.x.ai/build/cli/headless-scripting
  - quote: "pass `--no-auto-update` (e.g. `grok --no-auto-update -p "..."`) to skip background update checks"
- https://www.kimi.com/code/docs/en/kimi-code-cli/reference/kimi-command.html
  - quote: "Set the non-interactive output format; supports `text` and `stream-json`. Can only be used with `--prompt`; defaults to `text`"
- https://www.kimi.com/code/docs/en/kimi-code-cli/configuration/env-vars.html
  - quote: "Fully disable the update preflight: no check, background install, or prompt."

## Plan impact

None to the argv. For Grok, the documented auto-update switches are `--no-auto-update` (already passed) and `[cli] auto_update = false` in ~/.grok/config.toml; GROK_DISABLE_AUTOUPDATER is harmless but undocumented. Pinned-version `--help` captures for Copilot 1.0.95 and Kimi 2.1.1 are still owed.
