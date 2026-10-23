# D12 Claude 2.1.292 Bun binary SIGILL on the CCR2116 (issue #79425)

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 66, 86, 1470
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23); review corrections applied 2026-10-23 (see the last section)
- Verdict: **CONTRADICTED**

## Question

Does issue #79425 show that the Claude 2.1.292 Bun binary SIGILLs on ARMv8.0 cores such as the CCR2116?

## Answer

No. Issue #79425 is titled "Illegal instruction crash on ARM64 Linux in Apple Virtualization Framework (AVF)". It reports that Claude Code from 2.1.140 on, with its embedded Bun runtime, crashes with an illegal instruction on an ARM Neoverse V2 CPU (the CPU the issue states) under Apple Virtualization Framework. The github-actions bot labelled it stale and closed it as "not planned" without a fix.

The issue does not establish a SIGILL on the CCR2116. The official CCR2116 page gives only "ARM 64bit", CPU AL73400, 16 cores and 2000 MHz. It does not name the core class, so the web neither confirms nor refutes that the CCR2116 has ARMv8.0 cores.

The pinned Claude 2.1.292 is proven on the router. O2 capture S01 succeeded (exit 0) in 3.15 s (REPO .cache/brain-design/captures/claude/README.md), and AMENDMENT 3 (line 1516) records measured calls.

## Corrected fact

#79425 concerns a Neoverse V2 under AVF and does not establish a SIGILL on the CCR2116. The pinned 2.1.292 is proven by the O2 capture of 2026-10-15. The issue shows that newer embedded Bun builds can SIGILL on some ARM64 CPUs, so every new Claude pin keeps its own smoke call on the router.

## Sources (accessed 2026-10-23)

- https://github.com/anthropics/claude-code/issues/79425
  - quote: "Illegal instruction crash on ARM64 Linux in Apple Virtualization Framework (AVF) — embedded Bun runtime incompatible ... Closing for now — inactive for too long."
- https://manual.mikrotik.com/hardware/ccr2116-12g-4s-plus/
  - quote: "Architecture ARM 64bit CPU AL73400 CPU core count 16 CPU nominal frequency 2000 MHz"

## Plan impact

- Line 66 ("may SIGILL on ARMv8.0 cores (issue #79425)"), line 86 (O3 "Claude 2.1.292 smoke (SIGILL)") and line 1470 ("the O3 smoke test. Fallback: none known") are settled for the 2.1.292 pin by the O2 capture: 2.1.292 runs on the router.
- A NEW Claude pin still needs its own smoke call on the router before it is accepted.

## Review correction 2026-10-23

- REAL (reviewer, low; wording only, verdict unchanged): the first version said the issue was "on an ARM Neoverse V2 CPU, not on ARMv8.0 cores". That could be read as a claim about the router's core class, which no official page states. Rephrased as above.
- The issue facts were re-checked on 2026-10-23: the title, versions 2.1.140 and later, the Neoverse V2 CPU as the issue states it, and the closure as not planned by the github-actions bot after a stale label. The per-pin router smoke call is kept.
- Original bytes: pre-review/D12-claude-bun-sigill.md.
