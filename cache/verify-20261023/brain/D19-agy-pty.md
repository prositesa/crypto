# D19 agy: does `agy -p` need a PTY

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 416, 1479
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23); review corrections applied 2026-10-23 (see the last section)
- Verdict: **VERIFIED (REPO capture; docs consistent)**

## Question

Does `agy -p` need a PTY for stdout?

## Answer

No. The evidence is the O2 capture, which ran agy with stdin /dev/null and pipes: "io_mode pipe (stdin /dev/null) works; no PTY needed" (REPO .cache/brain-design/captures/agy/README.md).

The official headless page is consistent with this but only implies it. It describes output for a program instead of a terminal UI, puts the response on stdout and diagnostics on stderr, and describes a CI case with no terminal in which an unauthenticated run exits with an error. It does not state outright that no TTY is needed.

## Sources (accessed 2026-10-23)

- REPO .cache/brain-design/captures/agy/README.md (O2 capture of 2026-10-15)
  - "io_mode pipe (stdin /dev/null) works; no PTY needed."
- https://antigravity.google/docs/cli/headless
  - quote: "In a non-interactive environment with no terminal (for example, CI), a run that isn't already authenticated exits with an `authentication required` error"
  - quote: "The response goes to `stdout`."

## Plan impact

Line 416 "io_mode may need a PTY (THIRD-PARTY; O2 decides)" becomes io_mode pipe. Line 1479 is settled.

## Review correction 2026-10-23

- REAL (reviewer, info; evidence label only, verdict unchanged): the headless-docs quote is about authentication in CI and only implies that runs work without a TTY. The verdict therefore rests on the REPO capture and now reads "VERIFIED (REPO capture; docs consistent)".
- Original bytes: pre-review/D19-agy-pty.md.
