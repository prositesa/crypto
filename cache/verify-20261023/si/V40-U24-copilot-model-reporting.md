# V40: Copilot reports the underlying model

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3397
- Unverified item: U24
- Access date: 2026-10-23

## Question
Does Copilot CLI report the underlying model (reviewer independence)?

## Answer
The official command reference documents --model (with 'auto' letting Copilot pick) and --output-format json, but no flag or output field that reports the model used.

## Sources (official, accessed 2026-10-23)
- https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference : "Pass auto as the value to let Copilot pick the best available model automatically."

## Verdict
NOT WEB-VERIFIABLE (needs the SI20 probe on the pinned version)

## What it changes in the plan
No correction. Suggest SI20 pins an explicit --model (never auto) so independence does not rest on reporting alone.
