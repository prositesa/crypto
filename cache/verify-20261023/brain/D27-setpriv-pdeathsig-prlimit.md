# D27 setpriv --pdeathsig and prlimit in the RouterOS container

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 408, 1485
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **NOT WEB-VERIFIABLE (needs container check C12 on the router)**

## Question

Do `setpriv --pdeathsig KILL` and `prlimit` work in the RouterOS container?

## Answer

Flags documented: setpriv --pdeathsig keep|clear|<signal> and --no-new-privs; prctl(2): the "parent" is the THREAD that created the process; the setting survives execve, is cleared in a fork child, and is cleared when executing a set-user-ID, set-group-ID or capability binary. The O2 codex captures ran under the exact wrapper and the flags were accepted (REPO captures/codex/README.md item 4); whether the signal really fires when the runner dies needs C12.

## Sources (accessed 2026-10-23)

- https://man7.org/linux/man-pages/man1/setpriv.1.html
  - quote: "Keep, clear or set the parent death signal."
- https://man7.org/linux/man-pages/man2/PR_SET_PDEATHSIG.2const.html
  - quote: "The "parent" in this case is considered to be the thread that created this process."

## Plan impact

Design caveat for B6/B10 (CallSpawner) and the AMENDMENT 6 attestd root spawn helper: spawn from a long-lived thread (the event-loop thread), never a short-lived worker thread, or the child is killed when that thread exits; the CLI binaries must not be setuid/setgid/capability files. C12 should spawn through the real call path.
