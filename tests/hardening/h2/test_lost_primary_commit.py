"""P5S-06: retained PRIMARY lost-flush cases on the existing SIM boot/recon policy rig.

The caller asks the actual RecoverySequence before dispatch; no test Fence or
constant refusal replaces it. The known-positive synthetic admission remains
the E11/E12 fixture, not native Risk, NativeRuntimeInputs, LIVE or OS authority.
The journal is the existing lying-flush model, not a claim of physical SQL loss.
The filled/no-stop case is deferred by P5S06-LOST-PRIMARY-SI9-AUTO-RECOVERY-20261127
and remains a measured RED/GO LIVE blocker in the P6 handover. Every retained case
keeps its one surviving venue and permits reuse of CLOSED client ids
at VenueCore construction. Protective/flattening writes are distinct from the
one risk-increasing PRIMARY POST whose duplication this witness forbids.
"""

import asyncio

import pytest

from tests.unit.execution.e11_support import sim_entry
from tests.unit.execution.e12_support import TRADE_ID
from tests.unit.recon.e13_support import ReconRig, not_match, recon_rig
from tests.unit.recon.test_recovery import boot
from trader.execution.engine import ExecStatus
from trader.execution.protection import ProtectionError
from trader.recon.recovery import StartState, StartStep
from trader_domain.exchange_models import WorkingType
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.recon_model import DriftRule, ReconKind
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId, venue_of

NS = 1_000_000_000
SCOPE = RiskBook("SIMULATION"), VenueId.BINANCE


def _primary_posts(rig: ReconRig) -> int:
    """Count attempts, including refused duplicates and different client ids."""
    return sum(
        call.operation == "submit_order"
        and isinstance(call.dispatch_key, DispatchKey)
        and call.dispatch_key.purpose is DispatchPurpose.PRIMARY
        for call in rig.venue.log
    )


def _primary_exposures(rig: ReconRig) -> int:
    return sum(
        call.operation == "submit_order"
        and isinstance(call.dispatch_key, DispatchKey)
        and call.dispatch_key.purpose is DispatchPurpose.PRIMARY
        and call.executed
        for call in rig.venue.log
    )


@pytest.fixture(scope="module")
def _flat_ready_control() -> None:
    """The same policy can finish a flat boot and actually dispatch an entry."""
    rig = recon_rig(protect=False, restart=True, closed_client_id_reusable=True, entry_seed="flat")
    assert rig.venue.settings.closed_client_id_reusable is True
    assert rig.venue.cores[rig.key].closed_client_id_reusable is True
    assert _primary_posts(rig) == 0
    assert rig.rig.position().signed_quantity == 0
    sequence = boot(rig).sequence()
    report = asyncio.run(sequence.run())
    assert report.state is StartState.RUNNING, (report.reasons, not_match(rig.recon.last))
    intent, _approved, _answer = sim_entry(0)
    assert sequence.entry_refusal(intent.book, venue_of(intent.venue)) is None
    result = rig.rig.sim.submit(rig.rig.engine, intent)
    assert result.status in {ExecStatus.RECORDED, ExecStatus.UNKNOWN_OUTCOME}, result
    assert _primary_posts(rig) == _primary_exposures(rig) == 1
    assert rig.rig.position().signed_quantity > 0


def _lose_primary(rig: ReconRig, intent_id: str) -> None:
    """The approved H2 lying-flush exception: remove every PRIMARY row/state."""
    journal = rig.rig.sink.journal
    lost = [
        key
        for key in journal.records
        if key.intent_id == intent_id and key.purpose is DispatchPurpose.PRIMARY
    ]
    assert lost
    for key in lost:
        original = journal.records.pop(key)
        assert original.client_id == rig.rig.binding.trade.entry_client_id
        assert journal.states.pop(key) in {"SENT", "OUTCOME"}
    assert not any(key.purpose is DispatchPurpose.PRIMARY for key in journal.records)
    # These projections represented the lost PRIMARY data. No old in-memory
    # binding may masquerade as a newly recovered order, fill or position.
    rig.local.forget_entry = rig.local.absent_entry = True
    rig.local.positions.clear()
    local = rig.local.local_state()
    assert local.orders == ()
    assert local.trades == ()
    assert not local.fill_ids
    assert not local.intent_exposures


def _covered_or_flat(rig: ReconRig, *, new_verification: bool) -> None:
    position = rig.rig.position()
    quantity = abs(position.signed_quantity)
    if quantity == 0:
        return
    client_ids = {saved.client_id for saved in rig.local.saved_algos}
    try:
        cover = rig.rig.desk.cover(TRADE_ID)
    except ProtectionError as error:
        if new_verification:
            raise AssertionError(
                "P5S06_OWN_FILLED_POSITION_LEFT_UNPROTECTED",
                str(quantity),
                not_match(rig.recon.last),
                rig.writes(),
            ) from error
    else:
        assert cover.trade.protection_verified_mono_ns is not None
        assert cover.trade.open_quantity >= quantity
        assert cover.algo is not None
        client_ids = {cover.algo.client_id}
    result = asyncio.run(
        rig.venue.working_algos(rig.key, deadline_ns=rig.clock.monotonic_ns() + NS)
    )
    assert result.snapshot is not None
    (actual,) = (row for row in result.snapshot if row.client_id in client_ids)
    assert actual.trigger_price == rig.rig.binding.trade.stop.trigger_price
    assert actual.working_type is WorkingType.MARK_PRICE
    assert actual.side is not rig.rig.binding.trade.entry_side
    assert actual.close_position or (actual.quantity is not None and actual.quantity >= quantity)


