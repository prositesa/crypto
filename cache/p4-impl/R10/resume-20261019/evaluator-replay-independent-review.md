# R10 evaluator and replay-fixture independent read review

2026-10-19. Same root claim and canonical laptop checkout. Read-only source/test
review by venues_review; no source, test, documentation, memory, synchronizer or
router changes. Actual runtime target is Linux on the router; the laptop is the
development host. This is a narrow review, not full R10 acceptance.

## Frozen scope

| File | SHA-256 |
| --- | --- |
| src/trader_domain/risk_evaluate.py | de2ee1a30523d3fdb230566ca03d7f6ce0b5baf7a4b948aa8c5bf3816195cb5d |
| tests/unit/risk/test_engine_family_gates.py | 1edcd736d4d420340842d15187758ea264a7e02eafca14c607ca7fab9811ca8e |
| tests/unit/risk/gate_support.py | 7711231aa113273fa11dd50ef7ea95efe2319d1dc68772a075e4c8c3bda6ec4c |
| tests/integration/risk/test_replay_gates.py | 4edf7fd646069e07498d9541173aea357f3dca29f8e730d200fee0c4fe6c7708 |

Supporting reads: RiskInputs/MarketFacts/SessionSegment validation, the independent
raw verifier, PaperAccount/paper_guard_snapshot/paper_guard_facts, Replay and
ReplayRest, and the saved final replay and contract receipts. Hashes are checked
again in the accompanying review receipt.

## Findings

No blocking defect found in the reviewed changes.

1. Evaluator session coverage uses exact Fraction nanoseconds-to-milliseconds,
   not a truncated decision clock. Only segments intersecting [now, horizon]
   participate. The first must already cover now, every following segment must
   begin exactly where its predecessor ends, every segment must match the
   instrument's group and have a known open type, and final coverage must extend
   strictly beyond the horizon. Gaps, present or future overlaps, UNKNOWN and
   NO_TRADING cannot open the gate. A segment starting exactly at the horizon is
   inspected; an overlap beginning strictly after it is outside this gate's
   requested horizon. MarketFacts preserves and validates chronological order
   and a single group; SessionSegment rejects NONE and nonpositive intervals.
   This resolves the apparent missing evaluator NONE check: a matching valid
   segment with group NONE cannot pass canonical revalidation. The independently
   written verifier performs the same coverage contract without using GateReport.

2. The new family cases assert the actual SESSION_CLOSED code for current/future
   UNKNOWN and overlaps, including an overlap inside a long current segment.
   Their open controls execute the full evaluator and independent verifier.
   Existing strict cutoff equality and captured Saturday NO_TRADING tests stay
   intact. This is stronger than merely accepting a generic calculation refusal.

3. Multiplier normalization follows finite Decimal/nonnegative/unit-bound
   validation and sorts by (Fraction(value), str(value)). The numeric key is
   exact; the text tie break makes .5/.50 permutations stable while retaining
   their encodings. No set conversion, rounding or deduplication occurs. The
   frozen policy stores this same tuple, policy_hash includes it, and sizing
   consumes it. The separate exact 1/5 multiplicity oracle and genuinely approved
   72/125 whole-engine controls exercise different contracts deliberately.

4. retimed_entry_case is explicitly a synthetic flat manual PAPER builder, not
   a captured-data adapter. It rejects held/working/reserved/outcome/authorized,
   durable or noninitial-state cases, live/foreign guard sources, unavailable
   guard inputs, authorities, active canaries, latches and unsafe guard flags.
   It shifts selected synthetic observation moments by one exact-millisecond
   delta, preserving their ages and schedule widths. Synthetic bar boundaries
   are rebuilt on closed timeframe boundaries. Full RiskInputs revalidation
   precedes use. Stored derived statistics remain the original object and are
   not claimed to have been inferred from the short recording.

5. Guard reconstruction uses the retimed economic account's pools and explicit
   USD/index valuations to construct a new OWN PaperAccount. It computes guard
   and GuardOrigin atomically through paper_guard_snapshot; no LIVE GuardFacts
   or old virtual_account_hash is stamped fresh. The ceiling age and step-up
   ages move with the synthetic clock. Canary source remains UNAVAILABLE with
   no supplied canary and the produced LIVE switch remains false. The producer
   hash covers the complete PaperAccount, whose ledger schema intentionally
   differs from RiskInputs.accounts; direct equality of their hashes would be
   the wrong provenance check.

6. Replay points preserve each actual Phase3 judgment's paired clock using
   UTC_at_capture - (mono_at_capture - judgment_mono). Synthetic economics are
   rebuilt first and genuine quality is projected afterwards, so retiming
   cannot rejuvenate captured judgments. The expiry +1ns and future-judgment
   tests pin this separation. The hub uses an injected ManualClock initialized
   from the recording origin, not wall-clock time. The Saturday schedule retains
   ReplayRest's original injected fetched_utc_ns, segment times and NO_TRADING
   body. Genuine mark omission/restoration drives the unhealthy/healthy quality
   path; no gate-open answer is stamped onto a faulted point.

## Nonblocking test gap and limits

The homogeneous wrong-group schedule is not directly pinned in the new family
matrix. The earlier verifier wrong_group case mixes groups, so canonical
MarketFacts validation rejects it before the group predicate. Both reviewed raw
algorithms correctly reject a chronologically valid schedule whose every segment
belongs to the same wrong group. A future focused test could assert evaluator
SESSION_CLOSED and verifier refusal for that homogeneous case; no product change
is indicated by this read review.

The synthetic helper is not a migration or replay adapter for persisted trading
history, LIVE authorization, held exposure or a real financial ledger. Its
deliberate scope and rejection preconditions matter. Captured quality/schedule
replay does not validate executable quote economics or a statistics history.
GuardOrigin is a producer description and binding, not a cryptographic origin
attestation. Full D6 golden context, full persisted D7 policy/state/DerivedInputs
replay, mutations and the authoritative whole R10 Linux gate remain separate
acceptance work. No router execution or new routine test run was performed here.

## Reused verification evidence

- replay-gates-final-2.json/.log: frozen 7711231a/4edf7fd6 against de2ee1a3,
  network-disabled pinned Linux Docker, five integration tests PASS, before/after
  hashes unchanged. Read the actual receipt and log; did not rerun it.
- gate-contracts-final.json/.xml and gate-contracts-static-final.json: frozen
  96c87ec5 against de2ee1a3, 39 focused tests PASS and Ruff/format/mypy PASS;
  independent contract-file review is owned by router_tests.
- verifier-alignment-independent-review.md: prior independent verifier interval
  oracle (39,825 cases, zero mismatches) is retained as verifier-only evidence.
  It is not mislabeled as a new execution of the evaluator method.

Conclusion: no required source/test repair from this narrow review. Root can
integrate these frozen changes while retaining the explicitly listed R10 debt.
