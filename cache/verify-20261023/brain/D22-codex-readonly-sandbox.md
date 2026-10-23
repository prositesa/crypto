# D22 Codex: does the read-only sandbox start in the container

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 1245, 1483
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **NOT WEB-VERIFIABLE (needs O2 codex case 2, one model call, on the router; BLOCKED since 2026-10-15 per captures/codex/README.md)**

## Question

Can Codex's read-only sandbox start inside the RouterOS container?

## Answer

The docs say the Linux sandbox uses `bwrap` from PATH or a bundled helper that needs unprivileged user-namespace creation, and that Codex shows a startup WARNING when neither works. The router has no bubblewrap (plan decision) and nested user namespaces are unavailable (line 66), so the sandbox most likely cannot be set up; whether Codex then still runs, and the exact warning text, need the router.

## Sources (accessed 2026-10-23)

- https://learn.chatgpt.com/docs/sandboxing
  - quote: "that helper requires support for unprivileged user namespace creation ... Codex surfaces a startup warning when bwrap is missing"

## Plan impact

Line 1245 "SANDBOX_UNAVAILABLE disables it (C14)": the classifier must recognise the startup warning text (a warning, not necessarily a non-zero exit); capture it in O2 case 2.