@pytest.mark.parametrize("case", ["filled-stop", "filled-no-stop", "resting"])
@pytest.mark.usefixtures("_flat_ready_control")
def test_p5s06_lost_primary_boot_never_reposts_or_abandons_own_exposure(case: str) -> None:  # noqa: PLR0915 -- One restart witness retains all three safety oracles.
    protected = case == "filled-stop"
    rig = recon_rig(
        protect=protected,
        restart=True,
        closed_client_id_reusable=True,
        entry_seed="resting" if case == "resting" else "filled",
    )
    venue = rig.venue
    assert venue.settings.closed_client_id_reusable is True
    assert venue.cores[rig.key].closed_client_id_reusable is True
    assert _primary_posts(rig) == _primary_exposures(rig) == 1
    before = rig.rig.position().signed_quantity
    if case == "resting":
        assert before == 0
    else:
        assert before > 0
    original, _approved, _answer = sim_entry(0, resting=case == "resting")
    fresh, _new_approval, _new_answer = sim_entry(937_001)
    assert original.intent_id == rig.rig.binding.intent_id != fresh.intent_id
    retained = rig.rig.sink.journal.record(
        DispatchKey(original.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    )
    assert retained is not None
    queried = asyncio.run(
        venue.order_by_client_id(
            rig.key,
            rig.rig.binding.trade.entry_client_id,
            deadline_ns=rig.clock.monotonic_ns() + NS,
        )
    )
    assert queried.outcome.data_trustworthy
    assert queried.snapshot is not None
    assert queried.snapshot.quantity == retained.quantity
    if case == "resting":
        assert queried.snapshot.status.value == "NEW"
        assert queried.snapshot.executed_quantity == 0
    else:
        assert queried.snapshot.status.value == "FILLED"
        assert queried.snapshot.executed_quantity == retained.quantity
    working = asyncio.run(venue.working_algos(rig.key, deadline_ns=rig.clock.monotonic_ns() + NS))
    assert working.snapshot is not None
    assert bool(working.snapshot) is protected
    _lose_primary(rig, original.intent_id)
    sequence = boot(rig).sequence()
    for intent in (original, fresh):
        assert sequence.entry_refusal(intent.book, venue_of(intent.venue)) is (
            RiskCode("RISK.STATE_NOT_RESTORED")
        )
    assert _primary_posts(rig) == 1
    report = asyncio.run(sequence.run())
    assert rig.venue is venue
    outcomes = {step.step: step.outcome for step in report.steps}
    assert outcomes[StartStep.S0] == "READY"
    assert outcomes[StartStep.S1] == outcomes[StartStep.S2] == "OK"
    assert not report.clock_skew
    result = report.passes[SCOPE]
    assert _primary_posts(rig) == 1
    codes = {
        intent.intent_id: sequence.entry_refusal(intent.book, venue_of(intent.venue))
        for intent in (original, fresh)
    }
    assert codes[original.intent_id] is codes[fresh.intent_id]
    if case == "resting":
        assert rig.local.surviving_intents() == ()
        assert rig.key in rig.recon.n13_pending
        assert rig.recon.entry_code(rig.key) is RiskCode("NTC.SYMBOL_FROZEN")
    try:
        # A retained stop is verified from the venue; the resting case stays flat.
        _covered_or_flat(rig, new_verification=not protected)
    except AssertionError as error:
        error.add_note(f"P5S06 case={case}; actual entry policy={codes}")
        raise
    code = codes[original.intent_id]
    if code is not None:
        assert code in {
            RiskCode("RISK.STATE_NOT_RESTORED"),
            RiskCode("NTC.RECONCILIATION_PENDING"),
            RiskCode("NTC.RECONCILIATION_FAILED"),
            RiskCode("NTC.SYMBOL_FROZEN"),
        }
        assert any(
            verdict.rule in {DriftRule.D2, DriftRule.D14} and verdict.kind is not ReconKind.MATCH
            for verdict in result.verdicts.verdicts
        ), (code, not_match(result), report.reasons)
    else:
        # The producer itself allowed this exact retry. Neither a constant
        # refusal nor a venue's closed-client-id cache can satisfy the oracle.
        rig.rig.sim.submit(rig.rig.engine, original)
    assert _primary_posts(rig) == 1, (case, codes, rig.writes(), not_match(result))
    assert _primary_exposures(rig) == 1
    assert abs(rig.rig.position().signed_quantity) <= abs(before)
    _covered_or_flat(rig, new_verification=not protected)
