"""SI6 guard view and GuardFacts: own reads, cadence, flows, GV-0, the gate seam, publication.

Owner document: .cache/si-design/PLAN.md section 4.5 (GR-1 "Data", G3, GV-0, G18's GUARD lane,
the snapshot rule), section 6.A section 2 (GuardFacts), the V32 fact (Binance leverage only from
symbolConfig) and task SI6 (tests "contracts against the fakes: positions, equity, flows, a
deposit held back until classified"; Kraken G6K; mutations "a deposit counted as PnL", "stale
facts reported fresh", "the weight cap ignored", "G6K ignored; Kraken fills measured from core's
data"; "Must also: publish every GuardFacts field"; "Must NOT: read core.db or any core number").
"""

import ast
import json
from dataclasses import fields, replace
from decimal import Decimal
from pathlib import Path

import pytest

from tests.safebox import guard_support as gs
from tests.safebox.gate.fakes import cancel, limit_entry, make_gate, reduce_close
from tests.safebox.guard import support
from tests.safebox.guard.fakes import FakeVenue
from trader_safebox import wire
from trader_safebox.codes import GuardCode
from trader_safebox.gate.journal import WriteKey
from trader_safebox.guard.facts import SNAPSHOT_KEEP_NS
from trader_safebox.guard.money import Side
from trader_safebox.guard.staleness import freshness_refusal
from trader_safebox.guard.view import (
    EXPOSED_READ_NS,
    FLAT_READ_NS,
    GuardLane,
    OrderRecord,
    ReadKind,
    ReadSchedule,
    ViewError,
    parse_equity,
    parse_leverage,
    parse_positions,
    read_interval_ns,
)
from trader_safebox.venues.common import CanonicalRequest
from trader_safebox.wire import GateEffect, GateOutcomeKind, MarginMode, Venue

S = 1_000_000_000
D = Decimal
SYM = gs.SYMBOL
SRC = Path(__file__).resolve().parents[3] / "src" / "trader_safebox"


# --- parsing against the fakes ---------------------------------------------------------------


@pytest.mark.parametrize("venue", tuple(Venue))
def test_positions_and_equity_decode_on_all_four_fakes(venue: Venue) -> None:
    fake = FakeVenue(venue=venue, balance=D(250))
    fake.open(SYM, "-0.5", "100", leverage=10, liq="130")
    positions = parse_positions(venue, fake.positions_body())
    assert len(positions) == 1
    read = positions[0]
    assert (read.symbol, read.qty, read.entry) == (SYM, D("0.5"), D(100))
    assert read.side.value == "SHORT"
    equity = parse_equity(venue, fake.equity_body())
    if venue is Venue.KRAKEN:
        assert equity.flex is not None
        assert equity.flex.collateral_value == D(250)
    else:
        assert [p.wallet_usd for p in equity.pools] == [D(250)]


def test_binance_v3_position_rows_carry_no_leverage_symbolconfig_does() -> None:
    fake = FakeVenue(venue=Venue.BINANCE)
    fake.open(SYM, "1", "100", leverage=20)
    assert parse_positions(Venue.BINANCE, fake.positions_body())[0].leverage is None
    assert parse_leverage(Venue.BINANCE, fake.leverage_body()) == {SYM: (20, MarginMode.ISOLATED)}


def test_a_read_that_does_not_match_its_field_map_is_schema_drift() -> None:
    with pytest.raises(ViewError):
        parse_positions(Venue.BINANCE, '[{"symbol":"X"}]')
    with pytest.raises(ViewError):
        parse_equity(Venue.BYBIT, '{"retCode":0,"result":{}}')
    with pytest.raises(ViewError):
        parse_positions(Venue.OKX, "not json")


