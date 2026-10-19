# Full R10 run-0001 — seven risk-fixture failures

Reviewer `/root/venues_review`, same claim,2026-10-19. Read-only diagnosis of the saved authoritative RED receipt and current sources. **No edits to product/tests, no rerun, no forged LIVE guard, no changed limit/expectation or acceptance claim.** R11 was checkpointed as incomplete and paused on root's explicit instruction.

Evidence: `.cache/linux-gate/P4-R10/run-0001/failures.json` SHA256 `71579515809de263058ce73736249befd2123993313bde87f3d12107fe7a57c5`; `pytest-A.log` SHA256 `d15d9971a044718e04cc78d20b5e7c7ca56c9431e9dcb bd3807ec6400d01a970` (remove the display space: full digest below). Both legs record the same seven selected failed cases. The original full-gate RED remains immutable.

Exact log digest: `d15d9971a044718e04cc78d20b5e7c7ca56c9431e9dcb bd3807ec6400d01a970`.

## Conclusion

These seven failures are stale R9/R10 fixture or exact-code expectations under the now-independent raw gates, not evidence that the production gates should be loosened. They fall into three concrete groups. No production change is proposed for this assigned subset. Root separately owns the architecture/input-default failures.

### 1. Two depth freshness positives use the wrong applicable age boundary

`test_engine_boundaries.py:168` (`test_input_freshness_includes_the_exact_age_limit`) chooses `policy.book_terms.max_price_age_ns` for every field except funding. Its synthetic family fixture uses a10s book-price age (`engine_support.py:76`) while `GatePolicy.depth_snapshot_max_age_ns` is explicitly5s (`engine_support.py:225`). For depth offsets−1/0 it therefore supplies depth aged9,999,999,999ns/10,000,000,000ns, both stale under the raw5s gate. The saved actual code is exactly `RISK.LIQUIDITY_UNKNOWN`, correctly produced by `risk_evaluate.py` raw `liquidity()` depth-freshness condition. The public API applies both raw gate and sizing freshness, so the effective boundary is the smaller applicable limit.

Smallest proposed test-only delta: for `field == 'depth'`, assert the explicit synthetic gate policy exists and choose `min(policy.book_terms.max_price_age_ns, policy.gate_policy.depth_snapshot_max_age_ns)`. Leave funding's guard-age boundary and all other field policies untouched. Retain the same offsets−1/0/+1, exact positive quantity `.750`, strict refusal code and verifier proof. This tests equality at the actual public boundary; it does not raise the production5s limit or omit the negative.

### 2. Four LIVE capital-base cases retain PAPER provenance and omit activation

`test_engine_execution_caps.py:219` `_live_stage_case` builds a genuine own PAPER family fixture, then changes the intent/input/state book to LIVE and toggles its virtual guard's operational flags. It retains the original `GuardOrigin(book=PAPER, source=VIRTUAL_ACCOUNT, virtual_account_hash=...)` and supplies no `venue_activations` row. The new LIVE raw gates correctly report `NTC.VENUE_STATE_UNKNOWN` and `NTC.GUARD_UNAVAILABLE` before any capital-base calculation. This explains all three quantity positives (CONTROLLED10000→1, CONTROLLED25000→2.5, FULL10000→10) and the missing-reference case whose intended later `CALC_FAILURE` is currently masked.

Smallest proposed fixture-only delta inside this existing helper:

