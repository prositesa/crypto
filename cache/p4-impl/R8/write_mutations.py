"""Write the R8 focused catalogue, checking every original occurs exactly once (no edits)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PATH = "src/trader_domain/risk_state.py"
CODE = (ROOT / PATH).read_text(encoding="utf-8")
STATE = "tests/unit/risk/test_state.py::"
KILL = "tests/unit/risk/test_kill_switch.py::"
ROWS = []


def row(identity, edit, old, new, test):
    assert CODE.count(old) == 1, (identity, CODE.count(old), old)
    ROWS.append({"id": identity, "edit": edit, "path": PATH, "old": old, "new": new,
                 "tests": [test]})


row("R8-M50", "UTC day releases one second early", "return now_ns // DAY_NS",
    "return (now_ns + NS_PER_S) // DAY_NS",
    STATE + "test_day_latch_releases_at_exact_corrected_midnight")
row("R8-M51", "SYSTEM allowed to resume ENGINE_FAULT with a human receipt",
    "if actor is not ResumeActor.HUMAN_SAFEBOX:", "if False:",
    KILL + "test_human_only_stops_require_the_matching_safe_box_act")
row("R8-M52", "breakeven resets consecutive loss counter", "elif outcome.r_net > 0:",
    "elif outcome.r_net >= 0:",
    STATE + "test_loss_counters_are_per_venue_idempotent_and_breakeven_keeps_the_streak")
row("R8-M53", "trip blocks a risk-reducing effect",
    "if effect is not IntentEffect.RISK_INCREASING:", "if False:",
    KILL + "test_every_trip_blocks_increases_and_never_blocks_reductions")
row("R8-M54", "core may clear a GUARD-source trip",
    "if trip.source is TripSource.GUARD:\n        raise ResumeRefusedError(\"core cannot clear a GUARD-source trip\")",
    "if False:\n        raise ResumeRefusedError(\"core cannot clear a GUARD-source trip\")",
    KILL + "test_guard_mirrors_cannot_be_resumed_through_core_and_clear_only_with_new_facts")
row("R8-M55", "race codes counted as GUARD_DISAGREE",
    "if kind_of(code) is RefusalKind.RACE or code not in _DISAGREEMENT_CODES:", "if False:",
    KILL + "test_races_and_registration_refusals_do_not_count_as_disagreement")
row("R8-M56", "human-only resume skips the safe-box receipt",
    "state = _authorize_resume(state, _human_evidence(state, trip, facts), facts)",
    "state = state",
    KILL + "test_human_only_stops_require_the_matching_safe_box_act")
row("R8-M57", "a VENUE stop resets every venue",
    "scope = scope or (RiskScope.aggregate() if kind in _HUMAN_ONLY else state.scope)",
    "scope = RiskScope.aggregate()",
    STATE + "test_no_aggregate_market_loss_trip_and_no_other_venue_reset")
row("R8-M57b", "reset daily/drawdown to start regardless of current loss",
    "return min(old, eligible[0] if eligible else steps[-1])", "return steps[0]",
    KILL + "test_reset_floor_keeps_headroom_instead_of_resetting_to_start")
row("R8-M58", "restore skips saved-state integrity verification",
    "    record.verify()\n    try:", "    # mutation: skipped verification\n    try:",
    STATE + "test_tampering_and_foreign_scope_cannot_restore")
row("R8-M59", "replayed guard facts can clear newer guard latches",
    "if state.last_guard_seq is not None:", "if False:",
    KILL + "test_guard_mirrors_cannot_be_resumed_through_core_and_clear_only_with_new_facts")
row("R8-M60", "estimated mark establishes a new HWM",
    "ledger = ledger.mark(obs.equity, closed_equity=obs.closed_equity, estimated=obs.estimated)",
    "ledger = ledger.mark(obs.equity, closed_equity=obs.closed_equity, estimated=False)",
    KILL + "test_stale_mark_cannot_reset_floor_or_establish_a_flattening_hwm")
row("R8-M61", "future winning outcome accepted before it closes",
    "if outcome.closed_utc_ns > state.last_observed_ns:", "if False:",
    STATE + "test_future_outcomes_and_state_snapshots_are_refused")
row("R8-M62", "UNRESTORED placeholder is promoted merely by checksum round trip",
    "status = state.status if state.status is StateStatus.UNRESTORED else StateStatus.RESTORED",
    "status = StateStatus.RESTORED",
    STATE + "test_durable_books_fail_closed_until_a_verified_restore")
row("R8-M63", "resume receipt accepts the wrong date",
    "if not trip.started_ns <= record.at_ns <= facts.now_ns:", "if False:",
    KILL + "test_safe_box_act_wrong_kind_scope_date_or_replay_never_releases")
row("R8-M64", "automatic drawdown rebase resets reference capital",
    "return self.model_copy(update={\"hwm_nav\": self.nav})",
    "return self.model_copy(update={\"hwm_nav\": self.nav, \"reference_capital\": self.equity})",
    STATE + "test_rebase_never_changes_total_loss_reference_or_units")
row("R8-M65", "outage episode count ignored while current feed is clean",
    "return duration or episodes >= policy.data_outage_trip_episodes", "return duration",
    KILL + "test_six_outage_episodes_trip_even_when_current_feed_has_recovered")
row("R8-M66", "automatic resume computes a floor from estimated recovery equity",
    "    ledger = state.ledger.rebase() if trip.kind is TripKind.DRAWDOWN else state.ledger\n    if state.equity_estimated:\n",
    "    ledger = state.ledger.rebase() if trip.kind is TripKind.DRAWDOWN else state.ledger\n    if False:\n",
    KILL + "test_automatic_resume_with_estimated_equity_defers_the_reset_floor_until_fresh")

destination = Path(__file__).with_name("mutations.json")
destination.write_text(json.dumps(ROWS, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
print(f"{len(ROWS)} R8 mutations; every source edit matches exactly once")