@pytest.mark.parametrize(
    ("venue", "field", "valid", "invalid"),
    [
        (Venue.BINANCE, "positionSide", "BOTH", "LONG"),
        (Venue.BYBIT, "positionIdx", 0, 1),
        (Venue.BYBIT, "positionIdx", 0, False),
        (Venue.OKX, "posSide", "net", "short"),
    ],
)
@pytest.mark.parametrize("missing", [False, True])
def test_position_read_refuses_hedge_or_missing_mode(
    venue: Venue, field: str, valid: object, invalid: object, missing: bool
) -> None:
    fake = FakeVenue(venue=venue, balance=D(250))
    fake.open(SYM, "0.5", "100", leverage=10, liq="90")
    body = json.loads(fake.positions_body())
    rows = (
        body
        if venue is Venue.BINANCE
        else body["result"]["list"]
        if venue is Venue.BYBIT
        else body["data"]
    )
    rows[0][field] = valid
    assert parse_positions(venue, json.dumps(body))[0].qty == D("0.5")
    if missing:
        del rows[0][field]
    else:
        rows[0][field] = invalid
    with pytest.raises(ViewError):
        parse_positions(venue, json.dumps(body))


@pytest.mark.parametrize("venue", tuple(Venue))
def test_position_read_refuses_duplicate_open_symbols(venue: Venue) -> None:
    fake = FakeVenue(venue=venue, balance=D(250))
    fake.open(SYM, "0.5", "100", leverage=10, liq="90")
    body = json.loads(fake.positions_body())
    rows = (
        body
        if venue is Venue.BINANCE
        else body["result"]["list"]
        if venue is Venue.BYBIT
        else body["data"]
        if venue is Venue.OKX
        else body["openPositions"]
    )
    if venue is Venue.BYBIT:
        rows[0]["positionIdx"] = 0
    rows.append(dict(rows[0]))
    with pytest.raises(ViewError):
        parse_positions(venue, json.dumps(body))


@pytest.mark.parametrize("cursor", ["next", None, True])
def test_bybit_positions_refuse_unfinished_page(cursor: object) -> None:
    fake = FakeVenue(venue=Venue.BYBIT, balance=D(250))
    fake.open(SYM, "0.5", "100", leverage=10, liq="90")
    body = json.loads(fake.positions_body())
    body["result"]["list"][0]["positionIdx"] = 0
    if cursor is None:
        del body["result"]["nextPageCursor"]
    else:
        body["result"]["nextPageCursor"] = cursor
    with pytest.raises(ViewError):
        parse_positions(Venue.BYBIT, json.dumps(body))


@pytest.mark.parametrize("venue", [Venue.BYBIT, Venue.KRAKEN])
def test_position_read_refuses_negative_unsigned_size(venue: Venue) -> None:
    fake = FakeVenue(venue=venue, balance=D(250))
    fake.open(SYM, "0.5", "100", leverage=10, liq="90")
    body = json.loads(fake.positions_body())
    rows = body["result"]["list"] if venue is Venue.BYBIT else body["openPositions"]
    rows[0]["size"] = "-0.5"
    with pytest.raises(ViewError):
        parse_positions(venue, json.dumps(body))


def test_non_stable_collateral_is_reported_not_added() -> None:
    body = '{"assets":[{"asset":"BNB","walletBalance":"3","marginBalance":"3"}]}'
    read = parse_equity(Venue.BINANCE, body)
    assert read.pools == ()
    assert read.other_assets == frozenset({"BNB"})


# --- cadence and the GUARD lane ----------------------------------------------------------------


def test_the_read_cadence_of_the_plan() -> None:
    assert read_interval_ns(ReadKind.EQUITY, exposed=True, stream_fresh=False) == EXPOSED_READ_NS
    assert read_interval_ns(ReadKind.POSITIONS, exposed=True, stream_fresh=True) == FLAT_READ_NS
    assert read_interval_ns(ReadKind.EQUITY, exposed=False, stream_fresh=False) == 30 * S
    assert read_interval_ns(ReadKind.PROTECT, exposed=True, stream_fresh=False) == 15 * S
    assert read_interval_ns(ReadKind.LEDGER, exposed=False, stream_fresh=False) == 300 * S
    assert read_interval_ns(ReadKind.LEVERAGE, exposed=False, stream_fresh=False) == 600 * S
    assert read_interval_ns(ReadKind.BRACKETS, exposed=False, stream_fresh=False) == 900 * S


