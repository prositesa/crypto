# Fraction reference oracles (lane P0-5 drafts for Phases 10-11)

Plan L10: "Expected golden files come from independent reference implementations under tests/ (a Fraction
re-evaluator, a Fraction ranker, Binance's own liquidation formula) ... Never blessed from product output."
These are the scratch drafts. Each is one stdlib-only module with its own self-test; nothing reads a clock, a float is
refused as input, and every comparison is exact (fractions.Fraction).

| module | target in the tree | self-test | result (final run) |
|---|---|---|---|
| `fraction_eval.py` | `tests/unit/trigger/oracles/fraction_eval.py` (OP6; used by OP11, OP13) | `C:/Python314/python.exe -I fraction_eval.py` | **58 checks, ALL PASS** (5.9 s) |
| `ranker.py` | `tests/unit/scanner/oracles/ranker.py` (OP7, OP9) | `C:/Python314/python.exe -I ranker.py` | **33 checks, ALL PASS** |
| `liquidation_oracle.py` | `tests/unit/position/` (OP15; the P4 R4 goldens can use it too) | `C:/Python314/python.exe -I liquidation_oracle.py` | **36 checks, ALL PASS** |

The FX-3 self-test (`../fixtures/fx3/pump_shapes.py`, 31 checks, ALL PASS) also drives `fraction_eval.py` on
eight scripted pump shapes.

## fraction_eval.py: the trigger re-evaluator (TV v1, plan 6.6 and 6.6b)

- Exact from raw events: PRICE_CROSS, PRICE_LEVEL, RETURN (BPS and SIGMA), VOLUME_RATIO, TAKER_IMBALANCE, SPREAD
  (strict top only), FUNDING, TIME_TO_FUNDING, PREMIUM, the clock kinds C1-C5. ln and sqrt are never rounded: they
  are bracketed with certified bounds (atanh series with a remainder bound, integer square roots) until the comparison
  is decided.
- Input facts (the feature layer computes them; the oracle checks the predicate on the value and its age): P4, P5,
  V3, V5, V6, V7, D4, C6, S1-S12 and SIGMA_60.
- validate_plan (grammar, counts, NOT only on S1/S3/S9, a DATA price predicate in TRIGGER.all, SAMPLE/ESTIMATE never
  alone, SURGE_ALARM in ARM only, max_entries 1, brain plan life 60..14,400 s, a JSON number value refused, free text
  refused), coverage() for armings, the guards G1-G10, and a decision hash.
- Covered by the self-test: G-T01..G-T08 analogues, a G-T09-like calm window (20,000 events, 50 plans, 23 fires),
  T-SEQ-05/06/07/09/11, arming goldens (DISARM wins, expiry exclusive, exclusion beats GLOBAL, smallest factor,
  unknown lineage, disarm_all, malformed factor, side mismatch), TP-1, TP-4, TP-5, TP-6, TP-7, TP-8, TP-9.
  G-T10 (the Phase 3 weekend.json.gz through the real Replay) needs the product and is not here.
- Honest record: run 1 had 3 FAILs and then stopped with an exception; run 2 had 2 FAILs; run 3 passed 58/58.
  Causes: an ln check compared against a truncated constant (test bug); G-T01 and "activated while TRUE" failed
  because guard facts aged out after 60 s, so G1 skipped (an oracle DEFAULT changed: guard facts are now states that
  hold until updated, never aged out); the G-T05 test plan was rightly refused by the validator (PRICE_LEVEL is not a
  DATA price predicate) and was rewritten with PRICE_CROSS; the G-T08 assertions ignored the decision code.

The liquidation oracle passed on its first run; its L4 "mutation" check was then found to be worded wrongly (L4
cannot kill "tier at entry notional") and was replaced by the L4 note plus the new L5 case. The ranker passed on its
first run.

READINGS to confirm before goldens are pinned (each is written at the top of the module): R-1 the edge needs FALSE at
the previous evaluation (UNKNOWN breaks it), R-2 CROSS semantics and MISSED_GAP, R-3 the window reference, R-4
expiry on max(E, rx) and stickiness, R-5 an UNKNOWN invalidation suspends, R-6 the ARM window, R-7 the guard order
and which guards a REDUCE skips, R-8 NOT as `IS` with value "0", R-9 the counting of the ANY group, the V1
VOLUME_RATIO baseline (60 bars, median), and the coverage() tie rules (valid_until is the earliest of the matching
entries). Gaps in the plan text found while writing it: G-T06 names a TIME_WINDOW kind that is not among the 34
(the oracle writes it as GE/LE on C1, or C5 over a calendar); the PRICE_CROSS bar-confirm filter k_f has no field in
the flat record; VOLUME_RATIO's baseline is not defined.

## ranker.py: attention_score, rank, select_hot, brain_candidates (OP7)

Readings R1-R8 are at the top of the module. The two that matter most: a missing component adds 0 and is flagged,
never renormalised away (so INSUFFICIENT_DATA can never raise a score, SP-8, and "a missing component imputed as 1" is
a visible mutation); and the deficit round-robin renormalises the weights over the families that have an admissible
candidate (the "unused share rolls over"), with a family's deficit reset when it has none. Over a simulated day
(96 cycles x 3) with dedupe the picks were CRYPTO 186, TRADFI 77, COINM 15, QUARTERLY 10: no family starves, and the
crypto share is 0.646 against the 0.6 weight because dedupe empties the one-symbol COIN-M and quarterly queues.

## liquidation_oracle.py: Binance's formula, USD-M and COIN-M, isolated and cross

The P4 R4 formulas exactly as written there; the bracket is chosen by a DIFFERENT algorithm from P4's loop (solve on
every tier, keep the tiers whose own notional at their own LP lies inside them; one = OK, none = CALC_FAILURE, two
with different prices = AMBIGUOUS), and every returned price is plugged back into the defining equation with a
residual of exactly 0.

Reproduced to 4 decimals: L1-L3, L4 (tier 3, 90469.3005), both own cross examples (2337.3494, 8845.0199), the Binance
FAQ cross example (1153.2565 and 26316.8933, i.e. FAQ 1153.26 and 26316.89), C1-C4, C5 (NONE), the COIN-M cross long
(37471.9485) and its short leg (negative, so NONE), coinm.py at 1x and 10x, and the funding drift of L1 (90572.2892
after 21 payments, 91265.0602 after 90). Added L5 (this lane, same ASSUMED table): long 30.5 BTC at 10x, whose entry
notional is in tier 4 while the LP notional is in tier 3, so it kills the mutation "tier taken at the entry notional",
which L4 cannot (its entry and LP tiers are the same).

Observation for the P4 lead: R4 says "a non-positive denominator ... gives NONE", but in the R4 forms the denominator
is negative for every normal USD-M long (|Q| x (MMR - 1)) and for the COIN-M short examples C2 and C3 (-0.00009 and
-0.00005) whose LPs are valid. Taken literally the rule returns NONE for valid positions. The oracle uses
"denominator == 0 or LP <= 0".
