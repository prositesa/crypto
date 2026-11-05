# P5 H4 reconciliation drift adversary: report

Branch `claude/p5-h4-drift` (tests only; `tests/hardening/h4`). Author: workflow agent (non-author
of Recon); reviewer: independent agent, verdict ACCEPT_WITH_FIXES; review fixes applied by Claude
85437152 on 2026-11-05 (see the fix commit).

## Review fixes applied
- MAJOR catalogue `check_fail_closed`: a divergence whose end state contradicts the plan
  (`explained=None`: delivery settlement H4-D4, foreign position elsewhere H4-D5) no longer
  demands fail-closed, so the plan's "record only" / settlement fix cannot turn the suite RED.
  `Divergence.demands_fail_closed()`; `combine` keeps the demand of every part that has one.
- `assert_bites`: a kill that only trips one of the rig's sanity asserts (drift.py) fails the
  tripwire test instead of counting as a kill.
- `DriftLocal.missed_fills` holds (instrument, trade id); an ADOPT_TRADE books only the adopted
  instrument's fills, so a wrong-key adoption no longer converges by the fake's grace.
- New `test_a_journaled_guard_role_id_is_never_asked_of_sbox[False|True]`: the journal filter
  itself, with the unjournaled twin as control.
- `test_a_not_found_lookup_alone_is_evidence_never_a_resend` asserts the by-id lookup is made.
- New `test_closed_session_silence_while_connected_is_never_a_fault`: an hour, connected, a FULL
  pass every 5 minutes (the stronger D16 case).
- Dropped the read-side assertion on gfl/gfd ids (only writes/cancels are forbidden) and the
  non-independent `venue_facts(...).reconciliation` line.

## Product defects found (owner: Phase 5 Recon/E17 owner; none pinned by a committed test)
Reproducers: `.cache/hardening/h4/defects/d1..d8*.py` (+ `_rig.py`); each exits 1 while present.
- H4-D1 (medium) failed allOrders/allAlgoOrders/forceOrders/income read judged CONSISTENT.
- H4-D2 history cursors move past failed reads: (a) algos/liquidations, (b) one shared
  `_income_since_ms` across segments loses a funding fee (the significant half).
- H4-D3 (high, AMENDMENT 5 E3) `_sent_bindings` scans only open stores: a filled gfl/gfd close is
  never asked of sbox, never explains D2 -> UNKNOWN_POSITION_STATE, EXCHANGE_FAULT, HALTED.
- H4-D4 delivery settlement fill (`settlement_autoclose-`) raises an alarm and HALTS (plan D15: no alarm).
- H4-D5 a foreign position on a symbol we neither trade nor hold HALTS the venue (plan D3: record only).
- H4-D6 a raising VenueReads/sbox call leaves the last consistent pass: entries stay open.
- H4-D7 a failed userTrades read over our own stop fill gives EXCHANGE_FAULT instead of UNKNOWN.
- H4-D8 reclassified by review: NOT a Recon defect. It is an E17 integration requirement: the
  first closure classification must close the trade in the OMS (`_closures` skips CLOSED trades),
  so the consumer of `ReconPass.closures` must hand it over on the first pass.

## Not covered (with reason)
- E17 composition (production LocalStateSource/OMS adoption, closures consumer, sbox write.status
  adapter, Recon tick loop): not built yet; modelled by DriftLocal from the Protocol docstrings.
- The production source of the gps StopFact: does not exist; both with/without fact tested.
- E8 BinanceReconReads/FakeBinance transport (only tests/unit/recon/test_recon_fakebinance.py).
- Bybit/OKX/Kraken: no Recon reads exist for them yet.
- LIVE book: would need LiveLockOpen authority a test must not mint.
- TradFi P4 D-17 entry block (Risk) and the exchangeInfo-derived ContractFact adapter.
- From review: (a) positive E3 adoption of an OPEN gfl/gfd order sbox reports SENT;
  (b) the recon.report rows and ReadSet.sbox_sent_cids of sbox's view; (c) a foreign POSITION on a
  symbol we trade or hold. Left for H5/V or the E17 owner.

## Mutations
H4-M01..M12 in `tests/hardening/h4/test_drift_mutations.py` (plan asks >= 6), incl. the two E3
mutations ("gps treated as D14", "gps exempted without sbox SENT"). Rows for the H5 table.