def test_mutation_the_guard_lane_caps_binance_at_240_a_minute() -> None:
    lane = GuardLane()
    assert lane.admit(Venue.BINANCE, 200, 0)
    assert not lane.admit(Venue.BINANCE, 41, 1_000)
    assert lane.admit(Venue.BINANCE, 40, 1_000)
    assert lane.admit(Venue.BINANCE, 200, 60_000)  # the window moved on
    assert lane.admit(Venue.OKX, 10_000, 0)  # the cap is Binance's (G18)


def test_the_schedule_defers_reads_past_the_lane_and_honours_forced_reads() -> None:
    schedule = ReadSchedule(GuardLane(), dict.fromkeys(ReadKind, 40))
    first = schedule.due(Venue.BINANCE, 0, exposed=True, stream_fresh=False)
    assert len(first) == 6  # 6 x 40 = 240
    assert schedule.due(Venue.BINANCE, 5 * S, exposed=True, stream_fresh=False) == ()
    schedule.force(Venue.BINANCE, ReadKind.BRACKETS)
    later = schedule.due(Venue.BINANCE, 61 * S, exposed=True, stream_fresh=False)
    assert ReadKind.BRACKETS in later
    assert ReadKind.LEDGER not in later


# --- flows, UNRESTORED and GV-0 -----------------------------------------------------------------


def test_mutation_a_deposit_is_held_back_until_classified_and_never_counted_as_pnl() -> None:
    rig = support.rig()
    item = rig.runtime.venues[Venue.BINANCE]
    nav_before = item.nav
    assert nav_before is not None
    rig.fakes[Venue.BINANCE].balance = D(300)  # +100 lands before the ledger classifies it
    item.flows.unclassified("tx-1", D(100))
    rig.read_all()
    view = rig.runtime.view(SYM, Venue.BINANCE).venues[Venue.BINANCE]
    assert view.equity_adjustment_usd == D(-100)  # E_v stays 200
    item.flow(item.flows.classified("tx-1", D(100), was_held=True))
    view = rig.runtime.view(SYM, Venue.BINANCE).venues[Venue.BINANCE]
    assert view.equity_adjustment_usd == 0
    assert view.day_start_usd == D(300)  # E_v^day moves with the flow: no daily "gain"
    assert view.nav.hwm_nav == nav_before.hwm_nav  # NAV unchanged: units grew instead
    assert view.nav.units > nav_before.units


def test_an_unclean_start_is_unrestored_until_two_full_reads_10s_apart() -> None:
    rig = support.rig(unrestored=True)
    view = rig.runtime.view(SYM, Venue.BINANCE).venues[Venue.BINANCE]
    assert freshness_refusal(Venue.BINANCE, view.freshness) is GuardCode.UNRESTORED
    assert not view.fresh
    facts = rig.publish().facts.venues[Venue.BINANCE]
    assert facts.unrestored
    assert facts.stale
    assert facts.entry_blocked
    assert GuardCode.UNRESTORED in facts.block_reasons
    assert rig.runtime.judge(support.entry(), rig.envelope())[1] is not None  # refused
    item = rig.runtime.venues[Venue.BINANCE]

    def unrestored() -> bool:
        return item.unrestored

    rig.read_all()  # the first full round (equity and positions)
    assert unrestored()
    rig.clock.advance(9.9)
    rig.feed_marks()
    rig.read_all()  # a second round only 9.9 s later: still UNRESTORED (G3)
    assert unrestored()
    rig.clock.advance(0.1)
    rig.feed_marks()
    rig.read_all()  # a full round 10 s after the first: restored
    assert not unrestored()
    rig.publish()
    assert rig.runtime.judge(support.entry(size="0.1"), rig.envelope())[1] is None


def test_mutation_one_of_the_two_reads_never_completes_a_round() -> None:
    rig = support.rig(unrestored=True)
    item = rig.runtime.venues[Venue.BINANCE]
    fake = rig.fakes[Venue.BINANCE]
    item.equity_read(parse_equity(Venue.BINANCE, fake.equity_body()), rig.clock.now_ns)
    item.positions_read(parse_positions(Venue.BINANCE, fake.positions_body()), rig.clock.now_ns)
    for _ in range(3):  # equity reads alone, 10 s apart: never a second full round
        rig.clock.advance(10)
        item.equity_read(parse_equity(Venue.BINANCE, fake.equity_body()), rig.clock.now_ns)
    assert item.unrestored
    item.positions_read(parse_positions(Venue.BINANCE, fake.positions_body()), rig.clock.now_ns)
    assert not item.unrestored


