"""SI6 L_g and the canary book.

Owner document: .cache/si-design/PLAN.md section 4.5 ("L_g", QR-09, G15 and QR2-03), section 4.13
("Canary") and task SI6 (tests "leverage", mutations "G7 reads the envelope's target_leverage; a
leverage write admitted with a position or resting order on the symbol; a leverage decrease
classified RISK_REDUCING; a foreign leverage change treated as categorical"; "a categorical
refusal marks the release SUSPECT").
"""

from dataclasses import replace
from decimal import Decimal

from tests.safebox import guard_support as gs
from tests.safebox.guard import support
from trader_safebox.codes import GuardCode, RefusalKind, kind_of
from trader_safebox.guard.backstops import Attribution
from trader_safebox.guard.canary import CanaryBook, ChangeKind, Verdict
from trader_safebox.guard.leverage import LeverageBook
from trader_safebox.guard.rules import Action, GuardRequest, LeverageSource
from trader_safebox.guard.view import OrderRecord
from trader_safebox.wire import GateEffect, ReleaseSuspect, Venue

S = 1_000_000_000
T0 = gs.NOW_NS
SYM = gs.SYMBOL
D = Decimal


# --- the book --------------------------------------------------------------------------------


def test_cold_start_is_unknown_until_sboxs_own_read_lands() -> None:
    book = LeverageBook()
    assert book.in_force(Venue.BINANCE, SYM).value is None
    assert book.read_due(Venue.BINANCE, SYM, T0)
    assert book.read(Venue.BINANCE, SYM, 10, T0) is None
    held = book.in_force(Venue.BINANCE, SYM)
    assert (held.value, held.source) == (10, LeverageSource.SBOX_READ)
    assert not book.read_due(Venue.BINANCE, SYM, T0 + 599 * S)
    assert book.read_due(Venue.BINANCE, SYM, T0 + 600 * S)


def test_a_foreign_account_config_update_gives_leverage_changed_and_a_position_read() -> None:
    book = LeverageBook()
    book.write_acked(Venue.BINANCE, SYM, 10, T0)
    event = book.push(Venue.BINANCE, SYM, 25, T0 + S)
    assert event is not None
    assert event.code is GuardCode.LEVERAGE_CHANGED
    assert event.read_positions
    assert book.in_force(Venue.BINANCE, SYM).source is LeverageSource.FOREIGN
    assert kind_of(GuardCode.LEVERAGE_CHANGED) is RefusalKind.RACE  # never categorical
    assert book.push(Venue.BINANCE, SYM, 25, T0 + 2 * S) is None  # the same change once
    book.write_acked(Venue.BINANCE, SYM, 25, T0 + 3 * S)
    assert book.in_force(Venue.BINANCE, SYM).source is LeverageSource.SBOX_WRITE


def test_the_newest_observation_wins_and_no_change_counts_only_with_a_read() -> None:
    book = LeverageBook()
    book.write_acked(Venue.BYBIT, SYM, 10, T0 + 5 * S)
    assert book.read(Venue.BYBIT, SYM, 30, T0 + S) is None  # older than the write
    assert book.in_force(Venue.BYBIT, SYM).value == 10
    book.write_acked(Venue.BYBIT, SYM, 12, T0 + 6 * S, no_change=True)
    assert book.in_force(Venue.BYBIT, SYM).value == 10  # held until a read confirms
    book.read(Venue.BYBIT, SYM, 12, T0 + 7 * S)
    held = book.in_force(Venue.BYBIT, SYM)
    assert (held.value, held.source) == (12, LeverageSource.SBOX_WRITE)


# --- through the guard (rules.check on the view this runtime builds) -------------------------


def test_leverage_50_set_while_flat_then_entries_cite_11_or_50() -> None:
    rig = support.rig(leverage=50)
    rig.runtime.leverage.write_acked(Venue.BINANCE, SYM, 50, rig.clock.now_ns)
    small = support.entry(size="0.1")
    env11 = rig.envelope(stop="98", leverage=11)  # d = 2%
    assert rig.runtime.judge(small, env11)[1] is GuardCode.ENVELOPE_MISMATCH
    env50 = rig.envelope(stop="98", leverage=50)
    # G7 refuses it: L 50 is within the hard cap, so the kernel names the buffer line it fails.
    assert rig.runtime.judge(small, env50)[1] is GuardCode.LIQUIDATION_BUFFER


def test_mutation_g7_never_reads_the_envelopes_target_leverage() -> None:
    rig = support.rig(leverage=10)
    rig.runtime.leverage.write_acked(Venue.BINANCE, SYM, 10, rig.clock.now_ns)
    assert rig.runtime.judge(support.entry(), rig.envelope(leverage=10))[1] is None
    assert rig.runtime.judge(support.entry(), rig.envelope(leverage=9))[1] is not None


def setting(value: int) -> GuardRequest:
    return replace(support.entry(), action=Action.LEVERAGE, leverage=value, price=None,
                   size=None, order_type=None, side=None)  # fmt: skip


