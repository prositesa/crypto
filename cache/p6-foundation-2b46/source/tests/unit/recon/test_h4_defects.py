"""P5 H4 drift-adversary defects H4-D1..H4-D7: regression tests of the real Recon.

Owner documents: .cache/p5-design/PLAN.md section 7 (7.2 L-E, 7.3 "UNKNOWN (a read failed:
never 'missing', never 'flat')", 7.5 D2, D3, D5, D15), M66 and P5 AMENDMENT 5 section 5 E3 (a
gfl or gfd order is adopted as a reduce-only close and its fills explain D2, NTC.GUARD_BACKSTOP,
no EXCHANGE_FAULT input, no HALTED). The defects were found by the non-author H4 adversary
(``.cache/hardening/h4/REPORT.md``, "Product defects found"); each test below is the defect's
reproducer translated onto the E13 rig (``tests/unit/recon/e13_support.py``).

The adversary's view of a segment is ``Adversary``: it fails or raises one named read and shows
a real client id under another id and ownership (a real close shown as sbox's gfl, a delivery
settlement, a foreign web order). ``Sbox`` is sbox's write.status of guard-minted ids.
"""

import asyncio
from dataclasses import replace
from decimal import Decimal
from typing import Final, cast

import pytest

from tests.unit.recon.e13_support import (
    COIN_KEY,
    NS,
    ReconRig,
    Wrapped,
    recon_rig,
)
from tests.unit.sim import order as sim_order
from tests.unit.sim import profile
from trader.adapters.sim.exchange import SimExchange
from trader.execution.protection import CloseRole, close_request
from trader.recon.recon import PassKind, ReconPass
from trader.recon.repairs import RepairResult
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import TimeInForce
from trader_domain.exec_ids import Ownership
from trader_domain.outcomes import ClassifiedOutcome, classify_read_outcome
from trader_domain.recon_model import ClientBinding, DriftRule, ReconKind, RepairKind
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import PoolBalance
from trader_domain.venue_models import VenueAlgo, VenueFill, VenueOrder, VenueResult
from trader_domain.venue_ports import DispatchToken, VenueReads
from trader_domain.venues import InstrumentKey

D = Decimal
FAILED: Final = classify_read_outcome(http_status=503, message="Service Unavailable.")
"""A retryable read failure: a classified outcome that carries no data."""
NOT_FOUND: Final = classify_read_outcome(http_status=400, exchange_code=-2013)
_READS: Final = frozenset(
    {
        "order_by_client_id",
        "algo_by_client_id",
        "working_orders",
        "working_algos",
        "positions",
        "balances",
        "fills_since",
        "orders_since",
        "algos_since",
        "liquidations_since",
        "income_window",
        "symbol_config",
        "position_mode",
        "asset_mode",
        "trading_status",
        "brackets",
        "commission",
    }
)


def gfl_id() -> str:
    return "gflS00" + "1" * 26


def gfd_id() -> str:
    return "gfdS00" + "1" * 26


def gps_id() -> str:
    return "gpsS00" + "1" * 26


class Adversary(Wrapped):
    """One segment's reads as the adversary shows them: ``fail`` answers a read with a failed
    outcome, ``raises`` makes it raise, ``rename`` shows a real client id under another id and
    ownership in every row (a by-id query of the hidden real id answers "does not exist")."""

    def __init__(self, venue: SimExchange) -> None:
        super().__init__(venue)
        self.fail: dict[str, ClassifiedOutcome] = {}
        self.raises: dict[str, BaseException] = {}
        self.rename: dict[str, tuple[str, Ownership]] = {}

    def __getattr__(self, name: str) -> object:
        attribute = getattr(self.venue, name)
        if name not in _READS or not callable(attribute):
            return attribute

        async def read(*args: object, **kwargs: object) -> object:
            cid = args[1] if len(args) > 1 and isinstance(args[1], str) else None
            self.calls.append((len(self.venue.log), name, cid))
            if name in self.raises:
                raise self.raises[name]
            failed = self.fail.get(name)
            if failed is not None:
                return VenueResult(failed, None)
            if cid is not None:
                if cid in self.rename:
                    return VenueResult(NOT_FOUND, None)
                real = next((r for r, (shown, _) in self.rename.items() if shown == cid), None)
                if real is not None:
                    args = (args[0], real, *args[2:])
            result = Wrapped._shape(self, name, await attribute(*args, **kwargs))
            return self._renamed(result)

        return read

    def _row(self, row: object) -> object:
        if isinstance(row, VenueOrder | VenueAlgo | VenueFill) and row.client_id in self.rename:
            shown, owner = self.rename[row.client_id]
            return row.model_copy(update={"client_id": shown, "ownership": owner})
        return row

    def _renamed(self, result: object) -> object:
        if not isinstance(result, VenueResult) or result.snapshot is None:
            return result
        snapshot = result.snapshot
        if isinstance(snapshot, tuple):
            return VenueResult(result.outcome, tuple(self._row(row) for row in snapshot))
        return VenueResult(result.outcome, self._row(snapshot))