def test_a_snapshot_is_journaled_at_a_fresh_read_and_entries_signed_since_accumulate() -> None:
    rig = support.rig()
    item = rig.runtime.venues[Venue.BINANCE]
    assert rig.runtime.reads_landed(Venue.BINANCE)
    assert item.snapshot is not None
    assert item.snapshot.equity_usd == D(200)
    assert item.snapshot.as_of_ns == rig.clock.now_ns
    from trader_safebox.guard.rules import Pending  # noqa: PLC0415

    entry = Pending(symbol=SYM, side=Side.LONG, pool_id="BINANCE.USDT", w_usd=D(1),
                    f_next_usd=D(0), notional_usd=D(50), leverage=10, arming=False,
                    declared_stop=D(99), inverse=False)  # fmt: skip
    item.entry_signed("ent-1", entry)
    assert item.since.w_usd == D(1)
    assert item.since.new_pairs == 1


# --- the gate seam (SI5's GateWrite with the real guard) ----------------------------------------


def test_through_the_gate_a_limit_entry_without_an_envelope_is_refused_before_sending(
    tmp_path: Path,
) -> None:
    rig = support.rig()
    gate = make_gate(tmp_path / "j", guard=rig.runtime, view=rig.runtime)
    outcome = gate.pipeline.handle(limit_entry(), role="core")
    assert outcome.outcome is GateOutcomeKind.REFUSED
    assert outcome.refusal is not None
    assert outcome.refusal.code is GuardCode.ENVELOPE_MISMATCH
    assert gate.dispatcher.sent == []


def test_through_the_gate_a_reduce_only_close_is_admitted_as_risk_reducing(tmp_path: Path) -> None:
    rig = support.rig()
    effect, code = rig.runtime.decide(reduce_close(), _canonical(reduce_close()))
    assert (effect, code) == (GateEffect.RISK_REDUCING, None)
    gate = make_gate(tmp_path / "j", guard=rig.runtime, view=rig.runtime)
    assert gate.pipeline.handle(reduce_close(), role="core").outcome is GateOutcomeKind.SENT


def test_through_the_gate_a_leverage_write_with_a_resting_order_is_refused_before_sending(
    tmp_path: Path,
) -> None:
    rig = support.rig()
    gate = make_gate(tmp_path / "j", guard=rig.runtime, view=rig.runtime)
    rig.runtime.venues[Venue.BINANCE].order_state(
        "entL01" + "0" * 26,
        OrderRecord(symbol=SYM, state="NEW", risk_increasing_entry=True, reduce_only=False),
    )
    from tests.safebox.gate.fakes import own_id, write_request  # noqa: PLC0415

    cid = own_id("lev")
    request = write_request(
        "BN-UM-LEVERAGE",
        {"symbol": SYM, "leverage": "20"},
        client_id=cid,
        envelope=replace(rig.envelope(), effect=GateEffect.SETTING),
    )
    effect, code = rig.runtime.decide(request, _canonical(request))
    assert effect is GateEffect.SETTING
    assert code in {GuardCode.SETTING, GuardCode.SETTING_NOT_FLAT}
    assert gate.pipeline.handle(request, role="core").outcome is GateOutcomeKind.REFUSED
    assert gate.dispatcher.sent == []  # refused before sending (QR2-03)


def test_the_order_view_answers_from_sboxs_own_records(tmp_path: Path) -> None:
    rig = support.rig()
    cid = "entL01" + "A" * 26
    rig.runtime.venues[Venue.BINANCE].order_state(
        cid, OrderRecord(symbol=SYM, state="NEW", risk_increasing_entry=True, reduce_only=False)
    )
    facts = rig.runtime.order(WriteKey("BINANCE", "USD_M", SYM, cid))
    assert facts is not None
    assert facts.state == "NEW"
    assert rig.runtime.order(WriteKey("BINANCE", "USD_M", SYM, "unknown")) is None
    gate = make_gate(tmp_path / "j", guard=rig.runtime, view=rig.runtime)
    assert gate.pipeline.handle(cancel("clsL01" + "B" * 26), role="core").outcome is (
        GateOutcomeKind.REFUSED
    )


