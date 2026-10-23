# P17-05 arm64 latency of RiskEngine.evaluate for a manual intent

- Plan line(s): .cache/p17-design/PLAN.md :1079, :1688, :1884
- Plan text: :1079 "the arm64 latency probe of evaluate on a manual intent is recorded, UNVERIFIED target <= 10 ms p99"
- Question: Does evaluate() on a manual intent stay at or under 10 ms p99 on the CCR2116's arm64 CPU (P4 bench about 2.5 ms on x86_64)?
- Answer: A measurement of our own code on the router's CPU; no public source can give it.
- Sources: none (no public source can settle this; see the verdict).
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (needs the FN6 arm64 probe)
- What it changes in the plan: None.
