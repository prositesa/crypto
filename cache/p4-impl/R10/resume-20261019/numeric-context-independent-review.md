# Independent D4 numeric-context source/test read review

Same R10 claim, read-only review by venues_review. Product runtime is Linux on
the router; the laptop is development only. No source/test changes or extra
Windows53 rerun were made for this review.

Frozen reviewed files:

| File | SHA-256 |
| --- | --- |
| src/trader_domain/risk_evaluate.py | bac6b2f12aa68eab151f12c1deeb7f76791f08f9166e5394f602521dee090529 |
| src/trader_domain/risk_intent.py | e68b736ea0afe48e5f0c3f187690608582021dbbd807579daea2e721e155b2f7 |
| src/trader_domain/risk_verdict.py | 9d94d1dd9f11fd8c61d4f0ad5da151cf50dadc5c0ab8018ec3bd2982215bccf7 |
| tests/unit/risk/test_r10_numeric_context.py | 084c3018de8dfb29c8eb9f963dd16e151947b92c6f58d8cc39ef4e00d5541071 |

No blocking defect found in the three numeric changes or their six focused
tests. The earlier cluster comparison/docstring and ceilings import-only delta
retain their separate review; this review does not conflate those with D4.

## Three exact changes

1. ProtectionSpec sums already validated finite Decimal TP fractions as exact
   Fractions and compares the total against one. It no longer rounds that sum
   in the caller's Decimal context. The per-level types/ranges, maximum number
   of levels and the rejection condition are unchanged. A total1+1e-28 is still
   over-close even when a low-precision ROUND_DOWN sum would display one.
2. ApprovedOrderIntent likewise sums validated TP quantities as Fractions and
   compares against Fraction(self.quantity). Price/quantity tick alignment and
   every other approval constraint stay intact. This closes the analogous
   one-tiny-grid-step over-close without changing a quantity or rounding unit.
3. The CVaR candidate's already-Decimal unit delta uses copy_abs() rather than
   abs(Decimal). copy_abs returns its exact magnitude without invoking ambient
   precision/rounding/traps. The candidate's actual value, unit, step, CVaR
   algorithm and budgets are unchanged. Existing finite/positive validation
   remains downstream; no nonfinite value is converted into a good magnitude.

The changes do not add wire fields, alter canonical encoders/IDs/legacy seals,
replace a limit, or accept an alternate old hash.

## Meaningful test boundaries

Each of the four positive cases first constructs normal explicit economics and
proves a genuine full evaluator/verifier-backed approval. The two inverse cases
use an exactly representable .0125 BTC balance at80000USD plus9000USDT, rather
than recurring fixture division that would change the supplied economics under
the hostile context. The linear cases deliberately use high-price/small-grid
filters or a tiny grid at price1; those are clearly synthetic instrument
filters, not widened risk limits.

The positive economics are serialized once. Inside precision6/ROUND_UP with
Emin=-9/Emax=9 and both Inexact and Rounded traps enabled, DecisionContext reads
the bytes and reconstructs all typed originals (intent, inputs, limits, exact
prestate, policy/source wire snapshots, method, scenarios, matrix and stored
quantized statistics), then evaluates and seals/verifies again. Assertions
compare complete answer and complete record bytes and the unchanged stored
context bytes. The input/state objects must be newly reconstructed. This is not
a comparison of two closed results or merely a hash of prebuilt objects.

The other two cases use exact independent Fraction oracles for an over-close by
1e-28, then demand the specific validation refusal under low-precision
ROUND_DOWN. The approved-quantity case has individually valid aligned TP rows;
the collective validator is the intended failure point. These tests directly
pin the former rounding-hidden acceptance rather than mirroring an internal
helper's output.

## Evidence and limits

Root's first genuine four-RED numeric receipt and Decimal-exception trace remain
unchanged. The independent read review reuses that diagnostic provenance and
does not claim to have rerun the original failure on old bytes. A single final
pinned Linux component run covers the six frozen files (53 contracts,6 numeric,
12 benchmark,3 golden,42 replay context,25 direct mutation controls =141), with
the proper explicit PYTHONPATH for D3's deliberately no-I child. Its standalone
JSON/JUnit receipt records all canonical Python source/test hashes before/after.
The earlier Linux52/1 import-bootstrap INFRA result stays preserved separately.

Representative D4 proofs are not exhaustive quantification over every possible
book/history/Decimal context. Accepted unchanged R9 arithmetic kernels are
reused, not relabeled as newly tested. Actual mutation execution and the whole
authoritative R10 Linux phase gate remain root's next acceptance work; R11
durable context/audit association remains separate.
