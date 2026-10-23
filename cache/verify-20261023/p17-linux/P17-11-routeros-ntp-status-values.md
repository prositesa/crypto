# P17-11 /system/ntp/client status values

- Plan line(s): .cache/p17-design/PLAN.md :1573, :1858
- Plan text: :1573 "wait up to 120 s for /system/ntp/client status "synchronized" (value names UNVERIFIED, settled by RS0)"
- Question: What values can /system/ntp/client status take in RouterOS 7.24?
- Answer: stopped, waiting, synchronized, using-local-clock.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/cli-reference/system/ntp/client/
    Quote: "status enum (stopped | waiting | synchronized | using-local-clock)"
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: None: start-trader.rsc waits for status="synchronized"; it must treat using-local-clock as NOT synchronized.