class Sbox:
    """sbox's write.status by guard-minted client id: True SENT, False NEVER_SENT, None
    UNKNOWN (an id sbox does not know); ``down`` makes the port raise."""

    def __init__(self) -> None:
        self.answers: dict[str, bool | None] = {}
        self.asked: list[str] = []
        self.down: BaseException | None = None

    async def sent(self, binding: ClientBinding) -> bool | None:
        self.asked.append(binding.client_id)
        if self.down is not None:
            raise self.down
        return self.answers.get(binding.client_id)


def h4_rig() -> tuple[ReconRig, Adversary, Adversary, Sbox]:
    """The E13 rig (a filled, protected SIMULATION long on USD-M BTCUSDT, an empty COIN-M
    segment) with the adversary between Recon and both segments and sbox's write.status."""
    rig = recon_rig()
    usd, coin = Adversary(rig.venue), Adversary(rig.coin)
    rig.recon._reads[ContractVenue.USD_M] = cast("VenueReads", usd)
    rig.recon._reads[ContractVenue.COIN_M] = cast("VenueReads", coin)
    sbox = Sbox()
    rig.recon._sent_status = sbox
    return rig, usd, coin, sbox


def settled(rig: ReconRig) -> None:
    """The boot FULL run and one more a second later: the consistent, stable start."""
    rig.full(boot=True)
    rig.advance_s(1)
    rig.full()
    assert rig.recon.entries_allowed(rig.key)


def outside_close(rig: ReconRig, quantity: Decimal) -> str:
    """A reduce-only MARKET close of our long sent with no journal row (sbox's flatten, a
    delivery settlement, ...): the adversary decides what it is shown as. Its real client id is
    one no surviving intent derives (N13 never finds it)."""
    binding = replace(rig.rig.binding, intent_id="ti_" + "W" * 26)
    request = close_request(binding, CloseRole.EMERGENCY, quantity, long=True, attempt=0)
    result = asyncio.run(
        rig.venue.submit_order(
            DispatchToken(request.dispatch_key), request, deadline_ns=rig.clock.monotonic_ns() + NS
        )
    )
    assert result.outcome.data_trustworthy, result.outcome
    return request.client_id


def booked(rig: ReconRig, result: ReconPass) -> ReconPass:
    """The engine's OMS books the executor's own settled cancels (an own algo cancelled by id
    leaves the open store and is archived), as the ExecEngine does for every system write."""
    for outcome in result.repairs:
        if outcome.kind is RepairKind.CANCEL_BY_ID and outcome.result is RepairResult.DONE:
            for algo in rig.local._algos():
                if outcome.target in {algo.algo_id, algo.request.client_id}:
                    rig.local.archived_algos.add(algo.request.client_id)
    return result


def d2(result: ReconPass, key: InstrumentKey) -> list[ReconKind]:
    return [v.kind for v in result.verdicts.verdicts if v.rule is DriftRule.D2 and v.key == key]


# --- H4-D1: a failed history read is UNKNOWN, never CONSISTENT --------------------------------


@pytest.mark.parametrize(
    "read_name", ["orders_since", "algos_since", "liquidations_since", "income_window"]
)
def test_h4_d1_a_failed_history_read_is_unknown_and_refuses_entries(read_name: str) -> None:
    """7.3/7.2 L-E: a FULL run whose allOrders, allAlgoOrders, forceOrders or income read
    failed proved nothing about that window: an UNKNOWN verdict, the run is not consistent and
    risk-increasing entries are refused (fail closed)."""
    rig, usd, _, _ = h4_rig()
    settled(rig)
    usd.fail[read_name] = FAILED
    rig.advance_s(6)
    result = rig.full()
    assert any(v.kind is ReconKind.UNKNOWN for v in result.verdicts.verdicts), read_name
    assert not result.consistent, read_name
    assert not rig.recon.entries_allowed(), read_name
    assert rig.recon.entry_code(rig.key) is RiskCode.RECONCILIATION_PENDING


