# LX-03 Value formats of times and memory sizes in /container/add and /container/set

- Plan line(s): .cache/linux-design/PLAN.md :652, :678
- Plan text: :678 "The value formats of the times and memory sizes are UNVERIFIED."
- Question: Which types do R3's memory, time and policy values have in RouterOS 7.24?
- Answer: 7.24 CLI reference: memory-high, memory-max, swap-max are num (the manual: bytes; its /container/config example writes 200M); restart-interval, stop-time and healthcheck-interval/-timeout/-start-period/-start-interval are time (manual examples 10s and 00:01:00); healthcheck-retries num; restart-policy no | on-failure | always; stop-on-unhealthy bool; stop-signal 1..31 (15 = SIGTERM). R3's byte integers and 30s/45s/5s/300s fit. The 7.26 manual adds that when both a global (/container/config) and a per-container memory limit are set, the lower applies.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/cli-reference/container/
    Quote: "restart-policy enum (no | on-failure | always) restart-max-count num restart-interval time"
  - https://manual.mikrotik.com/docs/7.24/containers/
    Quote: "memory-high ( int ; Default: ) RAM usage limit in bytes for a specific container"
  - https://manual.mikrotik.com/docs/containers/
    Quote: "if both a per-container and a global limit are set, the lower value applies (this works both ways)."
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: R3 stands. R0 adds /container/config print: a global memory-high or memory-max below 6442450944 / 8589934592 would cap trader-vps (7.26 manual text; confirm on 7.24.5).
