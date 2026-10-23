"""RC-FT expected-outcome table (docs/RECONCILIATION.md 9.2 as amended by P5 PLAN C-06 and AMENDMENTS 3-5).

Each expected outcome is one assertion ('KIND: text'); E13/E16/E19 turn each into a check on the
request log, the Store, the outbox or the reports. Loaded by build_tables.py.
"""

from __future__ import annotations


def build(h) -> dict:
    P = h.P
    s = h.scen
    UNV = s.UNV
    rows, sc = s.make(h, h.RCDOC)

    def am(name, anchor, effect, near=None):
        return s.amendment(h, name, anchor, effect, near)

    C06 = P("DECISION: the Phase 5 gate holds RC-FT01..FT15, FT17..FT26 and FT28..FT31 on SimExchange")
    E19SET = P("- The Phase 5 gate set (C-06): RC-FT01..FT15, FT17..FT26, FT28..FT31; the clock-jump variant;")
    E11T = P("- RC-FT01 in-process (named test_m78_crash_after_submit_before_response_does_not_duplicate), FT02, FT03, FT04, FT05, FT17, FT20;")
    E12T = P("Tests: RC-FT06, FT07, FT08, FT09, FT10;")
    E13T = P("- RC-FT11, FT12, FT13, FT14, FT18, FT19, FT21, FT28, FT30 (including the 90 s variant as an example), FT31;")
    E16T = P("- RC-FT22, FT23, FT24, FT25, FT26, FT29 on SimExchange;")
    AM3 = "U12 is REPLACED: the M§77 screen and the phrase are done ONCE"
    AM3_LVA = am("AMENDMENT 3", AM3,
                 "live_authorized is no longer false after every restart: a durable lva_ resumes LIVE by itself once the E13 start "
                 "sequence passes (reconciliation, protection verified, clock and data checks); if one fails, entries stay blocked "
                 "and he is alerted. Expectations written as 'live_authorized=false; entries wait for GO LIVE' read this way.")
    AM5_GATE = am("AMENDMENT 5", "Emergency mode signs only through the gate.",
                  "every signed request leaves through sbox (gate.write); emergency mode with the gate down records NTC.GATE_DOWN and exits HALTED; no key or signer exists in core or ctl.")

    # ------------------------------------------------------------------------------------------
    sc("RC-FT01", title="M§78: crash after submit, before the response, never duplicates", gate="P5", owners=["E11", "E19"],
       mandatory=True,
       injected={"faults": ["CRASH_AT"], "crash_point": "CP-2 (request written, response unread)",
                 "setup": "ENTER_LONG approved and dispatched; the fake accepts and fills it"},
       expected=[
           "LOG: exactly one POST /fapi/v1/order carrying the entry cid; no second POST for the intent at any attempt (RC-U01)",
           "STATE: at restart S3 turns the SENT dispatch row into order UNKNOWN (N7, O9) and the symbol is FROZEN for entries (N6)",
           "ORDER: the UNKNOWN entry is resolved by id (S6: write.status {client_id, tx2_boot_id} first under AMENDMENT 5, then GET order by origClientOrderId when write.status does not settle it) before any new intent or dispatch on the symbol (N7); the first write on the symbol after the restart is the S7 protection. Nothing is asserted about which read comes first: the S5 FULL reads (userTrades needs the symbol) precede S6",
           "STATE: the OMS adopts FILLED from evidence carrying the cid (O16: a query by origClientOrderId or a stream event); exactly one order row and one fill row (fill UNIQUE(venue, symbol, trade_id))",
           "ORDER: protection is placed and VERIFIED by the three-way join before any other dispatch (S7 protect-first)",
           "TIMING: protection VERIFIED within protect.verify_deadline_ms of virtual time after the adoption (RC-U03)",
           "STATE: intent COMPLETED (primary terminal and every fill protected and VERIFIED, 5.4)",
           "REPORT: the AI-facing ExecutionReport shows the exchange-verified FILLED state, with no raw exchange code or text (RC-U06)",
           "STATIC: E11 in-process test is named test_m78_crash_after_submit_before_response_does_not_duplicate; E19 repeats it with a real SIGKILL and a request-log golden (full text plus sha256)",
       ],
       keys=["protect.verify_deadline_ms", "exec.settle_window_ms"],
       wire=["WF-TIF-08", "WF-ORD-03", "WF-RD-01", "WF-RD-07", "WF-ALG-01", "WF-ALG-02", "WF-ID-01"],
       amend=[am("AMENDMENT 5", "INDETERMINATE is resolved first by write.status {client_id, tx2_boot_id}",
                 "core died with the answer unread but sbox read it: on the same boot id write.status answers SENT {status, body} and the row is classified from that answer (ACK: ACKED); the fill itself still comes from the reads (S5, S6). The doc's 'found by client id' stays true, by write.status and then the order query"),
              am("AMENDMENT 5", "The kill-test crash points gain CP-SBX",
                 "variant CP-SBX: sbox killed after the send and before the reply; write.status answers SENT (or UNKNOWN), the venue query by cid then resolves FILLED; no second gate.write"),
              am("AMENDMENT 5", "the kill point CP-PWR \"host power cut within 1 s after the send\"",
                 "variant CP-PWR: the dispatch ends FILLED by venue query, with no NOT_SENT and no second attempt")],
       plan=[C06, E11T, E19SET, P("N7: at restart, every SENT row without terminal evidence becomes UNKNOWN"),
             P("S5: FULL REST per venue:"), P("S6: resolve every UNKNOWN by id"),
             P("O16 | UNKNOWN | S with the cid / Q found by origClientOrderId"), P("S7: PROTECT FIRST."),
             P("| DISPATCHED | primary order terminal and every fill protected and VERIFIED | COMPLETED"),
             P("the RC-FT01 request-log golden (full text plus sha256).")])

    sc("RC-FT02", title="Crash before the bytes leave, or with the request lost: NOT_SENT or ABSENT, never a resend", gate="P5",
       owners=["E11", "E19"],
       injected={"faults": ["CRASH_AT"],
                 "crash_points": ["CP-1 before tx2", "after tx2, core killed before its frame reaches sbox (same boot id)",
                                  "after tx2, host power cut before the bytes leave (new boot id)", "CP-2 with the request lost (never executed)"],
                 "gate_switch": "E10 write.status UNKNOWN (v2 then follows the v3 path)"},
       variants=["crash at CP-1 before tx2 (nothing sent)",
                 "core crash after tx2, before the bytes leave, on the same boot id (sbox never got the frame)",
                 "host power cut after tx2, before the bytes leave (the boot id changes)",
                 "crash at CP-2 with the request lost on the wire"],
       expected=[
           "STATE: v1: S3 turns the CREATED row without tx2 into REJECTED with outcome NOT_SENT (O2, N7); intent FAILED (N3: no automatic entry retry); reservation released",
           "LOG: v1, and v2 with write.status answering NEVER_SENT: zero requests carrying the cid reach the fake (no POST and no query by cid)",
           "STATE: v1, and v2 with write.status answering NEVER_SENT: no ABSENT decision and no quarantine (Q01 applies to ABSENT only)",
           "STATE: v2: S3 turns the SENT row into UNKNOWN; S6 asks write.status {client_id, tx2_boot_id} first; on the same boot id sbox answers NEVER_SENT and the row ends NOT_SENT (AMENDMENT 5): intent FAILED (N3), reservation released, no venue query by cid needed",
           "STATE: v3, v4: the SENT row becomes UNKNOWN at S3; the symbol is FROZEN and the reservation kept whole",
           "STATE: v3, v4: write.status does not settle it (v3: the boot id changed, so a client id with no synced row answers UNKNOWN and no NEVER_SENT from before the reboot is acted on; v4: SENT with no venue answer), so the venue query by cid decides (O16/O17)",
           "STATE: v2 under the E10 switch write.status UNKNOWN: the v3 path applies (ABSENT and Q01)",
           "TIMING: v3, v4: ABSENT is never decided before max(horizon_local, sent + exec.settle_window_ms), horizon_local = sign_local + exec.recv_window_write_ms + uncertainty + exec.acceptance_margin_ms (test T3)",
           "STATE: v3, v4: ABSENT only after every O17 check: two GET-by-cid answers -2013 at least 1 s apart, openOrders(symbol) and allOrders since sent without the cid, userTrades from the cursor without an orderId match, positionRisk unchanged",
           "STATE: v3, v4: intent FAILED; no position; the entry quarantine (Q01) runs in full after the restart (Q06): FROZEN with the reservation held for recon.absent.quarantine_s plus recon.stable_reads_required stable reads",
           "STATE: v3, v4: a new decision on the symbol inside the quarantine is refused with NTC.SYMBOL_FROZEN; no second ti_ is approved",
           "LOG: every variant: no second POST for the intent (N2, N3)",
           "LOG: a decision after the NOT_SENT (v1, v2) or after the release (v3, v4) gets a new ti_ and a new cid, never the first cid",
       ],
       keys=["exec.recv_window_write_ms", "exec.acceptance_margin_ms", "exec.settle_window_ms", "recon.absent.quarantine_s",
             "recon.absent.recheck_s", "recon.stable_reads_required"],
       wire=["WF-RD-02", "WF-RD-04", "WF-RD-06", "WF-RD-07", "WF-RD-09", "WF-ERR-08"],
       amend=[am("AMENDMENT 5", "INDETERMINATE is resolved first by write.status {client_id, tx2_boot_id}",
                 "folded into the expected lines: v2 (core crash, same boot id) ends NOT_SENT through write.status NEVER_SENT, with no ABSENT and no quarantine; after a host reboot (v3), with write.status UNKNOWN, and for a request lost after sbox sent it (v4) the venue-query path, ABSENT and Q01 apply"),
              am("AMENDMENT 5", "SI9 (the switch-over) comes after E17 and before E19",
                 "the E19 campaign runs with the safe box, so its expected outcomes are the amended ones"),
              am("AMENDMENT 5", "SimExchange gains the gate fault switches",
                 "SimExchange's write.status UNKNOWN switch sends v2 down the v3 path")],
       void=[s.void("after tx2, before the bytes: ABSENT after the window ... the entry quarantine (Q01) runs in full",
                    "AMENDMENT 5: on the same boot id write.status answers NEVER_SENT and the row ends NOT_SENT; ABSENT and Q01 stay for a host power cut (new boot id), for write.status UNKNOWN and for the request lost on the wire")],
       notes=["E11 names its crash points CP-1, CP-2a, CP-2b, CP-3, CP-C; the mapping of v1-v4 onto them is E11's to pin; v3 is the H2 'write.status UNKNOWN across a boot-id change' case."],
       plan=[C06, E11T, P("O2 | CREATED | L | local validation, recheck, LiveGate or sink failure; or restart finds no tx2"),
             P("horizon_local = sign_local + exec.recv_window_write_ms"), P("O17 | UNKNOWN | Q | ALL of:"),
             P("N8: an ABSENT entry (ent, add, rpl, man) starts the quarantine"), P("N3: entries (ent, add, rpl, man) get NO automatic retry"),
             P("INDETERMINATE is resolved first by write.status"), P("H2** adds CP-SBX, CP-PWR and write.status UNKNOWN across a boot-id change.")])

    sc("RC-FT03", title="Ambiguous answer without a crash: UNKNOWN_OUTCOME, frozen, found by id, never resent", gate="P5", owners=["E11"],
       injected={"faults": ["DROP_RESPONSE"], "kinds": ["503 Unknown error", "-1006", "-1007", "408", "READ reset"]},
       expected=[
           "STATE: the outcome is INDETERMINATE and the order UNKNOWN (O9); the ExecutionReport status is UNKNOWN_OUTCOME with the cid",
           "STATE: the symbol is FROZEN for entries and the reservation kept whole (N6); protection, reduce-only orders and cancels by id stay allowed",
           "LOG: L-B: GET order by cid every exec.indeterminate.recheck_ms until resolved",
           "STATE: the order is found by cid (the fake executed it) and adopted (O16); a fill is protected and verified",
           "STATE: SYMBOL_UNFROZEN after recon.stable_reads_required agreeing reads",
           "LOG: one POST per cid, no resend (RC-U01)",
           "TIMING: had it stayed unresolved, the venue would go HALTED at recon.max_resolve_s (entries blocked, protection continues)",
       ],
       keys=["exec.indeterminate.recheck_ms", "recon.stable_reads_required", "recon.max_resolve_s"],
       wire=["WF-ERR-01", "WF-ERR-02", "WF-ERR-03", "WF-ERR-04", "WF-RD-01"],
       plan=[C06, E11T, P("O9 | SENT | R INDETERMINATE"), P("N6: a symbol with any UNKNOWN order is FROZEN for entries."),
             P("L-B | INDETERMINATE | QUICK every exec.indeterminate.recheck_ms (1000)"), P("A freeze is released after 2 agreeing reads.")])

    sc("RC-FT04", title="Documented failures: an entry fails once; a reduce-only close retries and succeeds", gate="P5", owners=["E11"],
       injected={"faults": ["REFUSE_NOT_EXECUTED"], "kinds": ["503 Service Unavailable.", "-1008"]},
       variants=["entry with 503 'Service Unavailable.'", "entry with -1008", "reduce-only close with 503 'Service Unavailable.'",
                 "reduce-only close while a -1008 fault is active"],
       expected=[
           "STATE: v1, v2: RETRYABLE_FAILURE -> order REJECTED (O8), intent FAILED; no automatic entry retry (exec.retry.entry_attempts 0)",
           "LOG: v1, v2: one POST, executed=no in the fake's log; no order exists at the exchange",
           "LOG: v3: up to exec.retry.reduce_only_attempts new attempts (attempt+1 and a new cid each, N2/N4), each preceded by a GET by id, with backoff exec.retry.backoff_ms",
           "STATE: v3: the close succeeds; flat after recon.flat_reads flat reads",
           "LOG: v4: the reduce-only close executes at once: -1008 never applies to reduce-only orders (DOC exemption, WF-RO-04)",
       ],
       keys=["exec.retry.entry_attempts", "exec.retry.reduce_only_attempts", "exec.retry.backoff_ms", "recon.flat_reads"],
       wire=["WF-ERR-05", "WF-ERR-06", "WF-RO-04"],
       notes=["The doc row injects -1008 on the reduce-only close and expects backoff retries; the official 503/-1008 text exempts reduce-only and close-position orders, so FakeBinance must not script it (v4 replaces it)."],
       plan=[C06, E11T, P("RETRYABLE_FAILURE (documented 100% failure)"),
             P("N4: reduce-only and protective orders get at most exec.retry.reduce_only_attempts = 3"),
             P("O8 | SENT | R outcome REJECTED, RETRYABLE_FAILURE or AUTH_OR_CLOCK")])

    sc("RC-FT05", title="Query lag inside the settle window: PENDING, no early ABSENT, no resend", gate="P5", owners=["E11"],
       injected={"faults": ["QUERY_LAG"], "lag_ms": 3000, "setup": "the entry is executed; the answer is lost (DROP_RESPONSE) so state comes from reads"},
       expected=[
           "STATE: reads inside the lag give the verdict PENDING (younger than the settle window), never MISSING or ABSENT",
           "TIMING: no ABSENT decision before max(horizon_local, sent + exec.settle_window_ms) (O17)",
           "LOG: no second POST for the intent",
           "STATE: after the lag the GET by cid finds the order and its state is adopted; no incident",
       ],
       keys=["exec.settle_window_ms"], wire=["WF-ERR-12", "WF-ERR-01"],
       depends=["WF-ERR-12 (an injected lag; the 3 s lag is inside exec.settle_window_ms, so these outcomes do not rest on the undocumented lag bound, and they hold for QUERY_LAG positions=LAG and IMMEDIATE alike)"],
       notes=["A lag beyond the window together with a new intent is RC-FT30."],
       plan=[C06, E11T, P("  - PENDING (younger than the settle window);"), P("O17 | UNKNOWN | Q | ALL of:")])

    sc("RC-FT06", title="Partial fill, lost cancel answer, growing position: terminal partial and resized protection", gate="P5",
       owners=["E12"],
       injected={"faults": ["FILL_SCHEDULE", "DROP_RESPONSE"], "setup": "a resting entry fills 40%; the cancel of the rest loses its answer; another fill lands after the stop is placed"},
       expected=[
           "ORDER: protection is placed at the first fill (O5): WHOLE_POSITION closePosition cover, or QUANTITY cover = confirmed fill (C-22)",
           "STATE: the cancel with a lost answer leaves pending_op=CANCEL; GET by cid decides (O13); nothing is inferred from the missing answer",
           "STATE: the late fill is applied (O12): the order ends a terminal partial (CANCELED with executedQty kept, cum_qty monotone) and the unfilled reservation is released",
           "STATE: QUANTITY cover: the join reports WRONG_QUANTITY (RC-P03); core resizes the stop through gate.replace_stop (sbox places the full-size stop first, then cancels the old one by id), VERIFIED within protect.verify_deadline_ms of the growth",
           "STATE: WHOLE_POSITION cover: the join verifies cover of abs(positionAmt) without a new placement",
           "STATE: TWO_STOPS_COEXIST=TRUE: place-new, verify, cancel-old; whole cover at every step",
           "STATE: TWO_STOPS_COEXIST=FALSE_CLOSEPOSITION with a closePosition cover being moved: when the place-first answer is the U8 uniqueness error, sbox's zero-gap bridge completes the move (a gps reduceOnly quantity stop at the new trigger, cancel the old stop, place the new closePosition stop, cancel the bridge); cover never lapses and core sends no cancel-first sequence (AMENDMENT 5 E12, si-design G14 (6))",
           "STATE: TWO_STOPS_COEXIST=FALSE_ALL: sbox cancels first and places within protect.replace.max_gap_ms; if that placement also fails with the uniqueness error, one read decides: an own VALID_STOP covering the whole quantity is adopted and core gets MOVE_NOT_APPLIED (it may ask again), otherwise a gfl whole-position reduce-only close leaves",
           "TIMING: RC-U03 holds throughout",
       ],
       keys=["protect.verify_deadline_ms", "protect.replace.max_gap_ms"],
       switches=["CLOSEPOSITION_RULE", "TWO_STOPS_COEXIST"],
       wire=["WF-CXL-01", "WF-CXL-04", "WF-ALG-01", "WF-ALG-02", "WF-ALG-21", "WF-TIF-08"],
       depends=["WF-ALG-02 CLOSEPOSITION_RULE (switch-covered)", "WF-ALG-21 TWO_STOPS_COEXIST (switch-covered)"],
       amend=[am("AMENDMENT 5", "a move of protection uses gate.replace_stop",
                 "the stop move of 5.2 ('cancel, place, verify' when two stops cannot coexist) now runs inside sbox's gate.replace_stop; with a closePosition cover on Binance the U8 error is completed by the zero-gap bridge, so the max_gap_ms window remains only for FALSE_ALL"),
              am("AMENDMENT 5", "a protective stop move on Binance that gets the U8 uniqueness error",
                 "the FALSE_CLOSEPOSITION branch: sbox's zero-gap bridge (si-design G14 (6)); a MOVE_NOT_APPLIED answer means a stop at or tighter than S*_pos is already in place")],
       plan=[C06, E12T, P("O5 | SENT, ACKED | R RESULT executedQty>0"), P("fall back inside the deadline to QUANTITY cover"),
             P("If two stops cannot coexist (UNVERIFIED BX-PROBE-06), the move is cancel, place, verify"),
             P("a move of protection uses gate.replace_stop"), P("a protective stop move on Binance that gets the U8 uniqueness error")])

    sc("RC-FT07", title="Stop placement fails or stays INDETERMINATE: reduce-only close at the deadline", gate="P5", owners=["E12"],
       injected={"faults": ["ALGO_FAULT", "DROP_RESPONSE"], "variants": ["algo POST refused", "algo POST answer lost (the algo may exist)"]},
       variants=["the stop is refused", "the stop's answer is lost and the stop may exist"],
       expected=[
           "TIMING: if protection is not VERIFIED at protect.verify_deadline_ms after the first fill, a reduce-only MARKET close leaves (exempt from -1008 and min notional)",
           "STATE: the trade's exit reason is PROTECTION_UNVERIFIABLE; flat is verified by recon.flat_reads flat reads",
           "STATE: v2: the uncertain stop is resolved by GET algoOrder by clientAlgoId (USD-M) or openAlgoOrders + positionRisk + allOrders (COIN-M) (A12)",
           "LOG: v2: a stop that does exist is cancelled by id once flat (RC-P06 ORPHAN)",
           "EVENT: NTC.MISSING_PROTECTION / PROTECTION_MISSING until resolved",
       ],
       keys=["protect.verify_deadline_ms", "recon.flat_reads"],
       wire=["WF-ALG-01", "WF-ALG-05", "WF-ERR-01", "WF-ALG-17", "WF-ALG-22", "WF-FLT-10", "WF-RO-04"],
       plan=[C06, E12T, P("Verified within protect.verify_deadline_ms by the three-way join."),
             P("A12 | SENT | as O9 | none | UNKNOWN | USD-M: GET algoOrder by clientAlgoId.")])

    sc("RC-FT08", title="The exchange silently removes the stop: found by event or poll, re-placed in time", gate="P5", owners=["E12"],
       injected={"faults": ["ALGO_FAULT"], "kinds": ["SILENT_REMOVE", "unrequested CANCELED/EXPIRED event"]},
       variants=["with an unrequested ALGO_UPDATE CANCELED or EXPIRED", "silently, with no event"],
       expected=[
           "STATE: v1: the unrequested event with the position open gives PROTECTION_MISSING at once (A7, RC-P05)",
           "TIMING: v2: detected by the L-D algo poll within recon.poll_s.algo_orders (USD-M) or recon.poll_s.coinm_algo (COIN-M)",
           "STATE: re-placed and VERIFIED within protect.verify_deadline_ms of the detection; MANAGE wakes at P0 (outbox PROTECTION_MISSING)",
           "STATE: backstop: with the mark beyond the lost trigger for protect.backstop.breach_hold_s and no ALGO_UPDATE progress, a reduce-only close leaves (role bkp)",
           "LOG: one replacement stop per detection (RC-P07 removes any extra by id)",
       ],
       keys=["recon.poll_s.algo_orders", "recon.poll_s.coinm_algo", "protect.verify_deadline_ms", "protect.backstop.breach_hold_s"],
       wire=["WF-ALG-12", "WF-ALG-13", "WF-ALG-20", "WF-ALG-22"],
       notes=["SILENT_REMOVE is an injected failure (WF-ALG-12 UNVERIFIED as a Binance behaviour); the expected outcome is fixed by the plan."],
       plan=[C06, E12T, P("A7 | ACKED | S X=EXPIRED | position open"), P("COIN-M protection polled every recon.poll_s.coinm_algo."),
             P("Backstop: mark beyond the trigger for protect.backstop.breach_hold_s")])

    sc("RC-FT09", title="Stop REJECTED at trigger or stuck TRIGGERING: emergency reduce-only close", gate="P5", owners=["E12"],
       injected={"faults": ["ALGO_FAULT"], "kinds": ["REJECT_AT_TRIGGER", "STALL_TRIGGERING"]},
       variants=["REJECTED at trigger", "TRIGGERING without progress"],
       expected=[
           "STATE: v1: A5: PROTECTION_MISSING; Guard sends an emergency reduce-only MARKET close",
           "STATE: v2: A13: TRIGGERING longer than protect.trigger_stall_ms gives the emergency reduce-only close",
           "STATE: flat verified by recon.flat_reads reads; a leftover algo is cancelled by id or read as terminal",
           "LOG: the close is reduce-only with STP EXPIRE_MAKER (C-21) and no entry slippage cap (C-27)",
           "REPORT: FINISHED alone is never taken as a result (A4); the exit reason follows the engine order's real outcome",
       ],
       keys=["protect.trigger_stall_ms", "recon.flat_reads"], wire=["WF-ALG-10", "WF-ALG-11", "WF-RO-04", "WF-STP-04"],
       plan=[C06, E12T, P("A5 | ACKED, TRIGGERED | S X=REJECTED (rm = reason)"),
             P("A13 | ACKED, TRIGGERED | Q | stalled TRIGGERING longer than protect.trigger_stall_ms")])

    sc("RC-FT10", title="One open-order read fails: UNKNOWN, never MISSING, no duplicate stop", gate="P5", owners=["E12"],
       injected={"faults": ["DROP_RESPONSE"], "target": "GET openAlgoOrders fails; GET positionRisk succeeds"},
       expected=[
           "STATE: the protection join gives UNKNOWN, never MISSING (7.3, RC-P02)",
           "LOG: no new stop POST while the verdict is UNKNOWN",
           "EVENT: NTC.UNKNOWN_POSITION_STATE; entries on the symbol blocked; the reads are retried",
           "TIMING: still UNKNOWN at recon.max_resolve_s: treated as RC-P01 MISSING (place, verify or close) per the RC doc",
       ],
       keys=["recon.max_resolve_s"], wire=["WF-ALG-20", "WF-RD-09", "WF-ERR-09"],
       notes=["The recon.max_resolve_s escalation is in RC-P02 (RECONCILIATION.md); the plan 7.3 states only 'UNKNOWN, never MISSING'."],
       plan=[C06, E12T, P("If either open-order read fails, the verdict is UNKNOWN, never MISSING.")])

    sc("RC-FT11", title="Silent stream drop with a fill and a stop hit in the gap: detected, FULL run, belief corrected", gate="P5",
       owners=["E13"],
       injected={"faults": ["STREAM_DROP", "FILL_SCHEDULE"], "setup": "silence on the private stream; a fill and a stop hit happen inside it"},
       expected=[
           "TIMING: silence is detected when no ping/pong frame arrives for stream.user.silence_s (C-34): venue STALE, entries blocked",
           "ORDER: the private stream is reopened and BUFFERED before the FULL REST reads (L-F; no sequence number)",
           "STATE: the FULL run adopts the missed fill (userTrades, D10) and classifies the stop hit (algo FINISHED + engine fill -> STOP_LOSS_HIT, O06)",
           "REPORT: recon.report carries the change code BELIEF_CORRECTED",
           "TIMING: entries resume only after recon.stable_reads_required stable reads and recon.net.recover_hold_s",
           "STATE: the trade is CLOSED; leftover protection cancelled by id after the flat reads",
       ],
       keys=["stream.user.silence_s", "recon.stable_reads_required", "recon.net.recover_hold_s"],
       wire=["WF-STR-07", "WF-STR-08", "WF-RD-07", "WF-ALG-07"],
       status=UNV, why="the detection bound relies on the server pinging the private stream every 3 minutes, documented only for market streams and the WebSocket API (WF-STR-07)",
       depends=["WF-STR-07"],
       plan=[C06, E13T, P("L-F | stream gap"), P("A user stream can be silent for hours with no activity, so silence is judged on ping/pong frames")])

    sc("RC-FT12", title="Duplicate, reordered, overlapping or late events: one accounting, no regression", gate="P5", owners=["E13"],
       injected={"faults": ["STREAM_DUP", "STREAM_REORDER", "STREAM_DELAY"], "setup": "rotation overlap at stream.rotate_after_h; an event after a terminal state"},
       expected=[
           "STATE: one accounting per trade id: fill UNIQUE(venue, symbol, trade_id); duplicates ignored (D10)",
           "STATE: events deduplicated by client_id + x + X + z + t + M",
           "STATE: z never decreases and a terminal state never regresses (precedence Q > R > S)",
           "STATE: the double delivery of a make-before-break rotation is deduplicated",
           "EVENT: an event contradicting a terminal state is logged as a mismatch incident; the state is unchanged (O19)",
       ],
       wire=["WF-STR-08", "WF-STR-06", "WF-ERR-13"],
       plan=[C06, E13T, P("Dedupe key: client_id + x + X + z + t + M."), P("Precedence on conflict: Q beats R beats S (INV-09)."),
             P("O19 | any terminal | S/Q | contradicting evidence | unchanged | mismatch incident, logged")])

    sc("RC-FT13", title="Network down 5 minutes with a protected position and a stop hit; an entry in flight", gate="P5", owners=["E13"],
       injected={"faults": ["CONNECT_FAIL", "STREAM_DROP"], "duration_s": 300, "setup": "protected position; the stop hits inside the outage; variant: an entry in flight"},
       variants=["protected position only", "with an entry in flight when the network drops"],
       expected=[
           "EVENT: NTC.NETWORK_DOWN; entries blocked; in-flight writes INDETERMINATE",
           "LOG: probes with backoff 1-30 s and jitter; the request rate stays within rate.* (RC-U07)",
           "STATE: after reconnect: streams reopened and buffered, FULL over the outage window, the closure classified STOP_LOSS_HIT (O06), leftover protection cancelled by id",
           "STATE: v2: the in-flight entry is resolved by cid to at most one order (one POST per cid)",
           "TIMING: entries resume after recon.net.recover_hold_s",
       ],
       keys=["recon.net.recover_hold_s"], wire=["WF-ERR-08", "WF-ALG-07", "WF-ERR-04"],
       notes=["RECONCILIATION 9.2 gave FT13 to Phase 19; C-06 runs it in Phase 5 on SimExchange and Phase 19 re-runs it as a router drill."],
       plan=[C06, E13T, P("- probes with backoff 1-30 s and jitter, no storm;"),
             P("- reconnect the streams; FULL over the outage window; verify protection; hold recon.net.recover_hold_s; resume.")])

    sc("RC-FT14", title="429, then a 418 ban: non-essential traffic stops, protection holds, no second ban", gate="P5", owners=["E13"],
       injected={"faults": ["RATE_429", "BAN_418"]},
       expected=[
           "LOG: after the 429 only the PROTECT lane sends (E11); core keeps sending its weight-0 reduce-only placements (AMENDMENT 5)",
           "LOG: during the 418 ban zero requests reach the fake (no probes) until the ban ends",
           "STATE: protection holds (exchange-side stops untouched); no position is opened",
           "LOG: after the ban the rate stays below the limits; no second 418 in the run",
       ],
       wire=["WF-RL-03", "WF-RL-04", "WF-RL-01"],
       amend=[am("AMENDMENT 5", "after a 429 core keeps sending its weight-0 reduce-only placements",
                 "the safe box also enforces G13/G18 caps; a GUARD.RATE refusal of a protective request is retried once as attempt+1")],
       plan=[C06, E13T, P("- on 429: non-essential lanes stop; on 418: nothing is sent until the ban ends;"),
             P("on 429 only the PROTECT lane continues")])

    sc("RC-FT15", title="Router power cut with a LIVE position (core absent about 20 minutes)", gate="P5", owners=["E19"],
       injected={"faults": ["CRASH_AT (power cut)", "CLOCK_SKEW (host clock jump at restart)"],
                 "setup": "LIVE book on the fake venue; the venue keeps matching (fills, stop hits, funding) while core is down; the outage may cross 00:00 UTC"},
       expected=[
           "STATE: the K1 boot clock gate holds every signed request until wall time >= the persisted mark, realtime minus monotonic is stable for 30 s and a ClockOffsetEstimator round is USABLE",
           "ORDER: S0..S11 run in order; S7 protect-first is visible on the request log before any other dispatch",
           "STATE: closures during the gap are classified (O06)",
           "LOG: S8 ENTRY_GATE_CANCEL cancels our working LIVE entries by id after their fills are protected",
           "STATE: day-start equity is rebuilt from income time windows when the outage crossed 00:00 UTC (H5-08, D-24)",
           "STATE: AMENDMENT 3: with a durable lva_ and every E13 check passed, LIVE resumes by itself and a notice is sent; if a check fails, entries stay blocked and an alert is sent",
       ],
       wire=["WF-RD-10", "WF-RD-16", "WF-ALG-07"],
       amend=[AM3_LVA, am("AMENDMENT 3", "a restart with a durable lva_ resumes LIVE only after E13 passes",
                          "the AMENDMENT 3 test is this scenario's LIVE-resume half")],
       void=[s.void("8.1 at logon", "Windows logon task; the router power-cut model of E19 replaces it (C-06)"),
             s.void("live_authorized=false; entries wait for GO LIVE", "superseded by AMENDMENT 3 (durable lva_)")],
       notes=["Not listed in the E11-E16 test lists; it lives in E19's router power-cut model."],
       plan=[C06, P("- FT15 is re-expressed as a router power cut;"), E19SET,
             P("The router power-cut model: the venue keeps matching while core is down"), P("Rule K1, the boot clock gate (L9)"),
             P("S8: ENTRY_GATE_CANCEL of our working entries on the LIVE book"),
             P("Day-start equity is rebuilt from income by time windows if the outage crossed 00:00 UTC (H5-08, D-24).")])

    sc("RC-FT16", title="Windows sleep gap (void on the router)", gate="VOID", owners=[],
       expected=[],
       void=[s.void("Sleep gap (wall-clock minus monotonic)", "the router does not sleep; replaced by the host-clock-jump variant of RC-FT17 (C-06)")],
       notes=["Replacement: RC-FT17 variant v2 (E13 'a host clock jump of minutes at boot')."],
       plan=[C06, P("- FT16 (Windows sleep gap) is void and replaced by a host-clock-jump variant of FT17;"),
             P("- a host clock jump of minutes at boot (replaces FT16).")])

    sc("RC-FT17", title="Clock skew +1500 ms: definitive -1021, resync, no resend loop; host clock jump at boot", gate="P5",
       owners=["E11", "E13"],
       injected={"faults": ["CLOCK_SKEW"], "offset_ms": 1500, "variant_2": "host wall clock jumps by minutes at boot"},
       variants=["+1500 ms skew while running", "host clock jump of minutes at boot (replaces RC-FT16)"],
       expected=[
           "STATE: v1: -1021 is AUTH_OR_CLOCK, a definitive refusal with no order (C-10); the order is REJECTED (O8)",
           "STATE: v1: a ClockOffsetEstimator round is triggered (K3); no resend loop (N3: no entry retry)",
           "EVENT: NTC.CLOCK_SKEW while |offset| + uncertainty > time.offset_alarm_ms: entries blocked; reads and protective writes continue",
           "LOG: one POST per cid",
           "STATE: v2: the wall-clock step invalidates the samples and a new round starts (K3); K1 holds signed requests until stable",
           "STATE: v2: the journal is ordered by sequence and monotonic time, never by host wall time",
       ],
       keys=["time.offset_alarm_ms"], wire=["WF-TIME-01", "WF-RD-16"],
       plan=[C06, E11T, P("-1021 stays AUTH_OR_CLOCK, a definitive refusal with no order."),
             P("- |offset| + uncertainty > time.offset_alarm_ms gives NTC.CLOCK_SKEW"),
             P("- a wall-clock step invalidates the samples and starts a new round;"), P("- a host clock jump of minutes at boot (replaces FT16).")])

    sc("RC-FT18", title="Journal from an older backup; foreign order and position on an active symbol", gate="P5", owners=["E13"],
       injected={"faults": ["FOREIGN_ORDER", "FOREIGN_POSITION"], "setup": "core.db restored from an older backup: our-prefix orders exist without journal rows"},
       expected=[
           "STATE: our-prefix orders without a journal row (D14, RC-O02): entry types (ent, add, rpl) cancelled by id; protective and closing types adopted and checked against the position",
           "EVENT: DURABILITY_VIOLATION and an EXCHANGE_FAULT trip input",
           "LOG: N13: before any dispatch on the symbol, every candidate cid of every surviving intent (attempts 0..exec.retry.reduce_only_attempts) is queried by id",
           "STATE: the foreign order and position freeze the symbol and are never touched: zero requests carry a foreign id (N11); reported; Risk counts the foreign position through AccountReader (D3)",
           "STATE: other symbols keep trading",
       ],
       keys=["exec.retry.reduce_only_attempts"], wire=["WF-STR-20", "WF-ID-06", "WF-RD-04", "WF-RD-01"],
       depends=["WF-STR-20 foreign-order visibility on the stream (UNVERIFIED; the reads also show them)"],
       amend=[am("AMENDMENT 5", "D14 does not apply to a gps, gfl or gfd order whose cid is in sbox_sent_cids",
                 "a guard-role order that sbox reports SENT is adopted as GUARD_BACKSTOP with no DURABILITY_VIOLATION, no EXCHANGE_FAULT input and no N13 sweep")],
       plan=[C06, E13T, P("D14 | our-prefix order with no journal row"), P("N13: after a lost commit"), P("D3 | foreign position or order"),
             P("N11: foreign orders and positions are never cancelled, closed or protected.")])

    sc("RC-FT19", title="External close, liquidation or ADL while local state is open: classified, leftovers cancelled", gate="P5",
       owners=["E13"],
       injected={"faults": ["EXTERNAL_CLOSE", "LIQUIDATE", "ADL"]},
       variants=["EXTERNAL_CLOSE", "LIQUIDATE", "ADL (full or partial)"],
       expected=[
           "STATE: O06 classifies the closure: autoclose- -> LIQUIDATION; adl_autoclose -> ADL; algo FINISHED with a fill -> STOP/TP/TRAIL hit; our close -> normal; anything else -> EXTERNAL_CLOSE",
           "LOG: leftover stops are cancelled by id after recon.flat_reads flat reads, never in bulk",
           "EVENT: v2: a LIQUIDATION of our position is an EXCHANGE_FAULT trip input (C-25, U7): new entries wait for his RESUME",
           "STATE: v3 partial ADL: the trade continues with the reduced quantity and protection is checked against it",
           "REPORT: the outbox carries the trade's exit reason (LIQUIDATION, ADL or EXTERNAL_CLOSE)",
       ],
       keys=["recon.flat_reads"], wire=["WF-STR-17", "WF-STR-18", "WF-RD-12"],
       void=[s.void("REVIEW queued", "the review queue is not a Phase 5 surface; Phase 5 emits the exit reason on the outbox (the learning owner consumes it)")],
       plan=[C06, E13T, P("C-25 A liquidation of our position"), P("(e) a LIQUIDATION of our position (U7);")])

    sc("RC-FT20", title="Double dispatch of one intent: duplicate refused; a leak is cancelled and reduced", gate="P5", owners=["E11"],
       injected={"faults": [], "setup": "the same ti_ submitted repeatedly and concurrently; a second working order for one ti_ injected"},
       expected=[
           "STATE: a repeated submit with the same ti_ returns the stored intent with RISK.DUPLICATE_INTENT (N9)",
           "LOG: 20 concurrent identical intents give exactly one dispatch",
           "STATE: injected leak: the extra order is cancelled by id, a reduce-only close of exactly the excess leaves (role xsc), the symbol is frozen and an EXCHANGE_FAULT input recorded (N12, RC-O11)",
       ],
       wire=["WF-ID-01", "WF-CXL-01"],
       plan=[C06, E11T, P("the \"BUY BUY BUY BUY\" test: 20 concurrent identical intents give 1 dispatch;"),
             P("N9: the same ti_ resubmitted returns the stored intent (RISK.DUPLICATE_INTENT)."), P("N12: excess exposure for one ti_")])

    sc("RC-FT21", title="WITHDRAW event; unexplained balance drift; funding-explained drift", gate="P5", owners=["E13"],
       injected={"faults": ["ACCOUNT_EVENT"], "kinds": ["WITHDRAW", "ADMIN_WITHDRAW", "unexplained drift", "FUNDING_FEE drift"]},
       variants=["ACCOUNT_UPDATE m=WITHDRAW or ADMIN_WITHDRAW", "unexplained balance drift", "drift explained by FUNDING_FEE"],
       expected=[
           "STATE: v1: ACCOUNT_ALERT, HALTED, NTC.WITHDRAWAL_PERMISSION_DETECTED and the LiveAuthorization voided (D5)",
           "STATE: v2: drift beyond max(recon.tol.balance_fraction x equity, recon.tol.balance_min_units) gives NTC.EXCHANGE_INCONSISTENT (DEGRADED) and HALTED after recon.max_resolve_s",
           "STATE: v3: the funding-explained drift is adopted and the flow goes to the P4 day ledger",
           "STATE: protection and reduce-only management continue while HALTED",
       ],
       keys=["recon.tol.balance_fraction", "recon.tol.balance_min_units", "recon.max_resolve_s"],
       wire=["WF-ACC-01", "WF-RD-10", "WF-STR-11", "WF-STR-12"],
       amend=[am("AMENDMENT 5", "A withdrawal, transfer or non-futures write permission SEEN ON any key refuses every risk-increasing write on every venue",
                 "the safe box's withdrawal lock refuses risk-increasing writes on every venue at the same time; reductions pass")],
       plan=[C06, E13T, P("D5 | wallet balance per asset vs expected")])

    sc("RC-FT22", title="AI harness killed, then the human's emergency stop", gate="P5", owners=["E16"],
       injected={"faults": ["KILL_HARNESS"], "then": "emergency.stop on core.sock (portal, or `ssh deploy@172.31.0.2 emergency stop`)"},
       expected=[
           "STATE: Emergency Stop (7.7): live_authorized=false (the durable lva_ voided, AMENDMENT 3) and a USER_STOP trip",
           "LOG: both order stores are listed (openOrders and openAlgoOrders) before any cancel",
           "LOG: our entry-type orders are cancelled by id; never allOpenOrders, never a foreign order (C-23)",
           "STATE: verified protection is kept",
           "LOG: a reduce-only MARKET close for each position whose protection is unverified; no stop level is invented (RC-E01)",
           "STATE: with no AI, Guard acts alone and HOLD_PROTECTED applies",
       ],
       wire=["WF-CXL-01", "WF-ALG-20", "WF-RD-04", "WF-FBD-02"],
       amend=[am("AMENDMENT 5", "it calls halt in sbox.", "the press also sets the global HALT in sbox: risk-increasing writes refused on every venue, risk-reducing ones pass")],
       notes=["RECONCILIATION 9.2 gave FT22 to Phase 19; C-06 runs it in Phase 5."],
       plan=[C06, E16T, P("- Emergency Stop:"), P("C-23 Kill switch and emergency cancel")])

    sc("RC-FT23", title="Disk full plus harness killed, then Close All (variant: emergency boot with the database full)", gate="P5",
       owners=["E5", "E16"],
       injected={"faults": ["DB_FAULT (core.db full)", "KILL_HARNESS"], "then": "emergency.close_all"},
       variants=["Close All in the running core", "core restarted into emergency boot with core.db full"],
       expected=[
           "STATE: entries are refused with NTC.AUDIT_UNWRITABLE or NTC.DB_CORRUPTION (INV-20)",
           "STATE: safety exits are recorded in the EmergencyJournal (journal_source=EMERGENCY) after at most exec.journal.db_timeout_ms",
           "LOG: Close All (7.7): entries cancelled by id; a reduce-only MARKET per symbol, largest notional first (role kfl); two flat reads; leftover protection cancelled by id",
           "STATE: v2: emergency mode reads settings from the emergency configuration (EC) only, takes core's flock and never opens core.db",
           "STATE: after space is freed EJ_REPLAY merges the journal idempotently and the audit chain verifies",
       ],
       keys=["exec.journal.db_timeout_ms", "exec.ejournal.prealloc_mb", "recon.flat_reads"],
       wire=["WF-RO-04", "WF-CXL-01", "WF-RD-09"],
       amend=[AM5_GATE],
       extra_assert=["RC-U09 (RECONCILIATION 9.1; the plan's E19 list names RC-U01..U08)"],
       plan=[C06, E16T, P("- core.db full gives the EmergencyJournal path (unit part of RC-FT23);"),
             P("Entries and AI actions never fall back (INV-20)."), P("- Close All:"),
             P("Replay and merge are idempotent by key and run before the entry gate reopens (EX-18).")])

    sc("RC-FT24", title="core killed, then the emergency close-all boot", gate="P5", owners=["E16"],
       injected={"faults": ["CRASH_AT (SIGKILL core)"], "then": "`core --emergency CLOSE_ALL`"},
       expected=[
           "STATE: emergency mode closes every position (7.7 Close All) and exits HALTED",
           "STATE: while core still holds the single-instance flock, emergency mode refuses and points to core.sock",
           "STATIC: ctl holds no key (AMENDMENT 5: only sbox holds a key or signer)",
           "LOG: only EC, the gate, the trade face and the EmergencyJournal are used; core.db is not opened",
       ],
       amend=[AM5_GATE], extra_assert=["RC-U09"],
       plan=[C06, E16T, P("takes the same single-instance flock as core"), P("if core holds the lock, it refuses and points to core.sock;"),
             P("Core (uid 1001) holds NO secret")])

    sc("RC-FT25", title="Crash in the middle of Close All or of a repair: resumed from a fresh listing, never over-closed", gate="P5",
       owners=["E16"],
       injected={"faults": ["CRASH_AT"], "crash_points": ["CP-5 mid Close All", "CP-6 mid repair"]},
       expected=[
           "STATE: each step is journaled before it acts; the restart resumes from a fresh exchange listing",
           "LOG: per symbol the total reduce-only quantity sent never exceeds abs(positionAmt) at the fresh listing (no over-close)",
           "STATE: deterministic system-intent ids (trigger_ref = job kind + outbox event id) re-derive the same cid, so a step is not sent twice",
           "LOG: RC-U01 holds across the crash",
       ],
       plan=[C06, E16T, P("M§54 procedures (each idempotent, restartable, journaled step by step before it acts"),
             P("System intents (Guard, emergency, repairs) get deterministic ids")])

    sc("RC-FT26", title="Corrupt database at start with open positions: HALTED start from EC and the exchange", gate="P5", owners=["E16"],
       injected={"faults": ["DB_FAULT (core.db corrupt)"], "variant": "emergency stop pressed while HALTED"},
       variants=["corrupt core.db at start", "plus emergency stop while HALTED"],
       expected=[
           "STATE: S1 fails (PRAGMA quick_check) and core starts HALTED with the emergency configuration plus the exchange listing only (RC-15)",
           "STATE: exchange settings come from EC, not from the failed database (file-access trace)",
           "STATE: state is rebuilt from the exchange with ownership by the cid format; protective actions only, no entry",
           "STATE: v2: the Emergency Stop procedure of 7.7 runs (as RC-FT29 stop)",
       ],
       extra_assert=["RC-U09"],
       plan=[C06, E16T, P("S1: process guard; bootstrap; Store single writer; PRAGMA quick_check; migrations.")])

    sc("RC-FT27", title="CLI killed with a write tool in flight", gate="P6", owners=[],
       expected=[],
       notes=["Needs the AI harness (Phase 6); in Phase 5 the closest path is E18 tool.sock (PAPER/SIM) if built."],
       plan=[C06, P("- FT27 needs the AI harness and moves to Phase 6.")])

    sc("RC-FT28", title="Bad inputs and degraded exchange: no order, positions untouched, unknown enum is UNKNOWN", gate="P5",
       owners=["E13"],
       injected={"faults": ["stale or invalid price", "book gap", "RiskEngine exception", "5XX storm", "TRADING_CANCEL_ONLY", "unknown status enum"]},
       expected=[
           "STATE: stale or invalid price, a book gap or a RiskEngine exception gives NO_TRADE or RISK.CALC_FAILURE; zero risk-increasing requests",
           "STATE: positions untouched; reduce-only closes and cancels are still attempted",
           "STATE: a 5XX storm gives INDETERMINATE outcomes resolved by query, never resent",
           "STATE: TRADING_CANCEL_ONLY: no new order is sent; cancels by id work",
           "STATE: an unknown status enum value is UNKNOWN, never success (O15)",
       ],
       wire=["WF-SYM-05", "WF-STR-09", "WF-ERR-09"],
       void=[s.void("malformed AI output", "the AI harness is Phase 6; in Phase 5 only E18's strict tool.sock schema (if U3 yes) exercises it")],
       plan=[C06, E13T, P("O15 | any non-terminal | S/Q | unknown enum value"), P("- UNKNOWN is never success, and an unknown enum value is UNKNOWN;")])

    sc("RC-FT29", title="core.db deleted with open positions (one unprotected) and resting entries, then emergency close-all", gate="P5",
       owners=["E16"],
       injected={"faults": ["DB_FAULT (core.db missing)"], "then": "`core --emergency CLOSE_ALL`"},
       variants=["core.db deleted", "core.db corrupt", "core hung", "stop instead of close-all", "newest EC slot torn", "both EC slots torn"],
       expected=[
           "STATE: emergency boot reads EC only (the older slot when the newest is torn)",
           "LOG: the account is listed from the exchange (positions, openOrders, openAlgoOrders)",
           "LOG: close-all: every listed position closed reduce-only, largest notional first; leftover protection cancelled after recon.flat_reads flat reads",
           "STATE: ends HALTED; the EmergencyJournal holds every step; core.db is neither read nor written (file-access trace)",
           "LOG: v4 stop: entry-type orders (by cid format) cancelled by id; verified protection kept; the unprotected position closed without a stop being placed (RC-E01); foreign orders untouched",
           "LOG: v6: no state-changing request; a notification; exit (OQ-RC-06)",
           "STATIC: the dispatch path imports neither trader.store nor trader.execution.oms (EX-T06, AR-P-05-DISPATCH)",
       ],
       keys=["recon.flat_reads"], wire=["WF-RD-04", "WF-ALG-20", "WF-RD-09", "WF-STR-20"],
       amend=[AM5_GATE],
       open_items=["v3 'core hung': E16 makes emergency mode refuse while core holds the flock; ending a hung core belongs to the Phase 19 watchdog (C-16, EX-T10). The lead should move v3 to Phase 19 or name the Phase 5 path."],
       extra_assert=["RC-U09"],
       notes=["RECONCILIATION 9.2 gave FT29 to Phase 19; C-06 runs it in Phase 5 on SimExchange (E16) and in the container with core.db absent."],
       plan=[C06, E16T, P("a stop level is never invented without the DB (RC-E01);"), P("it exits HALTED."),
             P("if core holds the lock, it refuses and points to core.sock;")])

    sc("RC-FT30", title="Late order after ABSENT: quarantine blocks the second entry; the 90 s residual is an example", gate="P5",
       owners=["E13"],
       injected={"faults": ["DROP_RESPONSE", "STREAM_DROP", "QUERY_LAG"], "lag_ms": [12000, 90000], "positions": "LAG",
                 "setup": "entry executed, answer dropped, stream silent for the window; a scripted trigger yields a new ENTER on the symbol at +6 s, +30 s and (90 s variant) after recon.absent.quarantine_s; then the first order becomes visible and fills"},
       variants=["12 s lag", "90 s lag (beyond recon.absent.quarantine_s)"],
       expected=[
           "STATE: the dropped-answer entry becomes UNKNOWN; after the horizon and every O17 check it is ABSENT; intent FAILED; the quarantine starts (Q01)",
           "STATE: v1: the new ENTER at +6 s and +30 s is refused SYMBOL_FROZEN; no second ti_ approved; the reservation stays held (RC-U08)",
           "STATE: v1: at +12 s the first order is adopted by cid (O18, RC-Q04), protection verified, incident, BELIEF_CORRECTED; one order, one position",
           "STATE: v2: the new ENTER passes the Q05 read (flat) and fills; the late fill is found by stream or poll and its quantity closed reduce-only (N12, RC-O11, role xsc)",
           "TIMING: v2: exposure above the approved quantity lasts at most until the next detection (at most recon.poll_s.positions with the stream down); tested as an example, never as a property",
       ],
       keys=["recon.absent.quarantine_s", "recon.poll_s.positions", "exec.settle_window_ms"],
       wire=["WF-ERR-12", "WF-ERR-01", "WF-RD-02", "WF-RD-09"],
       void=[s.void("Variant with an armed stop (EX-63)", "preplaced_stop stays UNPROVEN and no armed-stop path is built (C-32)")],
       status=UNV, why="the REST lag bound after an accept is undocumented (RC-A12); the 60 s quarantine is a proposal, so the 90 s case is a residual shown by example",
       depends=["RC-A12 lag bound", "WF-ERR-12"],
       open_items=["The expected lines assume QUERY_LAG positions=LAG (positionRisk also hides the fill, the worst case for O17). Whether positionRisk lags is unknown (RC-A12). With positions=IMMEDIATE, O17's last check (positionRisk unchanged) fails, so no ABSENT is decided: the order stays UNKNOWN and the new position is unexplained (D2) until the lag ends. E13 should add that variant's outcomes, or the lead pins LAG for FT30."],
       plan=[C06, E13T, P("The REST query lag after an accept has no documented bound."), P("O18 | ABSENT | S/Q | an order or fill carrying the cid appears"),
             P("protect.preplace.* stays deferred: the armed stop is UNPROVEN and no code path is built.")])

    sc("RC-FT31", title="A resting entry is working when core dies: adopted, fills protected first, the rest cancelled before RUNNING",
       gate="P5", owners=["E13"],
       injected={"faults": ["CRASH_AT (core killed)", "FILL_SCHEDULE"], "setup": "a resting LIMIT entry of ours works at the exchange; core is killed and restarts"},
       variants=["plain restart", "a daily-loss latch with breach action BLOCK_ONLY begins", "part of the order fills while core is down"],
       expected=[
           "STATE: the working entry is found (RC-O01), linked and adopted",
           "ORDER: v3: the fill made during the outage is protected first (RC-D01, RC-P01) and the incident reported",
           "LOG: the remainder is cancelled by id (S8 ENTRY_GATE_CANCEL) before the state is RUNNING; no new entry is dispatched before RUNNING",
           "STATE: no order of ours rests on the exchange once the cancel is read back",
           "STATE: AMENDMENT 3: with a durable lva_ and E13 passed, LIVE resumes after RUNNING and a new entry is allowed without a GO LIVE press",
           "STATE: v2: the working entry is cancelled as in EX-T18 (c)",
       ],
       wire=["WF-RD-04", "WF-CXL-01", "WF-RD-07"],
       amend=[AM3_LVA],
       void=[s.void("the Windows Update restart; the PC wakes from sleep", "router: re-expressed as a container restart / power cut (E19 model)"),
             s.void("the AC adapter is removed", "no battery signal on the router (no NTC.POWER_ON_BATTERY in src); VOID until a UPS signal exists")],
       open_items=["S8 cancels working LIVE entries at every start (7.6). It was written for 'live_authorized=false after restart'; AMENDMENT 3 makes LIVE survive restarts. The plan text still says S8 cancels; the lead should confirm S8 stays unconditional under a durable lva_."],
       plan=[C06, E13T, P("S8: ENTRY_GATE_CANCEL of our working entries on the LIVE book"), P(AM3)])

    return {
        "meta": {
            "table": "RC-FT expected outcomes (docs/RECONCILIATION.md 9.2; P5 PLAN C-06; E11-E13, E16, E19 campaigns)",
            "task": "P5-P2",
            "source_table": h.DOCROW(h.RCDOC, "RC-FT01"),
            "gate_rule": [C06, P("- FT15 is re-expressed as a router power cut;"),
                          P("- FT16 (Windows sleep gap) is void and replaced by a host-clock-jump variant of FT17;"),
                          P("- FT27 needs the AI harness and moves to Phase 6."),
                          P("Phase 19 re-runs the emergency and recovery set as drills on the router, with no Phase 5 code change.")],
            "always_assert": {"ids": ["RC-U01", "RC-U02", "RC-U03", "RC-U04", "RC-U05", "RC-U06", "RC-U07", "RC-U08"],
                              "plan": [P("- RC-U01..U08 asserted after every run.")],
                              "doc": [h.DOCROW(h.RCDOC, f"RC-U0{i}") for i in range(1, 10)]},
            "switch_rule": "every scenario runs under every switch variant of wire_facts.json switches (RC-A01)",
            "crash_points": {"doc": ["CP-1 intent journaled, before send", "CP-2 request written, response unread",
                                     "CP-3 response read, before OMS commit", "CP-4 fill committed, before protection",
                                     "CP-5 mid-emergency step", "CP-6 mid-repair"],
                             "plan": ["CP-1", "CP-2a", "CP-2b", "CP-3", "CP-4", "CP-4s", "CP-C", "CP-T", "CP-SBX", "CP-PWR"],
                             "plan_cite": [P("test_crash_points.py (in-process SimulatedCrash at CP-1, CP-2a, CP-2b, CP-3, CP-C)"),
                                           P("Cases: CP-1, CP-2a, CP-2b, CP-3, CP-4, CP-4s, CP-C, a kill during repair")]},
            "kinds": {"LOG": "the venue request log", "STATE": "Store/OMS/intent/trade/NTC state", "EVENT": "outbox or NTC event",
                      "REPORT": "ExecutionReport / recon.report", "TIMING": "a virtual-time bound", "ORDER": "an ordering on the log",
                      "STATIC": "a static or naming check"},
        },
        "rows": rows,
    }
