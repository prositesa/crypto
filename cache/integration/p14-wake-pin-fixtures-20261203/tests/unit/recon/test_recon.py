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
from itertools import pairwise
from typing import TYPE_CHECKING

import pytest

from tests.unit.execution.e12_support import TRADE_ID
from tests.unit.recon.e13_support import (
    COIN_KEY,
    ReconRig,
    foreign_like,
    not_match,
    own_resting,
    recon_rig,
    resting_entry,
    stream_state,
)
from tests.unit.sim import order as sim_order
from tests.unit.sim import profile
from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript
from trader.execution.protection import CloseRole, ProtectionStatus, close_request
from trader.recon.account import ReconAccountReader
from trader.recon.recon import LinkState, PassKind, Recon, ReconError, ReconPass, classify_closure
from trader.recon.repairs import RepairResult
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    Ownership,
    client_id,
)
from trader_domain.recon_model import (
    ClientBinding,
    DriftRule,
    QuarantineSeed,
    ReadSet,
    ReconKind,
    RepairAction,
    RepairKind,
    quarantine_pre_entry,
    start_quarantine,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import (
    BracketSource,
    PoolBalance,
    ReconciliationStatus,
    best_bracket_table,
)
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_money import cum_continuity_report
from trader_domain.user_events import AccountBalanceUpdate, AccountEvent, EventStamp
from trader_domain.venue_models import (
    OrderRequest,
    OrderStore,
    VenueFill,
    VenuePosition,
    VenueResult,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.venue_ports import VenueReads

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
    gaps = [(b - a) // NS for a, b in pairwise(probes)]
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
    assert rig.recon.state() is LinkState.RUNNING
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
    assert len(result.n13_queries) == 4 * 9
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
    stop_cid = rig.local._algos()[0].request.client_id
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


def _pool(wallet: Decimal) -> PoolBalance:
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
    rig.local.expected_pools = (_pool(_wallet(rig) - D(100)),)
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
    rig.local.expected_pools = (_pool(_wallet(rig)),)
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


# --- a QUICK judges only what it read (E13 "never treat a failed read as empty") ----------------


def test_a_quick_of_the_other_segment_never_judges_the_usd_m_position() -> None:
    """A QUICK of the COIN-M instrument alone leaves the USD-M segment out of the packet: the
    held BTCUSDT position it did not read is never flat, closed, a fault or frozen."""
    rig = recon_rig()
    rig.local.track_coin = True
    settled(rig)
    rig.advance_s(1)
    result = asyncio.run(rig.recon.quick(frozenset({COIN_KEY}), "L-A"))
    assert result is not None
    assert [p.scope.segment for p in result.read.segments] == [ContractVenue.COIN_M]
    assert all(v.key != rig.key for v in result.verdicts.verdicts)
    assert result.closures == ()
    assert not result.exchange_fault
    assert rig.key not in result.verdicts.blocked_keys
    assert result.changes == ()
    assert rig.recon.entry_code(rig.key) is None


def test_a_quick_of_one_held_symbol_never_judges_another_held_symbol() -> None:
    """Two held symbols: an order event on BTCUSDT reads BTCUSDT only; the other held position
    (ETHUSDT, not read) gets no verdict, no closure and no EXCHANGE_FAULT."""
    rig = recon_rig()
    settled(rig)
    rig.local.extra_held.add(ETH)
    rig.local.positions.append(rig.local.positions[0].model_copy(update={"key": ETH}))
    rig.advance_s(1)
    rig.recon.after_action(rig.key)
    (result,) = rig.tick()
    assert result.kind is PassKind.QUICK
    assert all(v.key != ETH for v in result.verdicts.verdicts)
    assert result.closures == ()
    assert not result.exchange_fault
    assert ETH not in rig.recon.frozen_keys
    assert ("D2", "MISMATCH", "RC-O06", "ETHUSDT") not in not_match(result)


# --- freezes, L-B and the 120 s HALT from a QUICK ---------------------------------------------


def _hidden_resting(rig: ReconRig) -> str:
    """An own resting entry the venue's queries do not show (the REST query lag)."""
    cid = own_resting(rig)
    rig.reader().hidden = {cid}
    return cid


def test_an_unknown_found_by_a_quick_freezes_the_symbol_and_l_b_halts_at_max_resolve() -> None:
    """N6, L-B: the UNKNOWN a QUICK finds freezes its symbol at once (SYMBOL_FROZEN, not only
    at the next FULL run); L-B rechecks it and at recon.max_resolve_s (120 s) the venue goes
    HALTED, latched, with protection untouched."""
    rig = recon_rig()
    settled(rig)
    _hidden_resting(rig)
    rig.advance_s(1)
    rig.recon.after_action(rig.key)
    (quick,) = rig.tick()
    assert quick.kind is PassKind.QUICK
    assert rig.key in quick.verdicts.blocked_keys
    assert rig.recon.entry_code(rig.key) is RiskCode.SYMBOL_FROZEN
    writes = rig.writes()
    halted_at = None
    for second in range(1, 131):
        rig.advance_s(1)
        rig.tick()
        if halted_at is None and rig.recon.halted:
            halted_at = second
    assert halted_at is not None
    assert 119 <= halted_at <= 121
    assert rig.recon.state() is LinkState.HALTED
    assert rig.recon.entry_code() is RiskCode.RECONCILIATION_FAILED
    assert not rig.recon.resolve()  # the only FULL read predates the QUICK's latch
    assert rig.recon.halted
    assert rig.writes() == writes  # a HALT writes nothing; the stop stays
    assert asyncio.run(rig.rig.desk.verify(TRADE_ID)) is ProtectionStatus.VERIFIED


def test_l_b_rechecks_every_recheck_ms_and_never_on_every_tick() -> None:
    """PLAN 7.2 L-B, M66: a blocked symbol is read again every exec.indeterminate.recheck_ms
    (1000 ms), not on every 100 ms tick (no probe storm)."""
    rig = recon_rig()
    settled(rig)
    _hidden_resting(rig)
    rig.advance_s(1)
    rig.recon.after_action(rig.key)
    rig.tick()
    passes: list[ReconPass] = []
    for _ in range(30):
        rig.rig.advance_ms(100)
        passes.extend(rig.tick())
    rechecks = [p for p in passes if p.trigger == "L-B"]
    assert 2 <= len(rechecks) <= 4


# --- the history cursors ----


class _LateClock:
    """The exchange-corrected time, usable for ``usable`` calls and then not (K3)."""

    def __init__(self, rig: ReconRig, usable: int) -> None:
        self.rig = rig
        self.left = usable

    def corrected_utc_ns(self) -> int | None:
        self.left -= 1
        return self.rig.clock.now_utc_ns() if self.left >= 0 else None


def test_the_history_cursors_move_only_with_a_judged_read_and_keep_the_resolve_horizon() -> None:
    """A FULL run thrown away (no usable corrected time after its reads) moves no cursor; an
    accepted one keeps an overlap of recon.max_resolve_s, so a fill lagging up to that long
    is still inside the next window."""
    rig = recon_rig()
    settled(rig)
    cursors = dict(rig.recon._cursor_ms)
    income = dict(rig.recon._income_since_ms)
    rig.advance_s(300)
    rig.recon._corrected = _LateClock(rig, usable=2)  # both segments read, then K3 fails
    assert asyncio.run(rig.recon.full("TEST")) is None
    assert rig.recon._cursor_ms == cursors
    assert rig.recon._income_since_ms == income
    rig.recon._corrected = rig.corrected
    rig.full()
    now_ms = rig.clock.now_utc_ns() // 1_000_000
    horizon = rig.recon.keys.max_resolve_s * 1000
    assert rig.recon._cursor_ms[rig.key] == now_ms - horizon
    assert rig.recon._income_since_ms == {
        ContractVenue.USD_M: now_ms - horizon,
        ContractVenue.COIN_M: now_ms - horizon,
    }


# --- N13 ----


def test_n13_finds_a_lost_commit_close_judges_it_and_holds_dispatch_meanwhile() -> None:
    """N13: an emergency close was sent but its journal commit was lost. When D14 flags the
    symbol, the candidate ids are read by id before any dispatch on it (the symbol is held
    meanwhile); the close found is in the read's by_id (judged and handed to the OMS) and no
    second close is written."""
    rig = recon_rig(wrap=True)
    resting_entry(rig.venue, serial=7, price="80000.00")  # the D14 trigger (an old backup)
    close = close_request(rig.rig.binding, CloseRole.EMERGENCY, D("0.010"), long=True, attempt=0)
    sent = asyncio.run(
        rig.venue.submit_order(
            DispatchToken(close.dispatch_key), close, deadline_ns=rig.clock.monotonic_ns() + NS
        )
    )
    assert sent.outcome.data_trustworthy
    held: list[frozenset[InstrumentKey]] = []

    def watch(name: str, cid: str | None) -> None:
        if name == "order_by_client_id" and cid == close.client_id:
            held.append(rig.recon.n13_pending)

    rig.reader().on_read = watch
    result = rig.full(boot=True)
    assert close.client_id in result.n13_found
    assert held == [frozenset({rig.key})]
    # The close is related to its surviving parent; the other serial7 PRIMARY
    # orphan still has no parent context. Discovering one cannot resolve the other.
    assert rig.recon.n13_pending == frozenset({rig.key})
    found = [o for p in result.read.segments for o in p.by_id if o.client_id == close.client_id]
    assert len(found) == 1
    snapshot = found[0].result.snapshot
    assert snapshot is not None
    assert snapshot.status is OrderStatus.FILLED
    closes = [cid for op, cid in rig.writes() if op == "submit_order" and cid and cid[:3] == "emg"]
    assert closes == [close.client_id]
    # a later pass of the same D14 episode does not sweep again
    rig.advance_s(1)
    assert rig.full().n13_queries == ()


# --- S6: a stop that left the open store while core was down ----


def test_a_stop_triggered_in_a_gap_is_resolved_by_id_and_the_account_converges() -> None:
    """S6 "resolve every UNKNOWN by id" for stops, L-E allAlgoOrders and forceOrders: the stop
    that triggered while nothing read is found by its client id and handed to the OMS, so it
    is not UNKNOWN (RC-D06) in the next reads and the account converges."""
    rig = recon_rig()
    settled(rig)
    stop_cid = rig.local._algos()[0].request.client_id
    rig.rig.mark("81000.00")
    rig.advance_s(1)
    assert rig.rig.position().signed_quantity == 0
    first = rig.full()
    assert first.closures == ((TRADE_ID, "STOP_LOSS_HIT"),)
    names = {name for _, name, _ in rig.reader().calls}
    assert {"algos_since", "liquidations_since"} <= names
    assert ("algo_by_client_id", stop_cid) in {(name, cid) for _, name, cid in rig.reader().calls}
    assert stop_cid in rig.local.archived_algos
    later = []
    for _ in range(3):
        rig.advance_s(1)
        later.append(rig.full())
    assert all(("D1", "UNKNOWN", "RC-D06", "BTCUSDT") not in not_match(p) for p in later)
    assert later[-1].consistent, not_match(later[-1])


# --- D5 WITHDRAW: HALTED and the void latched ----


def test_rc_ft21_a_withdraw_stays_halted_on_later_reads_until_resolved() -> None:
    """D5 WITHDRAW (PLAN 7.5, AMENDMENT 3): HALTED and WITHDRAWAL_PERMISSION_DETECTED stay
    after later FULL reads; the durable LiveAuthorization void is handed to the authority
    once; only recon.resolve clears the HALT, and only after the condition is gone."""
    rig = recon_rig()
    settled(rig)
    rig.advance_s(1)
    rig.recon.on_event(_account_event(rig, "WITHDRAW", "-100"))
    (withdrawn,) = rig.tick()
    assert rig.voids.calls == [(VenueId.BINANCE, withdrawn.report_id, "RC-O09:withdraw")]
    assert not rig.recon.resolve()  # the latest FULL read is itself the withdrawal
    rig.advance_s(1)
    later = rig.full()
    assert not later.verdicts.halted
    assert rig.recon.state() is LinkState.HALTED
    assert rig.recon.funds_outflow_detected
    assert rig.recon.entry_code() is RiskCode.RECONCILIATION_FAILED
    facts = rig.recon.venue_facts(as_of_utc_ns=1, clock_usable=True, live_lock_passed=False)
    assert facts.withdrawal_permission_detected
    assert facts.reconciliation is ReconciliationStatus.FAILED
    assert len(rig.voids.calls) == 1
    assert rig.recon.resolve()
    assert rig.recon.state() is LinkState.RUNNING
    assert not rig.recon.funds_outflow_detected


# --- the stable-read rule ----


def test_an_inconsistent_full_read_resets_the_stable_count() -> None:
    """M5-46: consistent, inconsistent, consistent is not two agreeing reads in a row."""
    rig = recon_rig()
    assert rig.full(boot=True).consistent
    rig.venue.faults = FaultScript((Fault(FaultKind.REFUSE_503, "positions", 0, None),))
    rig.advance_s(1)
    assert not rig.full().consistent
    rig.venue.faults = FaultScript(())
    rig.advance_s(1)
    assert rig.full().consistent
    assert not rig.recon.stable()
    assert not rig.recon.entries_allowed()


# --- repairs: N12, guard orders, the duplicate stop ----


def test_rc_ft30_v2_after_the_release_a_late_fill_is_closed_reduce_only_for_its_excess() -> None:
    """RC-FT30 v2 continued (N12, RC-O11): the quarantine releases at 60 s; the new ENTER of the
    same intent passes Q05 and fills; then the late original order and its fill appear: the
    intent holds twice its approval, and exactly the excess is closed by one reduce-only xsc."""
    rig, cid, lagging = _quarantined_rig(90)
    rig.advance_s(6)
    lagging()
    rig.full(boot=True)
    rig.advance_s(24)
    lagging()
    rig.full()
    rig.advance_s(31)
    lagging()
    released = rig.full()
    assert (cid, "RELEASE") in released.quarantine_effects
    released_q = rig.local.quarantines[0]
    rig.advance_s(1)
    fresh = asyncio.run(rig.recon.quick(frozenset({rig.key}), "Q05"))
    assert fresh is not None
    assert quarantine_pre_entry(released_q, fresh.read).entries_allowed  # Q05 on a fresh QUICK
    retry = sim_order(profile(), serial=8, quantity=str(rig.local.entry_quantity))
    placed = asyncio.run(
        rig.venue.submit_order(
            DispatchToken(retry.dispatch_key), retry, deadline_ns=rig.clock.monotonic_ns() + NS
        )
    )
    assert placed.outcome.data_trustworthy
    rig.local.extra_clients.add(ClientBinding(rig.venue.scope, rig.key, retry.client_id))
    rig.local.exposure_clients.add(retry.client_id)
    rig.advance_s(30)
    lagging()  # the lag ends at 90 s: the late order and its fill are visible
    late = rig.full()
    excess = [a for a in late.verdicts.actions if a.kind is RepairKind.REDUCE_EXCESS]
    assert [a.quantity for a in excess] == [rig.local.entry_quantity], not_match(late)
    closes = [c for op, c in rig.writes() if op == "submit_order" and c and c[:3] == "xsc"]
    assert len(closes) == 1
    row = asyncio.run(
        rig.venue.order_by_client_id(rig.key, closes[0], deadline_ns=rig.clock.monotonic_ns() + NS)
    ).snapshot
    assert row is not None
    assert row.reduce_only
    assert row.side is Side.SELL
    assert row.quantity == rig.local.entry_quantity


def _guard_cid() -> str:
    """A guard-minted protective stop id (gps; sbox mints it, core never can)."""
    return "gpsS00" + "1" * 26


def _renamed_stop(read: ReadSet, old: str, new: str) -> ReadSet:
    """The read with the stop ``old`` shown under client id ``new`` (a guard-minted order)."""
    segments = []
    for packet in read.segments:
        algos = packet.algos
        if algos is not None and algos.result.snapshot is not None:
            rows = tuple(
                r.model_copy(update={"client_id": new}) if r.client_id == old else r
                for r in algos.result.snapshot
            )
            algos = replace(algos, result=replace(algos.result, snapshot=rows))
        segments.append(replace(packet, algos=algos))
    return replace(read, segments=tuple(segments))


def test_a_guard_minted_order_is_never_cancelled_by_recon() -> None:
    """AMENDMENT 5: gps, gfl and gfd orders are sbox's own: a CANCEL_BY_ID proposal for one is
    REFUSED and no cancel leaves."""
    rig = recon_rig()
    result = rig.full(boot=True)
    stop_cid = rig.local._algos()[0].request.client_id
    guard = _guard_cid()
    read = _renamed_stop(result.read, stop_cid, guard)
    action = RepairAction(RepairKind.CANCEL_BY_ID, rig.venue.scope, rig.key, guard, None)
    verdicts = replace(result.verdicts, actions=(action,))
    writes = rig.writes()
    (outcome,) = asyncio.run(rig.executor.others(verdicts, read, trigger="t"))
    assert outcome.result is RepairResult.REFUSED
    assert outcome.detail == "GUARD_ORDER"
    assert rig.writes() == writes


def test_rc_p07_a_duplicate_stop_is_cancelled_only_after_protection_is_verified() -> None:
    """D9 RC-P07: keep one stop, cancel the rest by id, but never before the position's
    protection is VERIFIED (else the only working stop could go)."""
    rig = recon_rig(protect=True, restart=True)
    result = rig.full(boot=True, execute=False)
    stop_cid = rig.local._algos()[0].request.client_id
    action = RepairAction(
        RepairKind.CANCEL_BY_ID,
        rig.venue.scope,
        rig.key,
        stop_cid,
        None,
        after_protection_verified=True,
    )
    verdicts = replace(result.verdicts, actions=(action,))
    writes = rig.writes()
    (held,) = asyncio.run(rig.executor.others(verdicts, result.read, trigger="t"))
    assert held.result is RepairResult.HELD
    assert held.detail == "PROTECTION_UNVERIFIED"
    assert rig.writes() == writes
    asyncio.run(rig.executor.adopt_and_verify(rig.venue.scope, rig.key))
    assert any(c.status is ProtectionStatus.VERIFIED for c in rig.executor.desk.covers())
    (done,) = asyncio.run(rig.executor.others(verdicts, result.read, trigger="t"))
    assert done.result is RepairResult.DONE
    assert ("cancel_algo", stop_cid) in rig.writes()


# --- L-D light polls and H5-09 --------------------------------------------------------------------


def test_light_polls_follow_their_own_cadence_and_owe_a_full_run_on_a_change() -> None:
    """L-D: balance every recon.poll_s.balance (60 s), apiTradingStatus every 300 s and
    symbolConfig every 600 s between FULL runs; a balance change owes a FULL run."""
    rig = recon_rig()
    settled(rig)
    for _ in range(58):
        rig.advance_s(1)
        rig.tick()
    assert sum(1 for _, name, _ in rig.reader().calls if name == "balances") == 2  # the FULLs
    rig.advance_s(1)
    rig.tick()
    assert sum(1 for _, name, _ in rig.reader().calls if name == "balances") == 3
    rig.venue.funding(rig.key, "fund-9", D("0.50"), utc_ns=rig.clock.now_utc_ns())
    rig.advance_s(60)
    rig.tick()  # the balance poll sees the change
    rig.advance_s(1)
    (owed,) = rig.tick()
    assert owed.kind is PassKind.FULL
    assert owed.trigger == "L-D:balance"


def test_h5_09_brackets_and_commission_are_reloaded_on_contract_info() -> None:
    """H5-09: a !contractInfo push reloads the instrument's brackets and commission; the
    cum-continuity check travels with the table; a SYNTHETIC table is never handed on for the
    LIVE book, where the P4 bracket rule then answers CALC_FAILURE."""
    rig = recon_rig()
    settled(rig)
    rig.recon.on_contract_info(rig.key)
    rig.advance_s(1)
    rig.tick()
    assert [t.key for t, _ in rig.terms.brackets_seen] == [rig.key]
    assert rig.terms.commissions == [rig.key]
    (table, continuous) = rig.terms.brackets_seen[0]
    assert continuous is cum_continuity_report(table).continuous
    assert table.source is BracketSource.SYNTHETIC_PAPER  # SimExchange's own table
    assert best_bracket_table(RiskBook.LIVE, (table,)) is None  # CALC_FAILURE on LIVE


@pytest.mark.parametrize("purpose", [DispatchPurpose.EXCESS_CLOSE, DispatchPurpose.EMERGENCY])
def test_n13_discovers_actual_two_leg_lgu_lost_commit_before_any_duplicate_close(
    purpose: DispatchPurpose,
) -> None:
    """Real Recon/Sim public APIs; synthetic exchange DATA, no native custody claim."""
    rig = recon_rig(wrap=True)
    resting_entry(rig.venue, serial=7, price="80000.00")
    original = close_request(rig.rig.binding, CloseRole.EMERGENCY, D("0.010"), long=True, attempt=0)
    dispatch = DispatchKey(original.dispatch_key.intent_id, purpose, 0, 3)
    cid = client_id(dispatch, ClientIdRole.LGU, BookLetter.SIMULATION, rig.key.segment, 0)
    fields = {name: getattr(original, name) for name in OrderRequest.model_fields}
    fields.update(dispatch_key=dispatch, client_id=cid)
    close = OrderRequest.model_validate(fields, strict=True)
    sent = asyncio.run(
        rig.venue.submit_order(
            DispatchToken(dispatch), close, deadline_ns=rig.clock.monotonic_ns() + NS
        )
    )
    assert sent.outcome.data_trustworthy
    held: list[frozenset[InstrumentKey]] = []

    def watch(name: str, observed_cid: str | None) -> None:
        if name == "order_by_client_id" and observed_cid == cid:
            held.append(rig.recon.n13_pending)

    rig.reader().on_read = watch
    result = rig.full(boot=True)
    assert cid in result.n13_queries
    assert cid in result.n13_found
    assert held == [frozenset({rig.key})]
    found = [row for packet in result.read.segments for row in packet.by_id if row.client_id == cid]
    assert len(found) == 1
    assert found[0].result.snapshot is not None
    assert found[0].result.snapshot.status is OrderStatus.FILLED
    assert [
        observed
        for operation, observed in rig.writes()
        if operation == "submit_order" and observed and observed.startswith("lgu")
    ] == [cid]
    # The close is related to its surviving parent; the other serial7 PRIMARY
    # orphan still has no parent context. Discovering one cannot resolve the other.
    assert rig.recon.n13_pending == frozenset({rig.key})


class _PositionReceiptObserver:
    """Simulation observation only; never supplies account projection authority."""

    def __init__(self, recon: Recon) -> None:
        self.recon = recon
        self.reads: list[ReadSet] = []
        self.responses: list[object] = []
        self.captures: list[object] = []

    def capture_positions(
        self, reader: "VenueReads", result: VenueResult[tuple[VenuePosition, ...]]
    ) -> object:
        receipt = (reader, result)
        self.captures.append(receipt)
        return receipt

    def facts(self, read: ReadSet) -> None:
        receipts = self.recon.position_receipts(read)
        assert receipts
        assert all(
            any(receipt is captured for captured in self.captures) for _, _, receipt in receipts
        )
        assert all(reader is self.recon._reads[reader.scope.segment] for reader, _, _ in receipts)
        assert all(result.snapshot is not None for _, result, _ in receipts)
        with pytest.raises(ReconError, match="POSITION_RECEIPT_OWNER_REFUSED"):
            self.recon.position_receipts(replace(read))
        self.reads.append(read)
        self.responses.extend(result for _, result, _ in receipts)


def test_position_receipts_are_same_pass_only_and_not_cloned_snapshot_authority() -> None:
    """Real simulation read pipeline; no account facts/peer/native custody is donated."""
    rig = recon_rig()
    observer = _PositionReceiptObserver(rig.recon)
    rig.recon._projection = observer
    rig.recon._account = ReconAccountReader(
        clock=rig.clock, max_age_ms=rig.recon._keys.account_max_age_ms
    )
    first = rig.full(boot=True)
    assert observer.reads == [first.read]
    with pytest.raises(ReconError, match="POSITION_RECEIPT_OWNER_REFUSED"):
        rig.recon.position_receipts(first.read)
    old_responses = tuple(observer.responses)
    rig.advance_s(1)
    second = rig.full()
    assert observer.reads == [first.read, second.read]
    assert all(
        old is not new for old in old_responses for new in observer.responses[len(old_responses) :]
    )
    assert rig.recon._position_receipt_read is None
    assert rig.recon._position_receipts == ()
    assert rig.recon._pass_task is None


def test_position_receipt_owner_is_retired_when_projection_raises() -> None:
    """An original projection failure keeps its exception and retires private receipts."""
    rig = recon_rig()
    failure = RuntimeError("DECLARED_PROJECTION_FAILURE_DATA")

    class FailedProjection(_PositionReceiptObserver):
        def facts(self, read: ReadSet) -> None:
            super().facts(read)
            raise failure

    observer = FailedProjection(rig.recon)
    rig.recon._projection = observer
    rig.recon._account = ReconAccountReader(
        clock=rig.clock, max_age_ms=rig.recon._keys.account_max_age_ms
    )
    with pytest.raises(RuntimeError) as caught:
        rig.full(boot=True)
    assert caught.value is failure
    assert len(observer.reads) == 1
    with pytest.raises(ReconError, match="POSITION_RECEIPT_OWNER_REFUSED"):
        rig.recon.position_receipts(observer.reads[0])
    assert rig.recon._position_receipts == ()
    assert rig.recon._position_receipt_read is None
    assert rig.recon._pass_task is None
    assert rig.recon.entry_code() is RiskCode.RECONCILIATION_PENDING


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    riskcode_reconciliation_pending: str = RiskCode.RECONCILIATION_PENDING
    assert riskcode_reconciliation_pending == "NTC.RECONCILIATION_PENDING"
