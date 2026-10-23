# V43: Codex exec --json rate-limit fields

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3398, 1422
- Unverified item: U25
- Access date: 2026-10-23

## Question
Does codex exec --json expose the 5-hour and weekly used_percent?

## Answer
The official non-interactive page lists the event types and a usage object (token counts) but no rate-limit fields.

## Sources (official, accessed 2026-10-23)
- https://learn.chatgpt.com/docs/non-interactive-mode : "Event types include thread.started, turn.started, turn.completed, turn.failed, item.*, and error."

## Verdict
STILL UNVERIFIED

## What it changes in the plan
No correction. The plan's fallback (counted ledger only) is what the official docs support; the SI19 probe decides.
