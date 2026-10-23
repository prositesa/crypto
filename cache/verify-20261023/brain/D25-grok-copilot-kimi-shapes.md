# D25 Grok, Copilot, Kimi: JSON shapes, exit codes, quota and sign-in texts

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 1484
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **NOT WEB-VERIFIABLE (needs O2 captures of Copilot 1.0.95 and Kimi 2.1.1 on the router)**

## Question

What JSON shapes, exit codes and quota/sign-in texts do Grok, Copilot and Kimi produce at the pins?

## Answer

The docs give only the framing: Copilot json is JSONL, Grok json is one object at the end, Kimi stream-json is one JSON object per stdout line. Exit codes and quota texts are undocumented (Kimi documents exit codes only for `kimi login`). Grok 1.0.52 was captured on the router on 2026-10-15 (REPO captures/grok/); Copilot was NOT captured and Kimi has no capture folder.

## Sources (accessed 2026-10-23)

- https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-programmatic-reference
  - quote: "With `json`, the CLI emits JSONL (one JSON object per line)"
- https://docs.x.ai/build/cli/headless-scripting
  - quote: "`json`: one JSON object at the end"
- https://www.kimi.com/code/docs/en/kimi-code-cli/reference/kimi-command.html
  - quote: "each line on stdout is a JSON object"

## Plan impact

None; B13/B14 classifier acceptance still waits for the Copilot and Kimi captures.