# --- H4-D2: the history cursors move per read and per segment, only on success ----------------


@pytest.mark.parametrize("read_name", ["algos_since", "liquidations_since"])
def test_h4_d2a_no_instrument_cursor_moves_past_a_failed_window_read(read_name: str) -> None:
    """E13: a cursor moves only once its window was read; a failed allAlgoOrders or forceOrders
    read keeps the instrument's old window, so it is read again."""
    rig, usd, _, _ = h4_rig()
    settled(rig)
    before = rig.recon._cursor_ms[rig.key]
    usd.fail[read_name] = FAILED
    rig.advance_s(200)
    rig.full()
    assert rig.recon._cursor_ms[rig.key] == before
    usd.fail.clear()
    rig.advance_s(1)
    rig.full()
    assert rig.recon._cursor_ms[rig.key] > before


def test_h4_d2b_a_failed_income_read_keeps_its_segment_window_and_the_fee_explains() -> None:
    """7.5 D5: the income window is one per listing segment; the other segment's complete
    income read never moves it past this segment's failed one. The funding fee inside the
    failed window is read on the healed run and explains the wallet change (adopted, never
    EXCHANGE_INCONSISTENT)."""
    rig, usd, _, _ = h4_rig()
    settled(rig)
    rows = asyncio.run(rig.venue.balances(deadline_ns=rig.clock.monotonic_ns() + NS))
    assert rows.snapshot is not None
    wallet = next(r.wallet_balance for r in rows.snapshot if r.asset == "USDT")
    rig.local.expected_pools = (
        PoolBalance(
            venue=ContractVenue.USD_M,
            asset="USDT",
            wallet_balance=wallet,
            margin_balance=wallet,
            available_balance=wallet,
        ),
    )
    rig.advance_s(30)
    rig.venue.funding(rig.key, "fund-h4-d2", D("0.03"), utc_ns=rig.clock.now_utc_ns())
    rig.advance_s(170)
    usd.fail["income_window"] = FAILED
    usd.fail["balances"] = FAILED
    rig.full()
    usd.fail.clear()
    rig.advance_s(1)
    healed = rig.full()
    assert RiskCode.EXCHANGE_INCONSISTENT not in healed.verdicts.ntc
    assert any(
        v.rule is DriftRule.D5 and v.kind is ReconKind.DRIFT and v.table_row == "RC-O09:explained"
        for v in healed.verdicts.verdicts
    )
    assert RepairKind.ADOPT_BALANCE in {a.kind for a in healed.verdicts.actions}


def test_h4_d2b_a_failed_income_read_alone_leaves_the_fee_unknown_never_inconsistent() -> None:
    """7.3 "UNKNOWN (a read failed: never 'missing')", 7.5 D5: only the income read failed while
    a funding fee moved the wallet. The change is neither explained nor unexplained: D5 UNKNOWN
    (the account held, entries refused), never MISMATCH, no NTC.EXCHANGE_INCONSISTENT and no
    incident from a read failure. The healed read explains it (adopted)."""
    rig, usd, _, _ = h4_rig()
    settled(rig)
    rows = asyncio.run(rig.venue.balances(deadline_ns=rig.clock.monotonic_ns() + NS))
    assert rows.snapshot is not None
    wallet = next(r.wallet_balance for r in rows.snapshot if r.asset == "USDT")
    rig.local.expected_pools = (
        PoolBalance(
            venue=ContractVenue.USD_M,
            asset="USDT",
            wallet_balance=wallet,
            margin_balance=wallet,
            available_balance=wallet,
        ),
    )
    rig.advance_s(30)
    rig.venue.funding(rig.key, "fund-h4-d2b-only", D("0.03"), utc_ns=rig.clock.now_utc_ns())
    rig.advance_s(170)
    usd.fail["income_window"] = FAILED
    result = rig.full()
    d5 = [
        (v.kind, v.table_row, v.incident)
        for v in result.verdicts.verdicts
        if v.rule is DriftRule.D5
    ]
    assert (ReconKind.UNKNOWN, "RC-O09", False) in d5, d5
    assert not any(kind is ReconKind.MISMATCH for kind, _, _ in d5), d5
    assert RiskCode.EXCHANGE_INCONSISTENT not in result.verdicts.ntc
    assert result.verdicts.account_entry_hold
    assert not result.consistent
    assert not rig.recon.entries_allowed()
    assert RepairKind.ADOPT_BALANCE not in {a.kind for a in result.verdicts.actions}
    usd.fail.clear()
    rig.advance_s(1)
    healed = rig.full()
    assert RiskCode.EXCHANGE_INCONSISTENT not in healed.verdicts.ntc
    assert any(
        v.rule is DriftRule.D5 and v.kind is ReconKind.DRIFT and v.table_row == "RC-O09:explained"
        for v in healed.verdicts.verdicts
    )


