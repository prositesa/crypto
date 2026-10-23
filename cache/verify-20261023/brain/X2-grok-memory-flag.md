# X2 Incidental: Grok memory switch

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 66, 418 (not marked UNVERIFIED)
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **STILL UNVERIFIED**

## Question

Is `--no-memory` deprecated in favour of GROK_MEMORY=0?

## Answer

The current Grok reference lists `--no-memory` as a live "disable a feature" flag and `--experimental-memory` as the opt-in for cross-session memory; GROK_MEMORY is not documented. The pinned 1.0.52 may differ; the O2 grok capture ran with GROK_MEMORY=0.

## Sources (accessed 2026-10-23)

- https://docs.x.ai/build/cli/reference
  - quote: "`--no-plan`, `--no-subagents`, `--no-memory`, `--disable-web-search` | Disable a feature for this session ... `--experimental-memory` | Enable cross-session memory"

## Plan impact

Optional: pass `--no-memory` too if 1.0.52 `--help` lists it (memory is opt-in in the current docs).