def test_a_leverage_write_with_a_resting_entry_is_refused_setting_not_flat() -> None:
    rig = support.rig(leverage=11)
    publication = rig.publish()  # core saw the symbol flat
    rig.runtime.venues[Venue.BINANCE].order_state(
        "ent-1", OrderRecord(symbol=SYM, state="NEW", risk_increasing_entry=True, reduce_only=False)
    )
    env = replace(rig.envelope(), effect=GateEffect.SETTING,
                  guard_facts_sha256=publication.sha256,
                  facts_seq=publication.facts.facts_seq)  # fmt: skip
    effect, code = rig.runtime.judge(setting(50), env)
    assert effect is GateEffect.SETTING  # never RISK_REDUCING, whatever the direction
    assert code is GuardCode.SETTING_NOT_FLAT


def test_a_leverage_write_with_an_open_position_is_refused_on_bybit_and_okx() -> None:
    for venue in (Venue.BYBIT, Venue.OKX):
        rig = support.rig(venue, leverage=50)
        rig.fakes[venue].open(SYM, "0.5", "100", leverage=50)
        item = rig.runtime.venues[venue]
        item.filled("ent-1", SYM, grew=True, at_ns=rig.clock.now_ns)
        item.declared[SYM] = D(99)
        rig.read_all()
        for value in (17, 50):
            env = replace(rig.envelope(), effect=GateEffect.SETTING)
            effect, code = rig.runtime.judge(
                replace(setting(value), venue=venue),
                env,
            )
            assert effect is GateEffect.SETTING
            assert code is GuardCode.SETTING  # core's own snapshot showed the position too
        env = replace(rig.envelope(), effect=GateEffect.SETTING)
        _, code = rig.runtime.judge(replace(setting(75), venue=venue), env)
        assert code is GuardCode.LEVERAGE  # above min(50, his ceiling) before the flat rule


def test_flat_with_no_order_a_leverage_write_is_admitted() -> None:
    rig = support.rig(leverage=10)
    env = replace(rig.envelope(), effect=GateEffect.SETTING)
    assert rig.runtime.judge(setting(20), env) == (GateEffect.SETTING, None)


# --- the canary book -------------------------------------------------------------------------


def suspect_of(canary: CanaryBook) -> ReleaseSuspect | None:
    return canary.suspect


def test_a_categorical_refusal_marks_the_release_suspect_and_a_race_one_does_not() -> None:
    canary = CanaryBook()
    canary.activate("rel-7")
    canary.refusal(GuardCode.VIEW_STALE, T0)
    assert suspect_of(canary) is None
    canary.refusal(GuardCode.RISK_PER_TRADE, T0 + S)
    suspect = suspect_of(canary)
    assert suspect is not None
    assert suspect.release_id == "rel-7"
    assert suspect.trigger.endswith("GUARD.RISK_PER_TRADE")


def test_runtime_categorical_refusal_reaches_release_suspect() -> None:
    rig = support.rig()
    rig.runtime.canary.activate("rel-9")
    env = rig.envelope(stop="101")  # a long's stop above the price: STOP_SIDE, categorical
    _, code = rig.runtime.judge(support.entry(), env)
    assert code is GuardCode.STOP_SIDE
    assert rig.runtime.canary.suspect is not None
    assert rig.publish().facts.release_suspect == rig.runtime.canary.suspect


def test_market_backstops_are_never_suspect_and_s1_is() -> None:
    canary = CanaryBook()
    canary.activate("rel-1")
    canary.backstop(Attribution.MARKET_BACKSTOP, T0)
    canary.backstop(Attribution.GUARD_MODEL_DRIFT, T0)
    assert suspect_of(canary) is None
    canary.backstop(Attribution.S1, T0)
    assert suspect_of(canary) is not None


def test_the_drill_slot_the_pass_rules_and_void_market() -> None:
    canary = CanaryBook()
    canary.start("rel-2", ChangeKind.RISK_LOGIC, Venue.BINANCE, T0)
    state = canary.state()
    assert state.active
    assert state.drill_slot_reserved
    canary.opened_position(Venue.BINANCE, drill=True, manual=False)
    assert not canary.drill_slot_reserved
    canary.opened_position(Venue.OKX, drill=False, manual=True)
    assert canary.state().opened == {Venue.BINANCE: 1}
    for _ in range(3):
        canary.lifecycle(fills=1, placements=1, stop_verified=True)
    for _ in range(50):
        canary.decision()
    assert canary.judge(T0 + 3_599 * S) is Verdict.RUNNING
    assert canary.judge(T0 + 3_600 * S) is Verdict.PASS
    assert not canary.active  # G16 lifted with no restart
    void = CanaryBook()
    void.start("rel-3", ChangeKind.RECON, Venue.OKX, T0)
    void.human_trip(market_backstop_liquidation=True, at_ns=T0)
    assert void.verdict is Verdict.VOID_MARKET
    assert void.suspect is None


def test_a_categorical_refusal_fails_the_canary() -> None:
    canary = CanaryBook()
    canary.start("rel-4", ChangeKind.OTHER, Venue.BINANCE, T0)
    canary.refusal(GuardCode.FORM, T0)
    assert canary.judge(T0 + 7_200 * S) is Verdict.FAILED
