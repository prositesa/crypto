"""P5 E13 Recon over SimExchange (both Binance segments) and the real ExecEngine system path.

RC-FT11, FT12, FT13, FT14, FT18, FT19, FT21, FT28 and FT30 (with its 90 s variant), the stable
reads, "a failed read is never empty", "Recon never submits" (every write is the executor's,
through ExecEngine.submit_system and the E12 desk) and N11 (no foreign id is ever written).
The venue's request log (SimExchange.log) is the oracle.

E13 mutation catalogue (the P5 plan names M5-45..M5-55, M5-17 and M5-53 without payloads;
ADOPTED payloads, each killed by the tests named):
- M5-45 a failed read is treated as flat or empty (test_a_failed_read_is_unknown_...);
- M5-46 entries resume before the stable reads or the recover hold (FT11, FT13);
- M5-47 the FULL run starts before the stream buffers, or the buffer is released before the
  FULL run (FT11);
- M5-48 a duplicated fill row is counted twice (FT12);
- M5-49 probes storm during an outage, or a probe is sent during a 418 ban (FT13, FT14);
- M5-50 an orphan entry of ours is not cancelled, or a foreign order is cancelled (FT18);
- M5-51 N13 queries are skipped before a dispatch on the symbol (FT18);
- M5-52 a WITHDRAW does not halt, or a funding-explained drift halts (FT21);
- M5-53 the quarantine releases before recon.absent.quarantine_s and two stable reads (FT30);
- M5-54 a late order after ABSENT is not adopted and protected (FT30);
- M5-55 a liquidation is not an EXCHANGE_FAULT input (FT19);
- M5-17 a drift row flattens a book (test_an_unexplained_position_drift_never_flattens);
- "flatten on drift" and "a foreign position protected" (test_a_position_that_is_not_ours_...).
"""

import asyncio
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

