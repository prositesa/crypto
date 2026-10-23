# D12 Claude 2.1.292 Bun binary SIGILL on the CCR2116 (issue #79425)

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 66, 86, 1470
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **CONTRADICTED**

## Question

Does issue #79425 show that the Claude 2.1.292 Bun binary SIGILLs on ARMv8.0 cores such as the CCR2116?

## Answer

No. Issue #79425 reports an illegal-instruction crash of Claude Code from 2.1.140 on ARM64 Linux under Apple Virtualization Framework on an ARM Neoverse V2 CPU, not on ARMv8.0 cores; a bot closed it as stale (not planned) with no fix. The CCR2116 has an AL73400, 16 ARM 64-bit cores at 2000 MHz. Claude 2.1.292 already ran on the router: O2 capture S01 succeeded in 3.15 s (REPO .cache/brain-design/captures/claude/README.md), and AMENDMENT 3 (line 1516) records measured calls.

## Corrected fact

#79425 concerns Neoverse V2 under Apple Virtualization Framework (closed as stale, no fix), not ARMv8.0 cores; Claude 2.1.292 runs on the CCR2116 (O2 capture 2026-10-15).

## Sources (accessed 2026-10-23)

- https://github.com/anthropics/claude-code/issues/79425
  - quote: "Illegal instruction crash on ARM64 Linux in Apple Virtualization Framework (AVF) — embedded Bun runtime incompatible ... Closing for now — inactive for too long."
- https://manual.mikrotik.com/hardware/ccr2116-12g-4s-plus/
  - quote: "Architecture ARM 64bit CPU AL73400 CPU core count 16 CPU nominal frequency 2000 MHz"

## Plan impact

Line 66 ("may SIGILL on ARMv8.0 cores (issue #79425)"), line 86 (O3 "Claude 2.1.292 smoke (SIGILL)") and line 1470 ("the O3 smoke test. Fallback: none known") are settled by the O2 capture: 2.1.292 runs on the router. A NEW Claude pin still needs its own smoke call on the router before it is accepted.
