# New direct R10 mutation controls

Owner `/root/router_tests`, same canonical R10 claim. Only tracked edit:
`tests/unit/risk/test_r10_mutation_controls.py`.

Frozen test SHA256:
`659142e7f5c9d48a73e7a8ea3e6ee946267e11c81df63b69942b3313e6a8dc82`.

Focused final receipt `mutation-controls-final.json` SHA256:
`ff821a6f6e20916da0103c645005859b38144c7e31971e973318da02c6f647c1`.
Existing pinned offline Linux image, source read-only, network none, pull never:
25 PASS in 3.04s; XML has zero failures/errors/skips. New-file Ruff, format and
strict mypy PASS. All fourteen watched source/test/support hashes are unchanged
through the recorded checks. The prior native focused run passed 25 in 1.39s.
No production edits, full gate or mutant execution occurred.

The first WIP run (21 PASS/4 FAIL) is preserved in
`mutation-controls-first.{json,xml}`. Its failures were the new test builder
passing Python Decimal objects back through TradeIntent's JSON-decimal-string
input contract, plus a reused loop-variable type in mypy. The builder now uses
the existing JSON serialization contract. This was not a demonstrated production
negative, and is not represented as a mutation kill.

## Direct controls

- M43 has a structural input/context-schema and rejected-extra control. It
  preserves TradeIntent.target_ref as a real execution identity. Root owns the
  separate P7 display-only benchmark/PnL matrix; no actual settlement/outcome PnL
  is erased or changed here.
- A genuine held-ETH PaperAccount case approves beside healthy BTC before an
  actual Phase3 STALE mark verdict is projected only onto ETH. Raw GateReport and
  public refusal must retain exactly STALE_MARKET_DATA even with a prior answer;
  its owned guard/origin are unchanged.
- The delivery clock control first approves, replaces host time with a fixed
  far-future clock and tests the injected remaining-time boundaries directly.
  It asserts zero host-time calls; no dependence on the machine's calendar can
  accidentally make a host-clock mutant equivalent.
- TradFi has a real contiguous positive, an actual one-millisecond uncovered
  interval, and a homogeneous wrong-group schedule that passes the schema rather
  than failing as mixed-group data. Direct SESSION_CLOSED is required. Separate
  one-nanosecond-before/equality/after controls preserve the exact cutoff.
- Source metadata negatives follow a full authentic own virtual producer
  positive. The negative model_copy changes are explicitly labelled metadata
  fault injections, never passing source attestations.
- Active SBOX_LAST/PAPER and CIJ/SIMULATION canaries are created with their own
  actual PaperAccount and paper_guard_snapshot outputs. Inactive/unavailable
  passes; falsely claiming unavailable for an active real pair closes the raw
  gate with GUARD_BLOCKED. TRADE_AT_CAP permits the other venue, PAUSE permits
  its evidence venue and refuses the other, all with unchanged account limits.
- Foreign P5 withdrawal detection False/None and its outage stay local to that
  foreign venue; True globally vetoes healthy Binance. Candidate-local None
  still refuses. Assertions require the exact withdrawal code, not a generic
  later calculation failure.
- D7 policy and derived method payloads each get an unrelated ui.benchmark key.
  The ordinary RiskMethod factory is explicitly proven to ignore it; the stored
  codec must reject that exact namespace despite a correct newly recomputed
  internal AND external hash. This isolates its stronger exact-keyset guard.

## Honest equivalence and v3 catalogue

`r10-mutation-catalogue-design-v3.json` SHA256:
`6e2ea17d5f6d81228e5423db21199b71371059fa265fc2a6680301581f3cf133`.
All 54 exact scoped edits still compile only in memory. The ten previously
pending entries now cite the new direct controls. The catalogue records 52
STATIC_READY_NOT_RUN and two PROVEN_EQUIVALENT_VALID_SCHEMA, zero pending direct
selectors. v1/v2 JSON bytes remain unchanged. Source, test/support and literal
fixture hashes are pinned, including the new focused baseline receipt.

The two equivalents are R10-SESSION-NS-E/V, which floor the rational session
moment to integer milliseconds. This is an equivalence on the current VALID
domain, not a threshold waiver or a surviving defect:

Let n be injected nanoseconds, q=floor(n/1000000), and r=n/1000000-q, so 0<=r<1.
SessionSegment start_ms/end_ms are integer TimeMs; the preclose duration is a
strict integer Count of seconds, hence c=cutoff_s*1000 is also an integer. For
every integer endpoint e, `e > q+r+c` iff `e > q+c`, and `e <= q+r+c` iff
`e <= q+c`. These preserve relevant segment selection, end exclusion and first
start inclusion. Once a segment is seen, covered/covered_until becomes an
integer end_ms, so all subsequent connection equalities and final strict horizon
comparisons are unchanged. With no segment both implementations reject. Both
evaluator and verifier floor edits therefore preserve every valid schedule.

The actual product boundary still has ±1ns/equality controls. The separate
`covered > horizon` to `covered >= horizon` mutations are reachable and must be
killed; no claim is made to kill the equivalent floor edits using invalid
fractional endpoints or a fractional cutoff that the real schema prohibits.

Remaining whole-R10 debt is explicit: actual mutation execution with unchanged
JUnit inventories/assertion classification, root's P7 matrix, full approved
multi-account/cross-segment D2 fixture, D4 breadth and final source/gate review.
No old R9 acceptance is relabelled as new R10 mutation evidence.
