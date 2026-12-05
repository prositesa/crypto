# Simplification baseline for every phase (shared by Claude and Codex)

User decision SIMPLIFY-ALL-PHASES-BASELINE-20261124 («اكتب لكوديكس ... مو شرط احد فيكم يمسكها لكن تكونون اثنينكم لنفس البينه»): nobody owns this in advance; whichever assistant the user assigns to a phase applies THIS baseline, so both work the same way. It applies SIMPLIFY-SELF-TAMPER-FENCES-20261119, LEGENDARY-HOME-ROUTER-20261120, SPEEDUP-13-TO-CODEX-20261123 and SPEEDUP-PATH-ITEMS-20261123 to all phases.

## Keep (real risk outside the program)

- Money limits: position size, leverage, loss limits, the judge's risk calculation.
- Freshness: approval validity 30 s (APPROVAL-VALIDITY-30S), guard facts 10 s (GUARD-AGE-10S), no trade on stale market data.
- Durability: a trade counts only after its durable commit; recovery after restart; reconciliation with the exchange.
- Races between operations, external/exchange data validation, AI health (AI-HEALTH-*), kill switch, secrets/vault, LIVE only with the user's word.

## Remove (the program distrusting itself)

- In-process self-tamper fences: checks that our own functions, classes, Code/globals/closures, descriptors or module aliases were not replaced while running; defining-completion censuses; issued-capsule registries used only to detect self-replacement.
- Their donor/counterfeit/replacement tests (retire them together with the fence; keep any genuine behaviour assertion as a plain test).
- Re-verifying what the same owner just wrote in the same job.

## Simplify (same protection, less work)

- Validate authenticated data once at its boundary and reuse it within the same job/owner (decode once, join once, one read).
- Verified checkpoints instead of whole-history replays; incremental verification after the owner's own confirmed commit.
- Measure before changing (NO GUESSING); each change gets a causal control and one mutant.

## Per phase

- Phase 5: wave B (in progress).
- Phase 6: remove the same self-tamper fences from the Phase 6 code already written (canary, SI9 and the rest) with their tests.
- Phases 7-20: revise each PLAN before its code is written: strip self-tamper requirements and over-heavy acceptance items, keep the real protections above; the revised plan items go to the user for approval.
- Phases 1-4: closed; touched only where wave B already simplifies shared code.
