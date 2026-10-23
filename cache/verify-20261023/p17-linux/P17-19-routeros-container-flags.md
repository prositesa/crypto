# P17-19 The running and stopped flag names in /container find

- Plan line(s): .cache/p17-design/PLAN.md :1856
- Plan text: :1856 "the running and stopped flag names in find;"
- Question: Which flags does /container have in RouterOS 7.24?
- Answer: S stopped, N starting, R running, T stopping, E downloading/extracting, D deleting, F download/extract failed, C starting-with-healthcheck, H healthy, U unhealthy. The manual's own alert script uses /container find where unhealthy.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/cli-reference/container/
    Quote: "S stopped N starting R running T stopping E downloading/extracting D deleting F download/extract failed"
  - https://manual.mikrotik.com/docs/7.24/containers/
    Quote: "Flags: S - STOPPED, R - RUNNING, H - HEALTHY"
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: watch.rsc and the start/stop scripts may use running, stopped, healthy and unhealthy in find; the transitional flags (starting, stopping, starting-with-healthcheck, downloading/extracting) must read as "not yet", not as a failure.
