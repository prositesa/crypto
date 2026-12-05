"""One short DIAG of actual default nonflat recovery debt; no outage/clock edit.

The seed/restart is the original protected default PAPER composition. The
observer sees only the real recovery observation's counts/type names and the
original reservation guard's booleans/normalized ratios from its failure traceback. It
does not clear debt or catch an original refusal as success. After the actual
nonflat census succeeds, isolated DATA regressions verify retained-history
selection without publishing their altered inputs. No gap-replay/phase
acceptance is claimed.
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections import Counter
from dataclasses import replace
from fractions import Fraction
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter

from tests.integration.service import test_p5_recorded_outage_recovery as outage
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.service import test_default_paper_full_path as default
from tests.unit.service import test_native_paper_inputs as inputs
from tests.unit.service import test_native_paper_order_records as actors
from trader.execution.protection import Cover
from trader.risk.memory_store import CashHoldView
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_recovery
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import SystemClock
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.exec_machine import TradeRecord
from trader_domain.risk_inputs import NativePaperSourceV2
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationItem,
    ReservationLedger,
    ReservationPhase,
    ReservationSpec,
    mark_dispatched,
    mark_unknown,
    reservation_views,
    reserve,
)

if TYPE_CHECKING:
    from decimal import Decimal
    from pathlib import Path

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader_domain.paper_financial import PaperNativeProjection

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux product DIAG only")


def _counts(value: object) -> dict[str, object]:
    if type(value) is not tuple:
        return {"container_type": type(value).__name__, "count": None, "item_types": {}}
    return {
        "container_type": "tuple",
        "count": len(value),
        "item_types": dict(sorted(Counter(type(item).__name__ for item in value).items())),
    }


def _normalized_ratio(
    value: Fraction | Decimal | None, reference: Fraction | Decimal | None
) -> str | None:
    if value is None or reference is None or reference == 0:
        return None
    return str(Fraction(value) / Fraction(reference))


def _filled_reservation_guard_values(
    retained: object, trade: object, cover: object
) -> dict[str, object]:
    """Readonly metadata at the original rejection; never an acceptance oracle."""
    names = (
        "single_retained",
        "phase_terminal_pending",
        "unfilled_zero",
        "known_filled_equals_trade",
        "retained_equals_trade",
        "binding_present",
        "binding_client_in_trade_entries",
        "venue_matches",
        "instrument_matches",
        "direction_matches_entry_side",
        "stop_equals_cover_trigger",
    )
    predicates: dict[str, bool | None] = dict.fromkeys(names)
    predicates["single_retained"] = isinstance(retained, tuple) and len(retained) == 1
    item = retained[0] if isinstance(retained, tuple) and retained else None
    metadata = {
        "retained": _counts(retained),
        "trade_type": type(trade).__name__,
        "cover_type": type(cover).__name__,
        "original_index0_present": item is not None,
    }
    if (
        not isinstance(item, ReservationItem)
        or not isinstance(trade, TradeRecord)
        or not isinstance(cover, Cover)
    ):
        return {
            "predicates": predicates,
            "phase": None,
            "ratios": {},
            "grade": "ACTUAL_RETAINED_CARDINALITY_REFUSAL"
            if isinstance(retained, tuple) and not retained
            else "ACTUAL_GUARD_LOCAL_TYPE_UNAVAILABLE",
            "locals_metadata": metadata,
        }
    filled = Fraction(trade.filled_quantity)
    binding = item.binding
    predicates.update(
        phase_terminal_pending=item.phase is ReservationPhase.TERMINAL_PENDING_RECONCILIATION,
        unfilled_zero=item.unfilled_units == 0,
        known_filled_equals_trade=item.known_filled_units == filled,
        retained_equals_trade=item.retained_units == filled,
        binding_present=binding is not None,
        binding_client_in_trade_entries=None
        if binding is None
        else binding.client_order_id in trade.entry_client_ids,
        venue_matches=item.spec.scope.venue is trade.scope.venue_id,
        instrument_matches=item.spec.original.key == trade.key,
        direction_matches_entry_side=item.spec.original.direction
        is (PositionDirection.LONG if trade.entry_side is Side.BUY else PositionDirection.SHORT),
        stop_equals_cover_trigger=item.spec.original.stop_price
        == cover.binding.trade.stop.trigger_price,
    )
    return {
        "grade": "ACTUAL_FILLED_RESERVATION_GUARD_REFUSAL",
        "locals_metadata": metadata,
        "predicates": predicates,
        "phase": item.phase.value,
        "ratios": {
            "known_filled_to_trade": _normalized_ratio(item.known_filled_units, filled),
            "retained_to_trade": _normalized_ratio(item.retained_units, filled),
            "unfilled_to_trade": _normalized_ratio(item.unfilled_units, filled),
            "original_quantity_to_trade": _normalized_ratio(
                Fraction(item.spec.original.quantity), filled
            ),
            "original_stop_to_cover_trigger": _normalized_ratio(
                item.spec.original.stop_price, cover.binding.trade.stop.trigger_price
            ),
        },
    }


def _actual_recovery_counts(error: BaseException) -> list[dict[str, object]]:
    """Inspect the original failed frame after unwinding; perform no monitoring.

    No producer/guard is replaced or called again. The traceback already owns
    the exact observation and locals the original rejection used.
    """
    rows: list[dict[str, object]] = []
    try:
        if not isinstance(
            error, paper_recovery.NativePaperRecoveryUnavailableError
        ) or error.args != ("PAPER_RECOVERY_ORIGINAL_FILLED_RESERVATION_REQUIRED",):
            return [
                {"grade": "ORIGINAL_RESERVATION_GUARD_NOT_REACHED", "type": type(error).__name__}
            ]
        code = paper_recovery._nonflat_primary_join.__code__
        trace = error.__traceback__
        while trace is not None:
            if trace.tb_frame.f_code is code:
                values = trace.tb_frame.f_locals
                observed: object = values.get("observed")
                if isinstance(observed, paper_recovery.NativePaperRecoveryObservation):
                    rows.append(
                        {
                            "grade": "ACTUAL_SOURCE_OBSERVATION_COUNTS_ONLY",
                            "pending_effects": _counts(observed.pending_effects),
                            "unresolved_dispatches": _counts(observed.unresolved_dispatches),
                            "cash_holds": _counts(observed.cash_holds),
                        }
                    )
                rows.append(
                    {
                        "grade": "ORIGINAL_GUARD_TRACEBACK_LOCALS",
                        "present": {
                            name: name in values
                            for name in ("observed", "retained", "trade", "cover")
                        },
                    }
                )
                rows.append(
                    _filled_reservation_guard_values(
                        values.get("retained"), values.get("trade"), values.get("cover")
                    )
                )
                return rows
            trace = trace.tb_next
        rows.append({"grade": "ORIGINAL_GUARD_TRACEBACK_NOT_FOUND"})
    except BaseException as observer_error:  # noqa: BLE001 -- Metadata cannot replace the original exception.
        rows.append({"grade": "GUARD_OBSERVER_ERROR", "type": type(observer_error).__name__})
    return rows


def _reservation_history_controls(
    observed: paper_recovery.NativePaperRecoveryObservation,
) -> tuple[str, ...]:
    """Exercise only DATA joins after the original complete census succeeded.

    Every original native fill, PRIMARY, protection and cash requirement is kept.
    Domain transitions add refusal DATA; none is sent, committed or published.
    """
    source = observed.history.risk
    assert source is not None
    ledger = source.reservation_ledger
    before = source.model_dump_json()
    covers = paper_recovery._nonflat_covers(observed)
    assert len(covers) == 1
    intent = covers[0].binding.intent_id
    current = tuple(
        item
        for item in ledger.items
        if item.spec.original.intent_id == intent and item.retained_units > 0
    )
    retired = tuple(
        item
        for item in ledger.items
        if item.spec.original.intent_id == intent and item.phase is ReservationPhase.EXPIRED
    )
    assert len(current) == 1
    assert retired
    filled = current[0]
    binding = filled.binding
    assert binding is not None
    assert filled.phase is ReservationPhase.TERMINAL_PENDING_RECONCILIATION
    assert all(item.retained_units == 0 and item.binding is None for item in retired)

    def data_observation(
        changed: ReservationLedger,
    ) -> paper_recovery.NativePaperRecoveryObservation:
        # Run the normal closed codec/prefix validation on these test-only DATA.
        raw = canonical_bytes(loads_strict(TypeAdapter(ReservationLedger).dump_json(changed)))
        changed_source = NativePaperSourceV2.model_validate(
            {**source.model_dump(), "risk_ledger_json": raw.decode("ascii")}, strict=True
        )
        return replace(observed, history=replace(observed.history, risk=changed_source))

    # Physical history order cannot decide which reservation covers the fill.
    reversed_history = replace(
        ledger, revision=ledger.revision + 1, items=tuple(reversed(ledger.items))
    )
    assert reservation_views(reversed_history) == reservation_views(ledger)
    paper_recovery._nonflat_primary_join(data_observation(reversed_history), covers)

    extra = reserve(
        ledger,
        ReservationSpec(
            filled.spec.original.model_copy(
                update={"reservation_id": "P5-RECOVERY-EXTRA-RETAINED"}
            ),
            filled.spec.scope,
        ),
    ).ledger
    expired = retired[0]
    late_binding = OrderBinding(
        expired.spec.original.book,
        expired.spec.original.key,
        expired.spec.original.trade_ref,
        binding.client_order_id,
    )
    revived = mark_dispatched(
        ledger,
        expired.spec.original.reservation_id,
        ReservationEvent(
            ReservationEventKind.DISPATCH,
            "P5-RECOVERY-LATE-DISPATCH",
            late_binding,
            None,
            "a" * 64,
        ),
    ).ledger
    assert any(
        item.spec.original.reservation_id == expired.spec.original.reservation_id
        and item.phase is ReservationPhase.UNKNOWN
        and item.retained_units > 0
        for item in revived.items
    )
    unknown = mark_unknown(
        ledger,
        filled.spec.original.reservation_id,
        ReservationEvent(
            ReservationEventKind.UNKNOWN,
            "P5-RECOVERY-UNKNOWN-AFTER-TERMINAL",
            binding,
            None,
            "b" * 64,
        ),
    ).ledger
    for changed in (extra, revived, unknown):
        with pytest.raises(paper_recovery.NativePaperRecoveryUnavailableError) as refusal_1:
            paper_recovery._nonflat_primary_join(data_observation(changed), covers)
        assert refusal_1.value.args == ("PAPER_RECOVERY_ORIGINAL_FILLED_RESERVATION_REQUIRED",)
    assert source.model_dump_json() == before
    assert source.reservation_ledger == ledger
    return (
        "original_complete_nonflat_census",
        "history_order_independent",
        "extra_retained_refused",
        "revived_expired_unknown_refused",
        "unknown_current_refused",
        "original_source_unchanged",
    )


def _cash_join_controls(
    observed: paper_recovery.NativePaperRecoveryObservation,
    projection: PaperNativeProjection,
) -> tuple[str, ...]:
    """Reject missing or economically mismatched hold DATA after real census.

    Keep the actual current reservation, native exposure and independently
    reconstructed cash requirement. No altered summary is installed or charged.
    """
    holds, requirements = observed.cash_holds, observed.cash_requirements
    assert len(holds) == 1
    hold = holds[0]
    assert isinstance(hold, CashHoldView)
    source = observed.history.risk
    assert source is not None
    original_source = source.model_dump_json()
    original_amount, original_pool = hold.native_amount, hold.paying_pool

    # Both altered values satisfy the real constructors' value contracts;
    # refusal must come from the original financial join, not a type fence.
    different_amount = hold.native_amount * 2
    assert different_amount.is_finite()
    assert different_amount > 0
    assert different_amount != hold.native_amount
    different_pool = replace(
        hold.paying_pool, asset="USDC" if hold.paying_pool.asset != "USDC" else "USDT"
    )
    different_holds = (
        ("missing_retained_hold", ()),
        ("mismatched_positive_amount", (replace(hold, native_amount=different_amount),)),
        ("mismatched_valid_paying_pool", (replace(hold, paying_pool=different_pool),)),
    )
    covers = paper_recovery._nonflat_covers(observed)
    accepted: list[str] = []
    for name, changed in different_holds:
        try:
            paper_recovery._nonflat_cash_join(
                replace(observed, cash_holds=changed), projection, covers
            )
        except paper_recovery.NativePaperRecoveryHeldError as error:
            assert error.args == ("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED",), (  # noqa: PT017 -- Collect all three returned money faults before failing the mutant.
                name,
                error.args,
            )
        else:
            accepted.append(name)
    assert observed.cash_holds is holds
    assert observed.cash_requirements is requirements
    assert observed.cash_holds[0] is hold
    assert hold.native_amount == original_amount
    assert hold.paying_pool == original_pool
    assert source.model_dump_json() == original_source
    # One guard mutant must actually reach all three invalid financial inputs;
    # report the real accepted calls only after checking original cash custody.
    assert not accepted, ("PAPER_RECOVERY_CASH_JOIN_ACCEPTED_INVALID_HOLDS", tuple(accepted))
    return (
        "missing_retained_cash_hold_refused",
        "mismatched_positive_cash_amount_refused",
        "mismatched_valid_paying_pool_refused",
        "original_cash_source_unchanged",
    )


def test_actual_default_nonflat_restart_reports_original_recovery_debts(  # noqa: PLR0915 -- One original seed, physical reopen and retained-money witness.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    """Same physical seed/restart, with no minute sleep and unchanged FJW waits."""
    rows: list[dict[str, object]] = []
    history_checks: tuple[str, ...] = ()
    original_census = paper_recovery._joined_nonflat_census

    def observed_census(
        observed: paper_recovery.NativePaperRecoveryObservation,
        projection: PaperNativeProjection,
    ) -> None:
        nonlocal history_checks
        # The actual original whole census must pass first. Its exception and
        # result are unchanged; controls never enter the owner/FULL path.
        original_census(observed, projection)
        if not history_checks:
            history_checks = _reservation_history_controls(observed) + _cash_join_controls(
                observed, projection
            )

    monkeypatch.setattr(paper_recovery, "_joined_nonflat_census", observed_census)

    async def scenario() -> None:
        async with asyncio.timeout(4 * FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            with loopback_rig() as rig, peer.LoopbackStreams() as streams:
                assert type(rig.clock) is SystemClock
                peer.serve_rest(rig)
                async with inputs._offloop_actual_core(tmp_path, rig.clock) as (
                    settings,
                    store,
                    _core,
                ):
                    initial: InitialInputs = (rig, streams, settings, store)
                    exchange = actors._declared_native_exchange(rig.futures.server_time_ms())
                    with (
                        default._one_listed_contract(rig),
                        outage._external_crossing(monkeypatch) as controlled,
                    ):
                        async with default._default_runtime(initial, monkeypatch) as (owner, _):
                            with default._startup_primary_peer(owner, initial, exchange=exchange):
                                runtime = await owner.start_paper()
                                assert runtime is not None
                                service = owner.paper_service_for_admin()
                                assert service is not None
                                paper = await outage._seed_protected_position(
                                    owner, service, controlled, rig.clock
                                )
                                original_book = runtime.require_started_repository().read(
                                    RiskBook.PAPER
                                )
                                assert original_book is not None
                                assert original_book.cash_holds
                                assert any(
                                    item.retained_units > 0 for item in original_book.ledger.items
                                )
                                await owner.quiesce_tool_books()
                                saved = await paper.native_flat_history()
                                assert saved.risk is not None
                                assert saved.risk.reservation_ledger == original_book.ledger
                    assert saved.financial is not None
                    assert all(row is not None for row in saved.latest)
                    await asyncio.to_thread(store.close)
                    reopened = ExecutionStoreRuntime(
                        rig.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                    )
                    try:
                        await asyncio.to_thread(
                            reopened.open_writer,
                            core_database_settings(
                                settings.bootstrap.data_path(),
                                busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                            ),
                            wait_for_dead_holder=True,
                        )
                        restart_initial: InitialInputs = (rig, streams, settings, reopened)
                        with default._one_listed_contract(rig):
                            async with default._default_runtime(restart_initial, monkeypatch) as (
                                restart,
                                _,
                            ):
                                with default._startup_primary_peer(
                                    restart, restart_initial, exchange=exchange
                                ):
                                    restored = await restart.start_paper()
                                    assert restored is not None
                                    recovered_book = restored.require_started_repository().read(
                                        RiskBook.PAPER
                                    )
                                    assert recovered_book is not None
                                    assert recovered_book.cash_holds == original_book.cash_holds
                                    assert recovered_book.ledger == original_book.ledger
                                    actual_paper = restored._paper
                                    assert actual_paper is not None
                                    recovered = await actual_paper.native_flat_history()
                                    assert recovered.financial is not None
                                    assert all(
                                        latest is not None
                                        and any(
                                            engine.quantity != 0
                                            for engine in latest.transition.state.engines
                                        )
                                        for latest in recovered.latest
                                    )
                    finally:
                        await asyncio.to_thread(reopened.close)

    try:
        asyncio.run(scenario())
        assert history_checks == (
            "original_complete_nonflat_census",
            "history_order_independent",
            "extra_retained_refused",
            "revived_expired_unknown_refused",
            "unknown_current_refused",
            "original_source_unchanged",
            "missing_retained_cash_hold_refused",
            "mismatched_positive_cash_amount_refused",
            "mismatched_valid_paying_pool_refused",
            "original_cash_source_unchanged",
        )
        rows.append({"grade": "ACTUAL_RESERVATION_HISTORY_REGRESSIONS", "checks": history_checks})
    except Exception as error:
        rows.extend(_actual_recovery_counts(error))
        error.add_note("P5-NONFLAT-RECOVERY-DEBT " + json.dumps(rows, sort_keys=True))
        raise
    finally:
        with capfd.disabled():
            print("P5-NONFLAT-RECOVERY-DEBT " + json.dumps(rows, sort_keys=True))  # noqa: T201 -- Bounded counts/guard booleans/ratios only; no IDs, payloads or provider output.
