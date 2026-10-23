"""EX-T expected-outcome table (docs/EXECUTION.md 14 as amended by P5 PLAN C-05, C-06, C-13, C-32 and AMENDMENTS 3-5).

Loaded by build_tables.py.
"""

from __future__ import annotations


def build(h) -> dict:
    P = h.P
    s = h.scen
    UNV = s.UNV
    rows, sc = s.make(h, h.EXDOC)

    def am(name, anchor, effect, near=None):
        return s.amendment(h, name, anchor, effect, near)

    C05 = P("- CP-J1..J4 and EX-T01..T05/T16 enter the gate.")
    E19SET = P("- The Phase 5 gate set (C-06): RC-FT01..FT15, FT17..FT26, FT28..FT31; the clock-jump variant;")
    E16T = P("- EX-T01..T05, T12, T16, T18;")
    SINK = P("Sink chain for safety exits only")
    NOFALL = P("Entries and AI actions never fall back (INV-20).")
    UNPROVEN = P("protect.preplace.* stays deferred: the armed stop is UNPROVEN and no code path is built.")
    AM5_GATE = am("AMENDMENT 5", "Emergency mode signs only through the gate.",
                  "every signed request leaves through sbox; with the gate down emergency mode records NTC.GATE_DOWN and exits HALTED")
    SHADOW_VOID = s.void("PAPER and SHADOW behave the same / identically", "SHADOW is void (RULES-PRECEDENCE void row 3); the PAPER half stays (D-37)")

    sc("EX-T01", title="F-06: core.db locked and the stop silently removed: protection through the EmergencyJournal", gate="P5",
       owners=["E5", "E16"], mandatory=True,
       injected={"faults": ["DB_FAULT (core.db locked)", "ALGO_FAULT (SILENT_REMOVE)"]},
       variants=["A: stop placement works", "B: stop placement keeps failing"],
       expected=[
           "STATE: A: the stop is placed through the EmergencyJournal (journal_source=EMERGENCY) after at most exec.journal.db_timeout_ms and VERIFIED within protect.verify_deadline_ms of virtual time",
           "TIMING: B: the reduce-only close leaves inside protect.verify_deadline_ms of the detection (the fallback costs at most one exec.journal.db_timeout_ms)",
           "STATE: B: flat verified; leftovers cancelled by id",
           "STATE: after the lock is released EJ_REPLAY merges; every key unique; the audit chain verifies",
           "LOG: no second request for any key in the log",
           "STATE: entries are refused throughout (INV-20)",
       ],
       keys=["exec.journal.db_timeout_ms", "protect.verify_deadline_ms"],
       wire=["WF-ALG-12", "WF-ALG-01", "WF-RO-04"],
       plan=[C05, E16T, E19SET, SINK, NOFALL, P("Replay and merge are idempotent by key and run before the entry gate reopens (EX-18).")])

    sc("EX-T02", title="Disk full with a protection failure; variant: the human presses CLOSE ALL", gate="P5", owners=["E5", "E16"],
       injected={"faults": ["DB_FAULT (core.db full)", "ALGO_FAULT"]},
       variants=["protection failure handled by Guard", "CLOSE ALL pressed in the running core"],
       expected=[
           "STATE: safety exits succeed through the preallocated EmergencyJournal (exec.ejournal.prealloc_mb)",
           "LOG: v2: one reduce-only MARKET close per symbol, largest notional first; flat verified; leftover protection cancelled by id",
           "STATE: entries end NOT_SENT",
           "STATE: after space is freed the journal is replayed and merged",
       ],
       keys=["exec.ejournal.prealloc_mb"], wire=["WF-RO-04", "WF-CXL-01"],
       plan=[C05, E16T, E19SET, P("File /data/state/emergency/<boot_id>.ejl, preallocated to exec.ejournal.prealloc_mb"), P("- Close All:")])

    sc("EX-T03", title="Both journals fail with an unprotected position; killed after the close is sent", gate="P5", owners=["E5", "E16"],
       injected={"faults": ["DB_FAULT (core.db)", "DB_FAULT (emergency journal)", "CRASH_AT after the close is sent"]},
       expected=[
           "STATE: the reduce-only close is dispatched through the VolatileJournal after the alert (reduce-only and protective only)",
           "STATE: entries are refused",
           "STATE: at restart the close is adopted by its cid prefix (RC-O02: closing types adopted)",
           "EVENT: the close is an our-prefix order with no journal row, so D14 also applies: DURABILITY_VIOLATION and an EXCHANGE_FAULT trip input (new entries wait for his RESUME); the AMENDMENT 5 exemption covers only the gps, gfl and gfd guard roles that sbox reports SENT",
           "LOG: N13: before any dispatch on the symbol, every candidate cid of every surviving intent (attempts 0..exec.retry.reduce_only_attempts) is queried by id",
           "LOG: no second close is sent",
       ],
       keys=["exec.retry.reduce_only_attempts"],
       wire=["WF-RD-04", "WF-RD-01"],
       open_items=["A VolatileJournal close has no durable row by design, so D14 (written for a lost commit or an old backup) reads it as a durability violation and an EXCHANGE_FAULT input. The tables follow the plan as written (fail closed). The lead should confirm this, or exempt closes the VolatileJournal sent (that needs a record of them that survives the crash)."],
       plan=[C05, E16T, E19SET, SINK, NOFALL, P("D14 | our-prefix order with no journal row"), P("N13: after a lost commit"),
             P("D14 does not apply to a gps, gfl or gfd order whose cid is in sbox_sent_cids")])

    sc("EX-T04", title="Database commit late after the fallback (CP-J1); tx1 commits and tx2 fails (CP-J4)", gate="P5",
       owners=["E5", "E16"],
       injected={"faults": ["DB_FAULT (write exceeds the timeout)", "CRASH_AT CP-J1", "DB_FAULT (tx2 fails) CP-J4"]},
       variants=["CP-J1: the database commit lands after the EmergencyJournal fallback", "CP-J4 for a safety exit", "CP-J4 for an entry"],
       expected=[
           "LOG: v1: one request only",
           "STATE: v1: replay yields one row per key; the degraded-database state skips the timeout for the next safety exit",
           "STATE: v2: the safety exit is re-recorded in full in the EmergencyJournal and sent once",
           "STATE: v3: the entry ends NOT_SENT with its order closed NOT_SENT",
       ],
       keys=["exec.journal.db_timeout_ms"],
       notes=["'db.degraded skips the timeout' is EXECUTION.md wording; the plan's E5 states the sink chain and the db timeout only."],
       plan=[C05, E16T, E19SET, SINK, P("O2 | CREATED | L | local validation, recheck, LiveGate or sink failure; or restart finds no tx2")])

    sc("EX-T05", title="Torn EmergencyJournal tail; crash during replay; a hash-chain break", gate="P5", owners=["E5", "E16"],
       injected={"faults": ["torn tail record", "CRASH_AT CP-J2", "CRASH_AT CP-J3", "hash-chain break mid-file"]},
       variants=["torn tail", "crash during replay (CP-J2, CP-J3)", "hash-chain break in the middle of a file"],
       expected=[
           "STATE: the last intact record gives the stage reached",
           "STATE: replay resumes from its checkpoint and is idempotent (twice gives the same chain)",
           "STATE: a mark_sent without a result is UNKNOWN and resolved by query; nothing is resent",
           "STATE: v3: EJ_CHAIN_BREAK, HALTED; rows still replayed marked UNVERIFIED; every readable key is in KEYS",
       ],
       plan=[C05, E16T, E19SET, P("One JSON line per step, fsync before the exchange call, its own hash chain, torn-tail detection."),
             P("- replay idempotence (twice gives the same chain);")])

    sc("EX-T06", title="The dispatch path reaches neither Store nor OMS; emergency boot with core.db absent", gate="P5_STATIC",
       owners=["E0", "E11", "E16"],
       injected={"faults": ["static import graph", "DB_FAULT (core.db absent)"]},
       expected=[
           "STATIC: AR-P-05-DISPATCH: source_modules trader.execution.dispatch, trader.execution.emergency, trader.execution.ejournal, trader.execution.volatile, trader.sys.control.emergency_mode; forbidden: trader.store, trader.execution.oms, trader.bus, trader.recon, trader.risk, trader.agent, trader.tools, trader.learn, trader.admin.api, trader_dash, trader_ctl, trader_harness, trader_shim, trader_lab; allow_indirect_imports = false (copied from plan 4.1 (c))",
           "STATE: the emergency close is sent using only EC, the gate (AMENDMENT 5), the trade face and the EmergencyJournal (as RC-FT29)",
       ],
       wire=["WF-RD-04"], amend=[AM5_GATE],
       notes=["The doc's names Gateway, Scheduler and Learn map onto the plan's forbidden packages (trader.agent, trader.tools, trader.learn)."],
       plan=[P("AR-P-05-DISPATCH (EX-T06 / RC-14):"), P("source_modules: trader.execution.dispatch, trader.execution.emergency"),
             P("forbidden: trader.store, trader.execution.oms, trader.bus"),
             P("EX-T06/RC-14: E0 contract, proven in E11;")])

    sc("EX-T07", title="Kill right after the fill with preplaced_stop UNPROVEN: the unprotected window is recorded (W2)", gate="P5",
       owners=["E19"],
       injected={"faults": ["KILL_CORE at CP-A2 right after the fill"], "switch": "preplaced_stop UNPROVEN (the only value reachable)"},
       expected=[
           "LOG: no pre-placed (armed) stop request exists before the entry fills",
           "TIMING: the interval without protection on the simulated exchange equals the restart delay",
           "REPORT: the report records the interval as W2 (the window is shown, not hidden)",
           "ORDER: at restart protect-first places and verifies the stop before any other dispatch (S7)",
       ],
       void=[s.void("Switch preplaced_stop ACCEPTED (armed run)", "no armed-stop code path is built in Phase 5 (C-32); E19 runs the UNPROVEN control only")],
       plan=[E19SET, UNPROVEN, P("preplaced_stop = UNPROVEN"), P("S7: PROTECT FIRST.")])

    sc("EX-T08", title="Armed-stop failure matrix under UNPROVEN: no armed stop is ever placed", gate="P5", owners=["E19"],
       injected={"faults": ["REJECTED", "EXPIRES_AT_FLAT", "OPENS_EXPOSURE", "TRIGGER_NOOP", "KILL_CORE at CP-A1", "entry ABSENT"],
                 "switch": "preplaced_stop UNPROVEN"},
       expected=[
           "LOG: in every matrix row zero conditional orders are sent before the entry's first fill",
           "STATE: the entry follows the normal path; protection is placed after the first fill (EX-60 path)",
           "STATE: the ABSENT row leaves no stop to keep (none was placed); the quarantine runs as RC-Q01",
       ],
       void=[s.void("the six armed-stop outcomes (REJECTED: no entry; EXPIRES_AT_FLAT; OPENS_EXPOSURE latch; TRIGGER_NOOP; CP-A1 cancel; ABSENT keeps the stop)",
                    "they need an armed stop, which is not built in Phase 5 (C-32); they return with protect.preplace.*")],
       plan=[E19SET, UNPROVEN, P("preplaced_stop = UNPROVEN")])

    sc("EX-T09", title="Process frozen between the fill and the stop under UNPROVEN: the window equals the freeze (W3)", gate="P5",
       owners=["E19"],
       injected={"faults": ["FREEZE_PROCESS (SIGSTOP of core on the router) between the fill and the stop"], "switch": "preplaced_stop UNPROVEN"},
       expected=[
           "TIMING: the unprotected window equals the freeze and is recorded as W3",
           "ORDER: on resume, protect-first places and verifies the stop before the entry gate reopens",
       ],
       void=[s.void("Armed: zero time without protection", "no armed stop in Phase 5 (C-32)"),
             s.void("sleep", "on the router the freeze is a process stop, not a laptop sleep")],
       plan=[E19SET, UNPROVEN])

    sc("EX-T10", title="Dead-core sweep (watchdog)", gate="P19", owners=[],
       expected=[],
       notes=["protect.watch.* stays with Phase 19 and the supervisor auto-trigger is Phase 19 (C-16); Phase 5 builds only the seams (core --emergency, heartbeat fields)."],
       plan=[P("protect.watch.* stays with Phase 19."), P("C-16 Supervisor crash-loop emergency sweep")])

    sc("EX-T11", title="resting_allowed=false refuses GTC/GTX entries (setting variant)", gate="OUTSIDE_P5_SET", owners=[],
       expected=[
           "STATE: if run: with exec.entry.resting_allowed=false, GTC and GTX entries are refused before any request; IOC, FOK and a reduce-only close are accepted; no coercion",
       ],
       void=[s.void("TOOL.INVALID_ARGUMENT (path time_in_force)", "the tool layer is Phase 6; in Phase 5 the refusal comes from the plan or intake code"), SHADOW_VOID],
       notes=["Not in the E19 gate set. The default is resting_allowed=true (EX-T17/EX-T18)."],
       plan=[E19SET, P("exec.entry.resting_allowed, exec.entry.gtd_s, exec.entry.remainder_policy;")])

    sc("EX-T12", title="Account breach with FLATTEN and a grace; crash while running; clearing; WIND_DOWN; database locked", gate="P5",
       owners=["E16"],
       injected={"faults": ["LIMIT_BREACHED (FLATTEN, grace)", "CRASH_AT while RUNNING", "a limit loosening attempt by the AI during the grace",
                            "LIMIT_BREACH_CLEARED before due", "WIND_DOWN", "DB_FAULT (core.db locked)"]},
       variants=["crash during the grace", "AI loosening attempt", "breach cleared before due", "WIND_DOWN", "core.db locked"],
       expected=[
           "STATE: the restart resumes the job with the same dispatch keys; one close per symbol; flat verified; CLEANUP; exit reason ACCOUNT_BREACH",
           "STATE: an AI attempt to loosen a limit is refused (limits are class H, HUMAN only) and the job's action is unchanged",
           "STATE: clearing before due cancels an ARMED job",
           "STATE: WIND_DOWN cancels entries and restricts the book to reduce-only (MODE.WIND_DOWN_REDUCE_ONLY) without a Guard close",
           "STATE: a locked database changes nothing but the sink (EmergencyJournal for the safety exits)",
           "STATE: the PAPER book behaves the same",
       ],
       void=[SHADOW_VOID],
       notes=["Phase 5 never flattens a book on its own: FLATTEN comes only from the Phase 4 kill command (DRAWDOWN with drawdown_breach_action = FLATTEN)."],
       plan=[E16T, E19SET, P("KillCommand (P4): CANCEL_ENTRIES, plus FLATTEN when DRAWDOWN with drawdown_breach_action = FLATTEN."),
             P("Guard jobs: PROTECT, BACKSTOP, BREACH_ACTION, ENTRY_GATE_CANCEL"),
             P("- limit changes, RESUME and resolve are HUMAN only;"), P("MODE.WIND_DOWN_REDUCE_ONLY", 1798)])

    sc("EX-T13", title="Stage demotion of a strategy version", gate="OUTSIDE_P5_SET", owners=[],
       expected=[],
       notes=["Not in the E19 gate set: stage demotion belongs to the strategy-lifecycle owner, not to Phase 5."],
       plan=[E19SET])

    sc("EX-T14", title="API permission reads: withdrawals enabled, drift, read errors, endpoint not callable", gate="OUTSIDE_P5_SET",
       owners=["E13"],
       expected=[
           "STATE: if run: enableWithdrawals true gives NTC.WITHDRAWAL_PERMISSION_DETECTED, HALTED and the LiveAuthorization voided; protection and reduce-only dispatch continue",
           "STATE: if run: a read error keeps the last result and warns after exec.perm.unknown_alert_s; no gate",
       ],
       wire=["WF-RD-17"],
       amend=[am("AMENDMENT 5", "**Withdrawal lock.** sbox polls each key's permissions",
                 "the lock and the UNKNOWN rule move into sbox (NTC.GUARD_BLOCKED with reason PERMISSION_UNKNOWN per venue); core's own poll maps a failure to NETWORK_DOWN or EXCHANGE_DEGRADED")],
       status=UNV, why="BX-SEC-05 / BX-PROBE-15: the field semantics and whether a futures-only key may call apiRestrictions are RV",
       depends=["WF-RD-17"],
       notes=["Not in the E19 gate set; the poll keys are E13's and the lock is the safe box's."],
       plan=[E19SET, P("recon.poll_s.api_permissions 900 (deferred)")])

    sc("EX-T15", title="Static: write method names and the single caller", gate="P5", owners=["E0", "E19"],
       injected={"faults": ["static AST scan"]},
       expected=[
           "STATIC: no adapter or port method is named place_order; the write methods are VenueWrites.submit_order, submit_algo, cancel_order, cancel_algo, amend_order, set_leverage, set_margin_type (C-19)",
           "STATIC: only trader/execution/dispatch.py calls a VenueWrites method (INV-03)",
           "STATIC: AMENDMENT 5: core's write path ends at SignedVenueClient over sbox.sock; no core module signs",
       ],
       void=[s.void("the write method is submit_venue_order", "renamed by the plan (C-19 port names: submit_order on VenueWrites)")],
       plan=[E19SET, P("Only trader/execution/dispatch.py calls a VenueWrites method."), P("C-19 Port names"),
             P("VenueWrites: submit_order, submit_algo, cancel_order, cancel_algo, amend_order, set_leverage, set_margin_type."),
             P("Core's write path ends at SignedVenueClient")])

    sc("EX-T16", title="core.db locked; STOP LIVE and a WIND_DOWN job cancel entries; AI cancel and close end NOT_SENT", gate="P5",
       owners=["E5", "E16"],
       injected={"faults": ["DB_FAULT (core.db locked)"], "actions": ["STOP LIVE", "WIND_DOWN breach job", "an AI cancel", "an AI close"]},
       expected=[
           "STATE: the entry cancels of STOP LIVE and WIND_DOWN leave through the EmergencyJournal (purpose CANCEL_ENTRY, safety_exit set by Sys or Guard)",
           "STATE: the AI-requested cancel and close end NOT_SENT: the AI path has no safety_exit flag and no fallback",
           "STATE: the protected position is untouched",
           "STATE: replay merges one row per key",
       ],
       notes=["In Phase 5 the AI requests come through IntentIntake origin AI (scripted agent, or E18 tool.sock for PAPER/SIM); the tool names cancel_order/close_position are Phase 6's."],
       plan=[C05, E16T, E19SET, SINK, NOFALL,
             P("STOP LIVE: immediate; ENTRY_GATE_CANCEL on LIVE; protection stays; works with core.db unwritable (safety exit)."),
             P("- nothing on an AI path sets safety_exit, resumes, clears an NTC or touches LIVE.")])

    sc("EX-T17", title="Resting entries allowed (default): GTC and GTX handling, sleep gap after acceptance", gate="OUTSIDE_P5_SET",
       owners=[],
       expected=[
           "STATE: if run: a USD-M GTC entry is sent as GTD with exec.entry.gtd_s (C-13)",
           "STATE: if run: a GTX entry stays GTX with a Guard TTL of exec.entry.gtx_ttl_s, cancelled by id at expiry; never sent as GTD (C-13)",
           "STATE: if run: COIN-M GTC and GTX entries are refused (C-12)",
           "STATE: if run: no armed stop is placed; the gap is recorded W5; protect-first at resume",
       ],
       keys=["exec.entry.gtx_ttl_s"], wire=["WF-TIF-01", "WF-TIF-04", "WF-TIF-03"],
       void=[s.void("GTC and GTX are accepted and sent as GTD", "C-13: timeInForce takes one value, so GTX cannot carry goodTillDate; GTX stays GTX with a Guard TTL"),
             SHADOW_VOID],
       notes=["Not in the E19 gate set; the doc row conflicts with C-13 and the conflict is resolved by C-13."],
       plan=[E19SET, P("C-13 GTX (post-only) versus GTD"), P("a GTX entry stays GTX, with a Guard TTL"), P("GTC and GTX entries on COIN-M are refused")])

    sc("EX-T18", title="A working resting entry is cancelled by id under every gate close (DA-02, BK-07)", gate="P5", owners=["E16"],
       injected={"setup": "a resting LIMIT ENTER accepted and working at the exchange",
                 "faults": ["(a) FREEZE_PROCESS and restart", "(b) AC adapter removed", "(c) daily-loss latch BLOCK_ONLY",
                            "(d) NTC.STALE_MARKET_DATA on its symbol", "(e) STOP LIVE", "(f) the cancel's outcome is unknown",
                            "(g) a partial fill between the trigger and the cancel"]},
       variants=["(a) restart", "(c) BLOCK_ONLY latch", "(d) stale market data", "(e) STOP LIVE", "(f) unknown cancel outcome", "(g) partial fill"],
       expected=[
           "LOG: (a), (c)-(e): the order is cancelled by id (purpose CANCEL_ENTRY) before any new entry can be dispatched; nothing fills afterwards",
           "STATE: the cancel is journaled as a safety exit and works with the entry gate closed",
           "ORDER: (a): the order is adopted and its earlier fills resolved first; a fill found at adoption is protected first, then the order is cancelled",
           "LOG: (f): the outcome is resolved by query; the cancel is not resent",
           "ORDER: (g): the filled part is protected first (VERIFIED within protect.verify_deadline_ms), then only the remainder is cancelled",
           "STATE: the PAPER book behaves identically (D-37)",
           "STATE: (a) under AMENDMENT 3: the lva_ survives the restart, but S8 still cancels the working LIVE entry before RUNNING (plan 7.6 S8, unamended)",
       ],
       keys=["protect.verify_deadline_ms"], wire=["WF-CXL-01", "WF-CXL-02", "WF-CXL-04", "WF-ERR-01"],
       amend=[am("AMENDMENT 3", "U12 is REPLACED: the M§77 screen and the phrase are done ONCE",
                 "(a) no longer implies live_authorized=false; the cancel comes from S8 and the closed entry gate during the start sequence")],
       void=[s.void("(b) the AC adapter is removed (NTC.POWER_ON_BATTERY)", "no battery signal on the router and no NTC.POWER_ON_BATTERY in src; VOID until a UPS signal exists"),
             SHADOW_VOID],
       open_items=["(a) relies on S8 being unconditional under a durable lva_ (see RC-FT31 open item)."],
       plan=[E16T, E19SET, P("S8: ENTRY_GATE_CANCEL of our working entries on the LIVE book"),
             P("Auto-clearing gates: NTC.RECONCILIATION_PENDING")])

    return {
        "meta": {
            "table": "EX-T expected outcomes (docs/EXECUTION.md 14; P5 PLAN C-05, C-06, E5, E16, E19)",
            "task": "P5-P2",
            "source_table": h.DOCROW(h.EXDOC, "EX-T01"),
            "gate_rule": [C05, E19SET, E16T],
            "always_assert": {"ids": ["RC-U01", "RC-U02", "RC-U03", "RC-U04", "RC-U05", "RC-U06", "RC-U07", "RC-U08"],
                              "plan": [P("- RC-U01..U08 asserted after every run.")]},
            "crash_points": {"doc": "CP-A1, CP-A2, CP-J1..CP-J4 (EXECUTION 3) extend RC's CP-1..CP-6"},
            "kinds": {"LOG": "the venue request log", "STATE": "Store/OMS/journal state", "EVENT": "outbox or NTC event",
                      "REPORT": "report line", "TIMING": "a virtual-time bound", "ORDER": "an ordering", "STATIC": "a static check"},
        },
        "rows": rows,
    }
