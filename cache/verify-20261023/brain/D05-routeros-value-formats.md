# D05 RouterOS 7.24.5: value formats (sizes, times, signals)

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 212, 271-272
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **VERIFIED**

## Question

Which value formats do memory-high/memory-max, the time properties and stop-signal take on 7.24?

## Answer

memory-high and memory-max are numbers in bytes (memory-max not below 1 MB since 7.23). restart-interval, stop-time, healthcheck-interval, healthcheck-timeout and healthcheck-start-period are `time` values (example `10s`). restart-policy is no | on-failure | always; healthcheck-retries is a number; start-on-boot, logging and stop-on-unhealthy are booleans. stop-signal is an enum whose names are `15-SIGTERM` and so on, mapped to 15; whether the bare number `15` is accepted is not stated. cpu-list is D06.

## Sources (accessed 2026-10-23)

- https://manual.mikrotik.com/docs/7.24/cli-reference/container/
  - quote: "restart-interval time user string cpu-list multi { cpu: enum } memory-high num memory-max num"
- https://manual.mikrotik.com/docs/7.24/containers/
  - quote: "memory-high ( int ; Default: ) RAM usage limit in bytes for a specific container"

## Plan impact

None required. BR5's byte values and `30s`/`45s`/`300s` forms match the docs. If inspect refuses `stop-signal=15`, write `stop-signal=15-SIGTERM`. Line 212 is settled except cpu-list.
