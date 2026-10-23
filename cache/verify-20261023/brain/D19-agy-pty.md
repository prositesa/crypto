# D19 agy: does `agy -p` need a PTY

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 416, 1479
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **VERIFIED**

## Question

Does `agy -p` need a PTY for stdout?

## Answer

No. The headless page describes runs in a non-interactive environment with no terminal (CI), with the response on stdout and diagnostics on stderr. The O2 capture ran agy with stdin /dev/null and pipes: "io_mode pipe ... works; no PTY needed" (REPO .cache/brain-design/captures/agy/README.md).

## Sources (accessed 2026-10-23)

- https://antigravity.google/docs/cli/headless
  - quote: "In a non-interactive environment with no terminal (for example, CI), a run that isn't already authenticated exits with an `authentication required` error"

## Plan impact

Line 416 "io_mode may need a PTY (THIRD-PARTY; O2 decides)" becomes io_mode pipe; line 1479 settled.
