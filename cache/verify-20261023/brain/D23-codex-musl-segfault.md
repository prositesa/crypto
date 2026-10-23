# D23 Codex: musl segfault #14474 at 0.162.1

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 1245, 1483
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **NOT WEB-VERIFIABLE (needs O2 codex case 2 on 0.162.1 on the router)**

## Question

Does the arm64 musl segfault of issue #14474 still affect Codex 0.162.1?

## Answer

Unknown from the web: #14474 is OPEN, reported on 0.114.0 (bisected as a regression after 0.113.0) with the aarch64 musl binary in an Incus container on a Raspberry Pi; no fix or fixed version is recorded. O2 ran only status, version and invalid-flag cases, which exited normally.

## Sources (accessed 2026-10-23)

- https://github.com/openai/codex/issues/14474
  - quote: "Linux arm64: bundled codex-linux-arm64 musl binary segfaults with SEGV_ACCERR (exit 139)"

## Plan impact

None; O2 case 2 decides. Exit 139 maps to CLI_ERROR.
