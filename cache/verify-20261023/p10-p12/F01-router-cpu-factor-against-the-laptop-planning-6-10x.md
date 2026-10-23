# F01 Router CPU factor against the laptop (planning 6-10x)

| Field | Value |
|---|---|
| Verdict | NOT WEB-VERIFIABLE (needs the router benchmark; already measured in P10 AMENDMENT 1, which settles it) |
| Plan line(s) | P10 PLAN:283, 659, 2293, 2415; P12 PLAN:1499 (per-core speed part) |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Is the CCR2116 router about 6-10x slower per core than the laptop for this Python workload?

## Answer

The web cannot settle a CPython-on-this-router ratio. The official MikroTik page confirms the hardware the factor refers to: Annapurna Labs AL73400, 16 cores at 2000 MHz, ARM 64-bit, 16 GB RAM. The plan's own AMENDMENT 1 (P10 PLAN:2447-2449, lane P0-1, measured 2026-10-15 on the router) already replaced the planning factor: 5.0-6.3x for JSON decode and float features, 9-15x for websockets per-message receive.

## Sources (official only, unless labelled)

1. https://mikrotik.com/product/ccr2116_12g_4splus
   - Quote (words: 19): "CPU AL73400; CPU core count 16; CPU nominal frequency 2000 MHz; Architecture ARM 64bit; Size of RAM 16 GB"
   - Note: specification table, rendered as label/value pairs
   - Accessed: 2026-10-23

## What it changes in the plan

None from the web. Read section 4 and 8 CPU figures with AMENDMENT 1's measured factors (decode 5.0-6.3x, WebSocket receive 9-15x); the 6-10x lines (P10 PLAN:283, 659, 2293) are historical.