# --- H4-D3: a gfl / gfd close sbox SENT is adopted and its fill explains D2 --------------------


@pytest.mark.parametrize("guard", [gfl_id(), gfd_id()])
def test_h4_d3_a_guard_close_sbox_sent_is_adopted_and_explains_the_position(guard: str) -> None:
    """AMENDMENT 5 E3: sbox's reduce-only close (gfl or gfd) filled at once, so it is seen only
    in userTrades and allOrders; Recon still asks sbox's write.status about it, and on SENT its
    fill explains D2 (ADOPT_TRADE) with NTC.GUARD_BACKSTOP: no UNKNOWN_POSITION_STATE, no
    EXCHANGE_FAULT input, no HALTED, no N13 sweep."""
    rig, usd, _, sbox = h4_rig()
    settled(rig)
    real = outside_close(rig, D("0.030"))
    usd.rename[real] = (guard, Ownership.OWN)
    sbox.answers[guard] = True
    rig.advance_s(6)
    result = rig.full()
    assert guard in sbox.asked
    assert RiskCode.GUARD_BACKSTOP in result.verdicts.ntc
    assert RiskCode.UNKNOWN_POSITION_STATE not in result.verdicts.ntc
    assert not result.exchange_fault
    assert not result.verdicts.halted
    assert not result.durability_violation
    assert set(d2(result, rig.key)) <= {ReconKind.DRIFT, ReconKind.PENDING}
    assert RepairKind.ADOPT_TRADE in {a.kind for a in result.verdicts.actions}
    assert result.n13_queries == ()


@pytest.mark.parametrize("answer", [False, None])
def test_h4_d3_a_guard_close_sbox_did_not_send_never_explains_the_position(
    answer: bool | None,
) -> None:
    """Only a SENT answer binds a guard id: a NEVER_SENT or UNKNOWN gfl close stays an
    unexplained position change (D2 MISMATCH, UNKNOWN_POSITION_STATE)."""
    rig, usd, _, sbox = h4_rig()
    settled(rig)
    real = outside_close(rig, D("0.030"))
    usd.rename[real] = (gfl_id(), Ownership.OWN)
    sbox.answers[gfl_id()] = answer
    rig.advance_s(6)
    result = rig.full()
    assert RiskCode.GUARD_BACKSTOP not in result.verdicts.ntc
    assert ReconKind.MISMATCH in d2(result, rig.key)
    assert RiskCode.UNKNOWN_POSITION_STATE in result.verdicts.ntc


# --- H4-D4: a delivery settlement is explained, no alarm (D15) --------------------------------


def test_h4_d4_a_delivery_settlement_fill_explains_the_close_with_no_alarm() -> None:
    """7.5 D15: the exchange's settlement_autoclose- fill (EXCHANGE_SETTLEMENT) explains the
    closed position: DELIVERY_SETTLEMENT, no UNKNOWN_POSITION_STATE, no EXCHANGE_FAULT input,
    never HALTED across recon.max_resolve_s."""
    rig, usd, _, _ = h4_rig()
    settled(rig)
    real = outside_close(rig, D("0.030"))
    usd.rename[real] = ("settlement_autoclose-SIM-1", Ownership.EXCHANGE_SETTLEMENT)
    runs = []
    for _ in range(3):
        rig.advance_s(61)
        runs.append(booked(rig, rig.full()))
    first = runs[0]
    assert first.closures == ((rig.local._trade()[0].trade_id, "DELIVERY_SETTLEMENT"),)
    assert RiskCode.UNKNOWN_POSITION_STATE not in first.verdicts.ntc
    assert ReconKind.MISMATCH not in d2(first, rig.key)
    assert RepairKind.ADOPT_TRADE in {a.kind for a in first.verdicts.actions}
    assert not any(run.exchange_fault for run in runs)
    assert not rig.recon.halted