- Build an **explicit synthetic safe-box wire response**, separate from the virtual producer, using `tests.safebox.samples.venue_guard_facts(quiet=True)` / `samples.guard_facts()`, `trader_safebox.wire.encode`, and existing domain `guard_wire.decode`. This is the same accepted source-correct test-fixture pattern already present at `test_verify_independence.py:604`; never relabel the PAPER guard or merely flip its provenance enum.
- Set the synthetic response's economic facts coherently for this flat10,000USD account: venue equity/day-start10,000, HWM1, units10,000, no positions/pending/funding/open count, daily/drawdown/fast headroom1,000/1,500/200, total/gap headroom4,000, fast-total200, genuine fixture sequence/time, existing unchanged steps/ceilings, no human resume/authority/release-suspect payload. Bind the guard's ceiling hash and consent ID to the existing test ceiling and `LVA_ID`. Values represent this explicit unit-test fixture, not current LIVE data or proposed production thresholds.
- Use `GuardOrigin(book=LIVE, source=SBOX_CLIENT, virtual_account_hash=None, canary_source=SBOX_LAST, canary_other_venues=None)` for that decoded synthetic response, plus an explicit fresh `VenueActivationFacts(BINANCE, ACTIVE, NOW_UTC_NS)` synthetic P5 state. Preserve the already explicit signed-read bracket, bracket hash/leverage binding, permissionOFF, started switch, consent, venue authorization and live-lock facts.
- Assert the real `evaluate_gates(...).codes == ()` before sizing. Do not stamp an open report or reuse a closed report. Keep all existing expected quantities, exact Fraction base arithmetic, independent verifier checks and the missing-reference exact `CALC_FAILURE` negative unchanged. The negative must reach the intended arithmetic refusal through genuinely open raw synthetic controls.

This does **not** claim a working production safe-box/P5 collector, which remains integration debt. It makes the local simulated source honest and independent from PAPER, rather than using a virtual snapshot as LIVE evidence.

### 3. Missing external depth now closes two independently required raw gates

`test_engine_gates.py:205` first proves a valid positive, then sets `book_judged=False` and `depth=None`. Raw `quality()` correctly adds `NTC.MISSING_ORDER_BOOK` for the unavailable unjudged-book fallback. Raw `liquidity()` independently adds `RISK.LIQUIDITY_UNKNOWN` because the required executable-depth input is absent. The latter is required by P4 amendment1 (`PLAN.md:1536`); the R9 plan also explicitly tests against reporting only the first reason (`PLAN.md:1044`). The saved actual ordered tuple is `(MISSING_ORDER_BOOK, LIQUIDITY_UNKNOWN)`.

Smallest proposed test-only delta: retain exact raw-report and public-verdict equality assertions, with the **complete literal ordered pair** above. Retain initial fully approved control and the required `MISSING_ORDER_BOOK` before sizing. Explain that `LIQUIDITY_UNKNOWN` is independently present in the raw report. Do not replace these assertions with `not report.open`, `approval is None`, or a loose subset check. The M33-E mutant deleting the quality/fallback check would emit only `LIQUIDITY_UNKNOWN` and still fail the stricter exact-pair assertion; its direct primary oracle remains meaningful.

## Proposed ownership / minimal verification after root authorizes changes

Only `tests/unit/risk/test_engine_boundaries.py`, `test_engine_execution_caps.py`, and `test_engine_gates.py`; no helper-wide metadata retiming, production source, gate policy, limit, quantity expectation or other test ownership is needed. The LIVE helper can use the existing public safe-box sample/codec API inline, without importing a private fixture from another test file.

After the precise delta is reviewed: one explicit raw-open LIVE positive, then the affected three focused files (cover all freshness offsets, three capital stages, the missing-reference negative and missing-depth raw pair), targeted static checks, and root's final authoritative gate. Refresh final mutation catalogue pins only after all owner fixes freeze; no mutation was run during this diagnosis. Any additional failure must remain visible rather than widening the guard or expectation.

Observed unchanged test SHA256s at review:

- `test_engine_boundaries.py`: `cd29ab8e41559b98f286d06848ca1701689bb5a7206d2758aaae076a4232024f`
- `test_engine_execution_caps.py`: `5cf2d6caf1b077fb2b31d372f0a02a2a224d3a84ee40edec049c80e282b230b4`
- `test_engine_gates.py`: `2d477f08fd2412e5c46206605dba8d96f2d0067087e765d28e4daee8b56c891e`
- `engine_support.py`: `7ec74c2d41043a2b087283c1bd57c86dec88bce07d8d2914bbdadf10fc2b2ef7`
- accepted source-pattern reference `test_verify_independence.py`: `c5833bae0ca1513badf1d5d57d60d4912cee614946e9850c887db55b2413a73d`