def test_an_unmapped_write_fails_closed_as_a_race() -> None:
    rig = support.rig()
    from tests.safebox.gate.fakes import own_id, write_request  # noqa: PLC0415

    cid = own_id("ent")
    request = write_request(
        "BN-UM-ORDER-NEW",
        {"symbol": "ETHUSDT", "side": "BUY", "type": "LIMIT", "quantity": "1", "price": "1",
         "timeInForce": "GTC", "newClientOrderId": cid,
         "selfTradePreventionMode": "EXPIRE_MAKER"},
        client_id=cid,
    )  # fmt: skip
    assert rig.runtime.decide(request, _canonical(request)) == (
        GateEffect.RISK_INCREASING,
        GuardCode.VIEW_STALE,
    )


def _canonical(request: wire.WriteRequest) -> CanonicalRequest:
    from trader_safebox import venues  # noqa: PLC0415

    return venues.build(
        request.venue,
        request.segment,
        request.endpoint_id,
        request.params,
        minter=venues.Minter.CORE,
    )


# --- Kraken G6K from sbox's own fills -----------------------------------------------------------


def test_g6k_a_fee_at_0_0025_refuses_kraken_entries_and_a_drill_fill_at_0_0005_clears() -> None:
    from tests.safebox.gate.fakes import own_id  # noqa: PLC0415

    rig = support.rig(Venue.KRAKEN)
    fake = rig.fakes[Venue.KRAKEN]
    rig.runtime.leverage.write_acked(Venue.KRAKEN, SYM, 10, rig.clock.now_ns)
    now_ms = rig.clock.now_ns // 1_000_000
    fake.fill(own_id("ent", 1), "0.0025", at_ms=now_ms - 2_000)  # sbox's own fill (FakeKraken)
    rig.read_all()  # the executions read: never core's BLOCKED_FEES flag
    kraken_entry = replace(support.entry(size="0.01"), venue=Venue.KRAKEN)
    _, code = rig.runtime.judge(kraken_entry, rig.envelope())
    assert code is GuardCode.FEE_ABOVE_CEILING
    fake.fill(own_id("drl", 2), "0.0005", at_ms=now_ms - 1_000)  # a later DRILL fill
    rig.read_all()
    _, code = rig.runtime.judge(kraken_entry, rig.envelope())
    assert code is not GuardCode.FEE_ABOVE_CEILING