# --- H4-D5: a foreign position on a symbol we neither trade nor hold is recorded only ----------


def test_h4_d5_a_foreign_position_elsewhere_is_recorded_only() -> None:
    """7.5 D3: a foreign position on a symbol we neither trade nor hold is recorded (D3 MATCH):
    the venue stays consistent, entries on our symbol stay allowed, no EXCHANGE_FAULT input,
    never HALTED, and nothing is written for it (N11)."""
    rig, _, coin, _ = h4_rig()
    settled(rig)
    request = sim_order(profile(inverse=True), serial=7, quantity="1")
    placed = asyncio.run(
        rig.coin.submit_order(
            DispatchToken(request.dispatch_key), request, deadline_ns=rig.clock.monotonic_ns() + NS
        )
    )
    assert placed.outcome.data_trustworthy, placed.outcome
    coin.rename[request.client_id] = ("web_FOREIGN_2", Ownership.FOREIGN)
    coin_writes = len(rig.coin.log)
    runs = []
    for _ in range(3):
        rig.advance_s(61)
        runs.append(rig.full())
    first = runs[0]
    assert any(
        v.rule is DriftRule.D3 and v.key == COIN_KEY and v.kind is ReconKind.MATCH
        for v in first.verdicts.verdicts
    )
    assert d2(first, COIN_KEY) == []
    assert RiskCode.UNKNOWN_POSITION_STATE not in first.verdicts.ntc
    assert not any(run.exchange_fault for run in runs)
    assert all(run.consistent for run in runs[1:])
    assert not rig.recon.halted
    assert rig.recon.entries_allowed(rig.key)
    assert len(rig.coin.log) == coin_writes


def test_h4_d5_a_foreign_position_with_its_own_resting_order_elsewhere_is_recorded_only() -> None:
    """7.5 D3 "foreign position or order ... Elsewhere: record only": a foreign position with
    its own foreign resting order on a symbol we neither trade nor hold, the open stores read
    unfiltered on every FULL run (``boot=True``: the boot FULL's unfiltered reads, as a segment
    beyond recon.unfiltered_reads_above_symbols symbols makes them; boot changes nothing else
    in a FULL run): both are recorded (D3 MATCH), nothing is frozen, the venue stays
    consistent, never HALTED across recon.max_resolve_s, entries on our symbol stay allowed and
    nothing is written for them (N11)."""
    rig, _, coin, _ = h4_rig()
    settled(rig)
    filled = sim_order(profile(inverse=True), serial=7, quantity="1")
    resting = sim_order(
        profile(inverse=True), serial=8, quantity="1", price="95.00", tif=TimeInForce.GTC
    )
    for request in (filled, resting):
        placed = asyncio.run(
            rig.coin.submit_order(
                DispatchToken(request.dispatch_key),
                request,
                deadline_ns=rig.clock.monotonic_ns() + NS,
            )
        )
        assert placed.outcome.data_trustworthy, placed.outcome
    coin.rename[filled.client_id] = ("web_FOREIGN_2", Ownership.FOREIGN)
    coin.rename[resting.client_id] = ("web_FOREIGN_3", Ownership.FOREIGN)
    coin_writes = len(rig.coin.log)
    runs = []
    for _ in range(3):
        rig.advance_s(61)
        runs.append(rig.full(boot=True))
    first = runs[0]
    d3 = [(v.kind, v.table_row) for v in first.verdicts.verdicts if v.rule is DriftRule.D3]
    assert (ReconKind.MATCH, "RC-O03") in d3, d3  # the foreign order was read and recorded
    assert (ReconKind.MATCH, "RC-O03:position-elsewhere") in d3, d3
    assert not any(
        v.rule is DriftRule.D3 and v.kind is not ReconKind.MATCH
        for run in runs
        for v in run.verdicts.verdicts
    )
    assert not any(COIN_KEY in run.verdicts.blocked_keys for run in runs)
    assert not any(run.exchange_fault for run in runs)
    assert all(run.consistent for run in runs[1:])
    assert not any(run.verdicts.halted for run in runs)
    assert not rig.recon.halted
    assert rig.recon.entries_allowed(rig.key)
    assert len(rig.coin.log) == coin_writes


