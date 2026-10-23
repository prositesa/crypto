# F27 nice 19 and SCHED_IDLE honoured inside the RouterOS container

| Field | Value |
|---|---|
| Verdict | NOT WEB-VERIFIABLE (needs the P3 benchmark kit on the router) |
| Plan line(s) | P12 PLAN:1403, 1499 (nice/SCHED_IDLE part) |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Does the RouterOS container honour nice and SCHED_IDLE for lab work?

## Answer

MikroTik's container page documents cpu-list, memory-high and memory-max only; it says nothing about nice, priorities or scheduling classes.

## Sources (official only, unless labelled)

1. https://help.mikrotik.com/docs/spaces/ROS/pages/84901929/Container
   - Note: page searched for scheduling, nice and priority: no text
   - Accessed: 2026-10-23

## What it changes in the plan

None.