def test_mutation_kraken_fills_of_others_are_never_measured() -> None:
    rig = support.rig(Venue.KRAKEN)
    fake = rig.fakes[Venue.KRAKEN]
    item = rig.runtime.venues[Venue.KRAKEN]
    fake.fill("core-or-his-app-id", "0.0025", at_ms=rig.clock.now_ns // 1_000_000)
    rig.read_all()
    assert item.fee_sample is None  # only fills sbox signed are measured


# --- GuardFacts ---------------------------------------------------------------------------------


def test_facts_carry_every_field_and_number_their_publications() -> None:
    rig = support.rig()
    first = rig.publish()
    second = rig.publish()
    assert second.facts.facts_seq == first.facts.facts_seq + 1
    names = {f.name for f in fields(wire.GuardFacts)}
    assert {"gap_exposure_usd", "headroom_gap_usd", "gap_budget_on", "release_suspect"} <= names
    venue = second.facts.venues[Venue.BINANCE]
    assert venue.equity_guard_usd == D(200)
    assert venue.leverage_in_force == {SYM: 10}
    assert venue.withdrawal_permission.value == "OFF"
    assert venue.b3_steps.daily_loss == venue.steps.daily_loss
    assert second.facts.gap_budget_on
    assert wire.decode(wire.GuardFacts, second.raw) == second.facts


def test_the_snapshot_store_keeps_120s_and_the_hash_list_24h() -> None:
    rig = support.rig()
    published = rig.publish()
    lookup = rig.publisher.cited
    assert lookup(published.sha256, published.facts.facts_seq) is not None
    assert lookup(published.sha256, published.facts.facts_seq + 1) is None
    rig.clock.advance((SNAPSHOT_KEEP_NS // S) + 1)
    rig.feed_marks()
    rig.read_all()
    rig.publish()
    assert lookup(published.sha256, published.facts.facts_seq) is None
    assert rig.publisher.published_within_24h(published.sha256)


def test_an_envelope_citing_an_unpublished_snapshot_is_envelope_mismatch() -> None:
    rig = support.rig()
    env = replace(rig.envelope(), guard_facts_sha256="0" * 64)
    assert rig.runtime.judge(support.entry(), env)[1] is GuardCode.ENVELOPE_MISMATCH


def test_gv0_a_stale_venue_never_counts_with_live_terms_and_is_not_journaled() -> None:
    rig = support.rig(Venue.BINANCE, Venue.OKX)
    assert rig.runtime.reads_landed(Venue.OKX)
    rig.clock.advance(200)  # no OKX read for 200 s: past the 120 s flat limit
    rig.feed_marks()
    binance = rig.runtime.venues[Venue.BINANCE]
    fake = rig.fakes[Venue.BINANCE]
    now = rig.clock.now_ns
    binance.equity_read(parse_equity(Venue.BINANCE, fake.equity_body()), now)
    binance.positions_read(parse_positions(Venue.BINANCE, fake.positions_body()), now)
    view = rig.runtime.view(SYM, Venue.BINANCE)
    assert view.venues[Venue.BINANCE].fresh
    assert not view.venues[Venue.OKX].fresh
    assert view.venues[Venue.OKX].snapshot is not None  # its terms come from the snapshot
    assert not rig.runtime.reads_landed(Venue.OKX)  # a stale venue journals nothing


def test_mutation_stale_facts_are_never_reported_fresh() -> None:
    rig = support.rig()
    rig.clock.advance(200)  # no read for 200 s: past the 120 s flat limit
    rig.feed_marks()
    facts = rig.publish().facts.venues[Venue.BINANCE]
    assert facts.stale
    assert GuardCode.VIEW_STALE in facts.block_reasons
    assert facts.state_age_ms >= 200_000


def test_the_guard_view_never_reads_core_db_or_imports_a_core_number() -> None:
    for name in ("view", "market", "leverage", "funding", "backstops", "canary", "facts"):
        tree = ast.parse((SRC / "guard" / f"{name}.py").read_text(encoding="utf-8"))
        literals = [
            arg.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            for arg in node.args
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
        ]
        assert not any("core.db" in text for text in literals)
        imported = {
            node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
        }
        core = {
            m for m in imported if m.startswith("trader") and not m.startswith("trader_safebox")
        }
        assert core == set()


@pytest.mark.parametrize("venue", [Venue.BINANCE, Venue.KRAKEN])
def test_a_held_position_of_ours_feeds_the_facts_and_the_gap(venue: Venue) -> None:
    rig = support.rig(venue)
    rig.fakes[venue].open(SYM, "0.5", "100", leverage=10, liq="90")
    item = rig.runtime.venues[venue]
    item.filled("ent-1", SYM, grew=True, at_ns=rig.clock.now_ns - 20 * S)
    item.declared[SYM] = D(99)
    item.stops[SYM] = (gs.stop_order(trigger="99"),)
    rig.read_all()
    facts = rig.publish().facts
    fact = facts.venues[venue].positions[0]
    assert (fact.symbol, fact.s_star, fact.whole_cover) == (SYM, D(99), True)
    assert facts.open_count == 1
    if venue is Venue.BINANCE:
        # isolatedWallet 5 + entry fee 0.03 + liquidation fee 0.03 (f_v x the entry notional)
        assert facts.gap_exposure_usd == D("5.06")


def test_a_foreign_position_is_not_ours_and_never_held() -> None:
    rig = support.rig()
    rig.fakes[Venue.BINANCE].open(SYM, "0.5", "100", leverage=10)  # his own app's position
    rig.read_all()
    assert rig.publish().facts.open_count == 0


OLD_STOP = "algL01" + "C" * 26


def _held_rig() -> support.Rig:
    rig = support.rig()
    rig.fakes[Venue.BINANCE].open(SYM, "0.5", "100", leverage=10, liq="90")
    item = rig.runtime.venues[Venue.BINANCE]
    item.filled("ent-1", SYM, grew=True, at_ns=rig.clock.now_ns - 20 * S)
    item.declared[SYM] = D(99)
    item.stops[SYM] = (gs.stop_order(client_id=OLD_STOP, trigger="99"),)
    rig.read_all()
    return rig


def _new_stop(trigger: str) -> wire.WriteRequest:
    from tests.safebox.gate.fakes import own_id, write_request  # noqa: PLC0415

    cid = own_id("stp")
    params = {
        "symbol": SYM,
        "side": "SELL",
        "algoType": "CONDITIONAL",
        "type": "STOP_MARKET",
        "closePosition": "true",
        "triggerPrice": trigger,
        "workingType": "MARK_PRICE",
        "priceProtect": "FALSE",
        "clientAlgoId": cid,
        "selfTradePreventionMode": "EXPIRE_MAKER",
    }
    return write_request("BN-UM-ALGO-NEW", params, client_id=cid)


def test_the_move_guard_admits_a_tighter_valid_stop_as_risk_reducing() -> None:
    rig = _held_rig()
    assert rig.runtime.decide_move(_new_stop("99.5"), OLD_STOP) == (GateEffect.RISK_REDUCING, None)


def test_a_foreign_account_config_update_on_sboxs_stream_gives_leverage_changed() -> None:
    rig = support.rig()
    rig.runtime.leverage.write_acked(Venue.BINANCE, SYM, 10, rig.clock.now_ns - S)
    frame = '{"e":"ACCOUNT_CONFIG_UPDATE","E":1,"T":1,"ac":{"s":"%s","l":25}}' % SYM  # noqa: UP031
    event = rig.runtime.binance_event(frame, rig.clock.now_ns)
    assert event is not None
    assert event.read_positions
    _, code = rig.runtime.judge(support.entry(size="0.1"), rig.envelope(leverage=10))
    assert code is GuardCode.LEVERAGE_CHANGED  # a race, never categorical
    assert rig.runtime.canary.suspect is None


def test_order_updates_of_our_client_ids_feed_the_event_view_and_foreign_ones_do_not() -> None:
    from trader_safebox.guard.rules import Pending  # noqa: PLC0415

    rig = support.rig()
    item = rig.runtime.venues[Venue.BINANCE]
    item.entry_signed(
        "entL01" + "D" * 26,
        Pending(symbol=SYM, side=Side.LONG, pool_id="BINANCE.USDT", w_usd=D(1),
                f_next_usd=D(0), notional_usd=D(50), leverage=10, arming=False,
                declared_stop=D(99), inverse=False),
    )  # fmt: skip
    fill = (
        '{"e":"ORDER_TRADE_UPDATE","E":1,"T":1,"o":{"s":"%s","c":"%s","S":"BUY","o":"LIMIT",'
        '"X":"FILLED","x":"TRADE","R":false}}'
    )
    rig.runtime.binance_event(fill % (SYM, "entL01" + "D" * 26), rig.clock.now_ns)
    assert SYM in item.ours
    assert item.declared[SYM] == D(99)
    assert item.grew_at[SYM] == rig.clock.now_ns
    assert item.pending == {}
    rig.runtime.binance_event(fill % ("ETHUSDT", "his-own-app-order"), rig.clock.now_ns)
    assert "ETHUSDT" not in item.ours
    assert item.stream_at_ns == rig.clock.now_ns


def test_the_move_guard_judges_a_looser_stop_as_risk_increasing() -> None:
    rig = _held_rig()
    effect, code = rig.runtime.decide_move(_new_stop("98"), OLD_STOP)
    assert effect is GateEffect.RISK_INCREASING
    assert code is not None  # no envelope cites a snapshot for the loosening