# --- H4-D6: a pass that raises judged nothing: entries refused until two agreeing reads -------


@pytest.mark.parametrize("port", ["positions", "sbox"])
def test_h4_d6_a_raising_read_refuses_entries_until_two_agreeing_reads(port: str) -> None:
    """7.3 UNKNOWN, M66: a read port (or sbox's write.status) that raises leaves no judged pass:
    the error reaches the caller, and risk-increasing entries are refused
    (RECONCILIATION_PENDING) until recon.stable_reads_required agreeing FULL reads."""
    rig, usd, _, sbox = h4_rig()
    settled(rig)
    error: type[BaseException]
    if port == "positions":
        usd.raises["positions"] = ConnectionResetError("reset by peer")
        error = ConnectionResetError
    else:
        stop = rig.local._algos()[0].request.client_id
        usd.rename[stop] = (gps_id(), Ownership.OWN)
        sbox.down = ConnectionRefusedError("sbox.sock")
        error = ConnectionRefusedError
    for _ in range(3):
        rig.advance_s(6)
        with pytest.raises(error):
            asyncio.run(rig.recon.full("H4"))
    assert not rig.recon.entries_allowed()
    assert not rig.recon.entries_allowed(rig.key)
    assert rig.recon.entry_code(rig.key) is RiskCode.RECONCILIATION_PENDING
    usd.raises.clear()
    usd.rename.clear()
    sbox.down = None
    rig.advance_s(6)
    assert rig.full().consistent
    assert not rig.recon.entries_allowed(rig.key)
    rig.advance_s(6)
    assert rig.full().consistent
    assert rig.recon.entries_allowed(rig.key)


def test_h4_d6_a_raising_quick_owes_a_full_run_on_the_next_tick() -> None:
    """M66: a QUICK (L-A, L-B, light poll) that raises judged nothing, so it owes a FULL run:
    the next tick runs it at once instead of waiting for the periodic FULL run, and two agreeing
    FULL reads reopen the entries."""
    rig, usd, _, _ = h4_rig()
    settled(rig)
    usd.raises["positions"] = ConnectionResetError("reset by peer")
    rig.advance_s(1)
    with pytest.raises(ConnectionResetError):
        asyncio.run(rig.recon.quick(frozenset({rig.key}), "L-A"))
    assert not rig.recon.entries_allowed(rig.key)
    assert rig.recon.entry_code(rig.key) is RiskCode.RECONCILIATION_PENDING
    usd.raises.clear()
    rig.advance_s(1)
    passes = asyncio.run(rig.recon.tick())
    assert [p.kind for p in passes] == [PassKind.FULL]
    assert passes[0].consistent
    assert not rig.recon.entries_allowed(rig.key)
    rig.advance_s(1)
    assert rig.full().consistent
    assert rig.recon.entries_allowed(rig.key)


# --- H4-D7: a failed userTrades read is UNKNOWN, never an EXCHANGE_FAULT input -----------------


def test_h4_d7_a_failed_user_trades_read_is_unknown_never_an_exchange_fault() -> None:
    """7.3 UNKNOWN / 7.5 D2: our own stop filled and the userTrades read failed: the position
    change can be neither explained nor called unexplained. D2 is UNKNOWN (the symbol frozen),
    never MISMATCH, and no EXCHANGE_FAULT input comes from a failed read."""
    rig, usd, _, _ = h4_rig()
    settled(rig)
    rig.rig.mark("81000.00")  # our own stop fills
    usd.fail["fills_since"] = FAILED
    rig.advance_s(6)
    result = rig.full()
    assert d2(result, rig.key) == [ReconKind.UNKNOWN]
    assert not result.exchange_fault
    assert rig.key in result.verdicts.blocked_keys
    assert not rig.recon.entries_allowed(rig.key)
    usd.fail.clear()
    rig.advance_s(1)
    healed = rig.full()
    assert ReconKind.MISMATCH not in d2(healed, rig.key)
    assert not healed.exchange_fault