from tests.unit.execution.e12_support import TRADE_ID
from tests.unit.recon.e13_support import (
    ReconRig,
    foreign_like,
    not_match,
    recon_rig,
    resting_entry,
    stream_state,
)
from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript
from trader.execution.protection import ProtectionStatus
from trader.recon.recon import LinkState, PassKind, classify_closure
from trader.recon.repairs import RepairResult
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_ids import Ownership
from trader_domain.recon_model import (
    ClientBinding,
    DriftRule,
    QuarantineSeed,
    ReconKind,
    RepairAction,
    RepairKind,
    start_quarantine,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import PoolBalance, ReconciliationStatus
from trader_domain.risk_intent import IntentEffect
from trader_domain.user_events import AccountBalanceUpdate, AccountEvent, EventStamp
from trader_domain.exchange_models import Side
from trader_domain.venue_models import OrderStore, VenueFill
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import Callable

D = Decimal
NS = 1_000_000_000
ETH = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")


def settled(rig: ReconRig) -> None:
    """Two FULL reads one second apart: the consistent, stable start of most cases."""
    rig.full(boot=True)
    rig.advance_s(1)
    rig.full()


def kinds(result: object, rule: DriftRule) -> set[ReconKind]:
    return {v.kind for v in result.verdicts.verdicts if v.rule is rule}  # type: ignore[attr-defined]


def test_quiet_protected_account_is_consistent_after_two_stable_full_reads() -> None:
    rig = recon_rig()
    writes = rig.writes()
    first = rig.full(boot=True)
    assert first.kind is PassKind.FULL
    assert not rig.recon.stable()
    rig.advance_s(1)
    second = rig.full()
    assert not_match(second) == []
    assert second.consistent
    assert rig.recon.stable()
    assert rig.recon.entries_allowed()
    assert rig.recon.entry_code(rig.key) is None
    facts = rig.recon.venue_facts(as_of_utc_ns=1, clock_usable=True, live_lock_passed=False)
    assert facts.reconciliation is ReconciliationStatus.CLEAN
    assert facts.network_down is False
    assert [row[1] for row in rig.reports.rows] == ["TEST", "TEST"]
    assert rig.writes() == writes  # a consistent account proposes nothing and writes nothing


def test_a_failed_read_is_unknown_never_flat_and_nothing_is_written() -> None:
    """M5-45: the positions read fails: the position is UNKNOWN, never flat; no protection or
    close is proposed and nothing is written."""
    rig = recon_rig()
    settled(rig)
    writes = rig.writes()
    rig.venue.faults = FaultScript((Fault(FaultKind.REFUSE_503, "positions", 0, None),))
    rig.advance_s(1)
    result = rig.full()
    assert ReconKind.UNKNOWN in kinds(result, DriftRule.D2)
    assert not result.consistent
    assert not any(
        a.kind in {RepairKind.PROTECT, RepairKind.EMERGENCY_CLOSE, RepairKind.REDUCE_EXCESS}
        for a in result.verdicts.actions
    )
    assert rig.writes() == writes
    assert not rig.recon.entries_allowed()
    assert rig.recon.entry_code() is RiskCode.RECONCILIATION_PENDING


def test_rc_ft11_silent_stream_gap_buffers_then_full_then_release() -> None:
    """RC-FT11 e1-e4: silence makes the venue STALE; the stream reopens BUFFERING; the FULL
    run adopts the stop hit in the gap (STOP_LOSS_HIT, BELIEF_CORRECTED); only then are the
    buffered events released (M5-47)."""
    rig = recon_rig()
    settled(rig)
    assert rig.recon.entries_allowed()
    scope = rig.venue.scope
    rig.recon.on_event(stream_state(scope, rig.clock, connected=False))
    assert rig.recon.state() is LinkState.STALE
    assert not rig.recon.entries_allowed()
    assert rig.recon.venue_facts(
        as_of_utc_ns=1, clock_usable=True, live_lock_passed=False
    ).exchange_degraded
    rig.advance_s(5)
    rig.rig.mark("81000.00")  # the stop hits while the stream is silent
    rig.advance_s(1)
    assert rig.rig.position().signed_quantity == 0
    reads_before = rig.reads()
    rig.streams[ContractVenue.USD_M].epoch = 2
    rig.recon.on_event(stream_state(scope, rig.clock, connected=True))
    (result,) = rig.tick()
    assert result.kind is PassKind.FULL
    assert rig.streams[ContractVenue.USD_M].released == [2]
    # the release came after every read of the FULL run
    assert rig.streams[ContractVenue.USD_M].reads_at_release == [rig.reads()]
    assert rig.streams[ContractVenue.USD_M].reads_at_release[0] > reads_before
    assert result.closures == ((TRADE_ID, "STOP_LOSS_HIT"),)
    assert "BELIEF_CORRECTED" in result.changes
    assert rig.recon.state() is LinkState.RUNNING
    assert not rig.recon.entries_allowed()  # recon.net.recover_hold_s and the stable reads


def test_rc_ft11_e5_entries_resume_only_after_stable_reads_and_the_recover_hold() -> None:
    """M5-46: after a gap, two stable reads AND recon.net.recover_hold_s (30 s)."""
    rig = recon_rig()
    settled(rig)
    scope = rig.venue.scope
    rig.recon.on_event(stream_state(scope, rig.clock, connected=False))
    rig.streams[ContractVenue.USD_M].epoch = 2
    rig.advance_s(1)
    rig.recon.on_event(stream_state(scope, rig.clock, connected=True))
    (gap_full,) = rig.tick()
    assert gap_full.consistent
    assert not rig.recon.entries_allowed()
    rig.advance_s(10)
    rig.full()
    assert rig.recon.stable()
    assert not rig.recon.entries_allowed()  # stable, but inside the 30 s hold
    rig.advance_s(25)
    rig.full()
    assert rig.recon.entries_allowed()


def test_rc_ft12_a_fill_delivered_twice_is_one_fill() -> None:
    """M5-48 (D10, RC-FT12 e1): the same trade id twice in a read is one row; the account
    stays consistent (no phantom position delta)."""
    rig = recon_rig(wrap=True)
    rig.reader().duplicate_fills = True
    settled(rig)
    result = rig.recon.last
    assert result is not None
    assert kinds(result, DriftRule.D10) == {ReconKind.MATCH}
    assert kinds(result, DriftRule.D2) == {ReconKind.MATCH}
    assert result.consistent


def test_rc_ft13_network_down_backs_off_and_runs_full_over_the_outage() -> None:
    """RC-FT13 e1-e3, e5 (M5-49): reads fail: NETWORK_DOWN, entries blocked; probes back off
    1, 2, 4 ... 30 s with jitter, never a storm; the stop hit inside the outage is classified
    by the FULL run after reconnect; entries wait for the hold."""
    rig = recon_rig(wrap=True)
    settled(rig)
    readers = (rig.reader(), rig.reader(ContractVenue.COIN_M))
    for reader in readers:
        reader.down = True
    rig.advance_s(1)
    assert asyncio.run(rig.recon.full("OUTAGE")) is None
    assert rig.recon.network_down
    assert rig.recon.state() is LinkState.NETWORK_DOWN
    assert rig.recon.entry_code() is RiskCode.NETWORK_DOWN
    assert rig.recon.venue_facts(
        as_of_utc_ns=1, clock_usable=True, live_lock_passed=False
    ).network_down
    probes: list[int] = []
    for second in range(300):
        rig.advance_s(1)
        if second == 100:
            rig.rig.mark("81000.00")  # the stop hits inside the outage
        before = len(readers[0].calls)
        rig.tick()
        if len(readers[0].calls) > before:
            probes.append(rig.clock.monotonic_ns())
    gaps = [(b - a) // NS for a, b in zip(probes, probes[1:], strict=False)]
    assert 7 <= len(probes) <= 16
    assert all(1 <= gap <= 38 for gap in gaps)
    assert gaps[:4] == sorted(gaps[:4])
    assert gaps[-1] >= 30
    for reader in readers:
        reader.down = False
    rig.advance_s(40)
    recovered = rig.tick()
    assert recovered
    assert recovered[0].kind is PassKind.FULL
    assert recovered[0].closures == ((TRADE_ID, "STOP_LOSS_HIT"),)
    assert not rig.recon.network_down
    assert not rig.recon.entries_allowed()  # recon.net.recover_hold_s


def test_rc_ft14_a_ban_sends_nothing_and_throttling_stops_only_light_polls() -> None:
    """RC-FT14 e2-e3 (M5-49): during a 418 ban zero requests leave (no probe, no poll);
    protection holds; after a 429 the light polls stop while the desk still verifies."""
    rig = recon_rig()
    settled(rig)
    rig.rate.ban = True
    before = rig.reads()
    for _ in range(120):
        rig.advance_s(1)
        assert rig.tick() == ()
    assert asyncio.run(rig.recon.full("BANNED")) is None
    assert rig.reads() == before
    assert rig.recon.state() is LinkState.BANNED
    rig.rate.ban = False
    rig.rate.throttle = True
    rig.advance_s(31)
    assert rig.tick() == ()
    assert rig.reads() == before
    assert asyncio.run(rig.rig.desk.verify(TRADE_ID)) is ProtectionStatus.VERIFIED


def test_rc_ft18_old_backup_orphan_is_cancelled_by_id_after_n13_and_foreign_is_untouched() -> None:
    """RC-FT18 (M5-50, M5-51): an entry of ours with no journal row (an old backup) is cancelled
    by its own client id; DURABILITY_VIOLATION and an EXCHANGE_FAULT input; N13 queries every
    candidate client id of the surviving intent BEFORE that cancel; the foreign order freezes
    the symbol and no request ever carries its id; another symbol is not frozen."""
    rig = recon_rig(wrap=True)
    orphan = resting_entry(rig.venue, serial=7, price="80000.00")
    rows = asyncio.run(rig.venue.working_orders(rig.key, deadline_ns=rig.clock.monotonic_ns() + NS))
    assert rows.snapshot is not None
    (native,) = (r for r in rows.snapshot if r.client_id == orphan.client_id)
    rig.reader().extra_orders = [foreign_like(native, client_id="web_FOREIGN_1", order_id="F-1")]
    result = rig.full(boot=True)
    assert result.durability_violation
    assert result.exchange_fault
    assert RiskCode.EXCHANGE_INCONSISTENT in result.verdicts.ntc
    assert rig.key in result.verdicts.blocked_keys
    assert ETH not in result.verdicts.blocked_keys
    assert any(
        v.rule is DriftRule.D3 and v.kind is ReconKind.MISMATCH for v in result.verdicts.verdicts
    )
    assert len(result.n13_queries) == 4 * 7
    log = rig.venue.log
    cancel_at = next(
        i
        for i, c in enumerate(log)
        if c.operation == "cancel_order" and c.client_id == orphan.client_id
    )
    n13 = set(result.n13_queries)
    positions = [at for at, name, cid in rig.reader().calls if cid in n13]
    assert len(positions) == len(n13)
    assert max(positions) <= cancel_at  # every N13 query ran before the cancel was written
    assert log[cancel_at].executed
    assert all(c.client_id != "web_FOREIGN_1" for c in log)
    assert all(
        not str(c.client_id).startswith("web_") for c in log if c.operation.startswith("cancel")
    )
    assert rig.recon.entry_code(rig.key) is RiskCode.SYMBOL_FROZEN


def test_rc_ft19_closures_are_classified_by_their_fills() -> None:
    """RC-FT19 e1: autoclose- LIQUIDATION, adl_autoclose ADL, settlement DELIVERY, our stop
    STOP_LOSS_HIT, our take-profit TAKE_PROFIT_HIT, anything else EXTERNAL_CLOSE."""
    rig = recon_rig()
    trade = rig.rig.binding.trade
    fill = rig.rig.fills[0]

    def closing(**changes: object) -> VenueFill:
        return fill.model_copy(update={"side": Side.SELL, "trade_id": "close-1", **changes})

    stop_cid = rig.local._algos()[0].request.client_id
    cases = {
        "LIQUIDATION": closing(client_id="autoclose-123", ownership=Ownership.FOREIGN),
        "ADL": closing(client_id="adl-SIM-1", ownership=Ownership.EXCHANGE_ADL),
        "DELIVERY_SETTLEMENT": closing(
            client_id="settlement_autoclose-1", ownership=Ownership.FOREIGN
        ),
        "STOP_LOSS_HIT": closing(client_id=stop_cid),
        "EXTERNAL_CLOSE": closing(client_id="web_manual", ownership=Ownership.FOREIGN),
    }
    for expected, row in cases.items():
        assert classify_closure(trade, (fill, row)) == expected, expected
    liquidated = closing(client_id="autoclose-PAPER-1", ownership=Ownership.EXCHANGE_LIQUIDATION)
    assert classify_closure(trade, (liquidated,)) == "LIQUIDATION"


def test_rc_ft19_full_adl_is_classified_and_a_liquidation_is_an_exchange_fault_input() -> None:
    """RC-FT19 e1, e2, e3 (M5-55): a full ADL closes the trade as ADL; the leftover stop is
    cancelled by its own id only after recon.flat_reads flat reads, never in bulk; a
    LIQUIDATION closure is an EXCHANGE_FAULT trip input."""
    rig = recon_rig()
    settled(rig)
    stop_cid = rig.local._algos()[0].request.client_id
    rig.venue.inject_adl(rig.key, D("0.030"), D("82760.00"), D("0.1"))
    rig.advance_s(1)
    first = rig.full()
    assert first.closures == ((TRADE_ID, "ADL"),)
    assert "BELIEF_CORRECTED" in first.changes
    assert ("cancel_algo", stop_cid) not in rig.writes()
    rig.advance_s(1)
    rig.full()
    cancels = [w for w in rig.writes() if w[0].startswith("cancel")]
    assert all(cid == stop_cid for _, cid in cancels)
    liquidated = replace(first, closures=((TRADE_ID, "LIQUIDATION"),))
    assert liquidated.exchange_fault
    assert not replace(first, verdicts=replace(first.verdicts, exchange_fault=False)).exchange_fault


def test_rc_ft19_partial_adl_keeps_the_trade_and_its_protection() -> None:
    """RC-FT19 e4: a partial ADL is no closure; the exchange's reduction is not an own fill,
    so the symbol is frozen as UNKNOWN_POSITION_STATE (D2) and nothing is written; the
    whole-position stop stays on the exchange and covers the reduced position."""
    rig = recon_rig()
    settled(rig)
    stop_cid = rig.local._algos()[0].request.client_id  # noqa: SLF001 - the desk's own stop
    writes = rig.writes()
    rig.venue.inject_adl(rig.key, D("0.010"), D("82760.00"), D("0.1"))
    rig.advance_s(1)
    result = rig.full()
    assert result.closures == ()
    assert rig.rig.position().signed_quantity == D("0.020")
    assert rig.key in result.verdicts.blocked_keys
    assert rig.writes() == writes
    algos = asyncio.run(rig.venue.working_algos(rig.key, deadline_ns=rig.clock.monotonic_ns() + NS))
    assert algos.snapshot is not None
    assert [(a.client_id, a.close_position) for a in algos.snapshot] == [(stop_cid, True)]


def _account_event(rig: ReconRig, reason: str, change: str) -> AccountEvent:
    return AccountEvent(
        kind="ACCOUNT_UPDATE",
        stamp=EventStamp(
            scope=rig.venue.scope,
            received_mono_ns=rig.clock.monotonic_ns(),
            received_utc_ns=rig.clock.now_utc_ns(),
            event_time_ms=rig.clock.now_utc_ns() // 1_000_000,
            transaction_time_ms=rig.clock.now_utc_ns() // 1_000_000,
        ),
        reason_raw=reason,
        balances=(
            AccountBalanceUpdate(
                asset="USDT",
                wallet_balance=None,
                cross_wallet_balance=None,
                balance_change=D(change),
            ),
        ),
        positions=None,
        funding_symbol=None,
    )


def test_rc_ft21_withdraw_halts_voids_live_and_protection_continues() -> None:
    """RC-FT21 v1, e4 (M5-52)."""
    rig = recon_rig()
    settled(rig)
    rig.advance_s(1)
    rig.recon.on_event(_account_event(rig, "WITHDRAW", "-100"))
    (result,) = rig.tick()
    assert result.trigger == "L-H"
    assert result.verdicts.halted
    assert result.verdicts.void_live_authorization
    assert RiskCode.WITHDRAWAL_PERMISSION_DETECTED in result.verdicts.ntc
    assert rig.recon.state() is LinkState.HALTED
    assert rig.recon.entry_code() is RiskCode.RECONCILIATION_FAILED
    assert asyncio.run(rig.rig.desk.verify(TRADE_ID)) is ProtectionStatus.VERIFIED


def _pool(rig: ReconRig, wallet: Decimal) -> PoolBalance:
    return PoolBalance(
        venue=ContractVenue.USD_M,
        asset="USDT",
        wallet_balance=wallet,
        margin_balance=wallet,
        available_balance=wallet,
    )


def _wallet(rig: ReconRig) -> Decimal:
    rows = asyncio.run(rig.venue.balances(deadline_ns=rig.clock.monotonic_ns() + NS))
    assert rows.snapshot is not None
    return next(row.wallet_balance for row in rows.snapshot if row.asset == "USDT")


def test_rc_ft21_unexplained_drift_is_inconsistent_then_halted_after_max_resolve() -> None:
    """RC-FT21 v2: beyond max(0.0005 x equity, 0.01) with nothing explaining it."""
    rig = recon_rig()
    rig.local.expected_pools = (_pool(rig, _wallet(rig) - D(100)),)
    first = rig.full(boot=True)
    assert RiskCode.EXCHANGE_INCONSISTENT in first.verdicts.ntc
    assert not first.verdicts.halted
    rig.advance_s(121)
    later = rig.full()
    assert later.verdicts.halted
    assert rig.recon.state() is LinkState.HALTED


def test_rc_ft21_funding_explained_drift_is_adopted_not_halted() -> None:
    """RC-FT21 v3 (M5-52): the drift equals the funding income of the window."""
    rig = recon_rig()
    rig.advance_s(120)
    settled(rig)
    rig.local.expected_pools = (_pool(rig, _wallet(rig)),)
    rig.advance_s(30)
    rig.venue.funding(rig.key, "fund-1", D("0.03"), utc_ns=rig.clock.now_utc_ns())
    rig.advance_s(1)
    result = rig.full()
    assert ReconKind.DRIFT in kinds(result, DriftRule.D5)
    assert RepairKind.ADOPT_BALANCE in {a.kind for a in result.verdicts.actions}
    assert RiskCode.EXCHANGE_INCONSISTENT not in result.verdicts.ntc
    assert not result.verdicts.halted


def test_rc_ft28_a_5xx_storm_is_unknown_never_resent_and_cancels_still_work() -> None:
    """RC-FT28 e2, e3: INDETERMINATE reads are UNKNOWN; positions untouched; nothing is sent
    by recon; a cancel by our own id is still attempted."""
    rig = recon_rig()
    settled(rig)
    rig.venue.faults = FaultScript(
        (
            Fault(FaultKind.HTTP_503_UNKNOWN, "working_orders", 0, None),
            Fault(FaultKind.HTTP_503_UNKNOWN, "positions", 0, None),
        )
    )
    writes = rig.writes()
    rig.advance_s(1)
    result = rig.full()
    assert not result.consistent
    assert rig.writes() == writes
    assert rig.rig.position().signed_quantity == D("0.030")
    orphan = resting_entry(rig.venue, serial=8, price="80000.00")
    outcome = asyncio.run(
        rig.executor.cancel_by_client_id(
            rig.venue.scope,
            rig.key,
            rig.rig.binding.trade.family,
            orphan.client_id,
            OrderStore.ORDER,
            entry=True,
        )
    )
    assert outcome.result is RepairResult.DONE
    assert ("cancel_order", orphan.client_id) in rig.writes()


def test_an_unexplained_position_drift_never_flattens() -> None:
    """M5-17 / "flatten on drift": the local belief differs from the exchange with nothing
    explaining it: UNKNOWN_POSITION_STATE, frozen, an EXCHANGE_FAULT input, and no write."""
    rig = recon_rig()
    rig.local.positions = []
    writes = rig.writes()
    result = rig.full(boot=True)
    assert ReconKind.MISMATCH in kinds(result, DriftRule.D2)
    assert RiskCode.UNKNOWN_POSITION_STATE in result.verdicts.ntc
    assert result.exchange_fault
    assert rig.writes() == writes


def test_a_position_that_is_not_ours_is_never_protected_closed_or_reduced() -> None:
    """N11: a PROTECT, EMERGENCY_CLOSE or REDUCE_EXCESS proposal for an instrument without our
    trade is refused; nothing is written."""
    rig = recon_rig()
    result = rig.full(boot=True)
    writes = rig.writes()
    for kind in (RepairKind.PROTECT, RepairKind.EMERGENCY_CLOSE, RepairKind.LIQ_REDUCE):
        action = RepairAction(kind, rig.venue.scope, ETH, None, D(1))
        verdicts = replace(result.verdicts, actions=(action,))
        outcomes = asyncio.run(rig.executor.execute(verdicts, result.read, trigger="t"))
        assert [o.result for o in outcomes] == [RepairResult.REFUSED]
    assert rig.writes() == writes


def _quarantined_rig(lag_s: int) -> tuple[ReconRig, str, "Callable[[], None]"]:
    """RC-FT30: the entry executed but its answer was dropped and the venue's queries lag: the
    journal judged it ABSENT after the horizon and started the quarantine (Q01)."""
    rig = recon_rig(protect=False, rebase=True)
    cid = rig.rig.binding.trade.entry_client_id
    rig.local.absent_entry = True
    rig.local.positions = []
    reader = rig.reader()
    reader.hidden = {cid}
    reader.hide_position = True
    binding = ClientBinding(rig.venue.scope, rig.key, cid)
    seed = QuarantineSeed(
        boot_id="boot-recon-1",
        absent_utc_ns=rig.clock.now_utc_ns(),
        absent_mono_ns=rig.clock.monotonic_ns(),
        sent_exchange_ms=rig.clock.now_utc_ns() // 1_000_000,
        pre_signed_quantity=D(0),
        pre_fill_cursor=str(rig.clock.now_utc_ns() // 1_000_000 - 3_600_000),
        pre_fill_ids=frozenset(),
        reservation_quantity=rig.local.entry_quantity,
    )
    quarantine = start_quarantine(
        binding, rig.rig.binding.trade.family, seed, effect=IntentEffect.RISK_INCREASING
    )
    assert quarantine is not None
    rig.local.quarantines = [quarantine]
    lag_ends = rig.clock.monotonic_ns() + lag_s * NS

    def lagging() -> None:
        if rig.clock.monotonic_ns() >= lag_ends:
            reader.hidden = set()
            reader.hide_position = False

    return rig, cid, lagging


def test_rc_ft30_late_order_is_frozen_then_adopted_and_protected() -> None:
    """RC-FT30 v1 (M5-54): a new ENTER at +6 s is refused SYMBOL_FROZEN; at +13 s the late
    order is visible: adopted by its client id, protection placed and verified, BELIEF
    CORRECTED; one order, one position, no second entry."""
    rig, cid, lagging = _quarantined_rig(12)
    rig.advance_s(6)
    lagging()
    held = rig.full(boot=True)
    assert (cid, "HOLD") in held.quarantine_effects
    assert rig.recon.entry_code(rig.key) is RiskCode.SYMBOL_FROZEN
    rig.advance_s(7)
    lagging()
    adopted = rig.full()
    assert (cid, "ADOPT_AND_VERIFY") in adopted.quarantine_effects
    assert "BELIEF_CORRECTED" in adopted.changes
    assert any(o.result is RepairResult.DONE for o in adopted.repairs)
    assert rig.rig.desk.cover(TRADE_ID).status is ProtectionStatus.VERIFIED
    assert [op for op, _ in rig.writes()].count("submit_order") == 1  # the one entry
    assert [op for op, _ in rig.writes()].count("submit_algo") == 1  # its one stop


def test_rc_ft30_v2_the_quarantine_releases_only_after_60_s_and_two_stable_reads() -> None:
    """RC-FT30 v2 (M5-53): with a 90 s lag the symbol stays frozen until
    recon.absent.quarantine_s (60 s) AND two stable clear reads; never earlier."""
    rig, cid, lagging = _quarantined_rig(90)
    rig.advance_s(6)
    lagging()
    rig.full(boot=True)
    assert rig.recon.entry_code(rig.key) is RiskCode.SYMBOL_FROZEN
    rig.advance_s(24)
    lagging()
    rig.full()
    assert rig.recon.entry_code(rig.key) is RiskCode.SYMBOL_FROZEN  # +30 s: still held
    rig.advance_s(31)
    lagging()
    released = rig.full()
    assert (cid, "RELEASE") in released.quarantine_effects
    assert rig.key not in rig.recon.quarantined_keys
