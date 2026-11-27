"""One short DIAG of actual default nonflat recovery debt; no outage/clock edit.

The seed/restart is the original protected default PAPER composition. The
observer sees only the real recovery observation's counts/type names and the
original reservation guard's booleans/normalized ratios from its failure traceback. It
does not construct an observation, change a product call, clear debt or catch
the original refusal as success. No gap-replay/phase acceptance is claimed.
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections import Counter
from fractions import Fraction
from typing import TYPE_CHECKING

import pytest

from tests.integration.service import test_p5_recorded_outage_recovery as outage
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.service import test_default_paper_full_path as default
from tests.unit.service import test_native_paper_inputs as inputs
from tests.unit.service import test_native_paper_order_records as actors
from trader.execution.protection import Cover
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_recovery
from trader_domain.clock import SystemClock
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.exec_machine import TradeRecord
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationItem, ReservationPhase

if TYPE_CHECKING:
    from decimal import Decimal
    from pathlib import Path

    from tests.unit.service.test_native_paper_initial_state import InitialInputs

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


def test_actual_default_nonflat_restart_reports_original_recovery_debts(  # noqa: PLR0915 -- One original seed, physical reopen and retained-money witness.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    """Same physical seed/restart, with no minute sleep and unchanged FJW waits."""
    rows: list[dict[str, object]] = []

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
    except Exception as error:
        rows.extend(_actual_recovery_counts(error))
        error.add_note("P5-NONFLAT-RECOVERY-DEBT " + json.dumps(rows, sort_keys=True))
        raise
    finally:
        with capfd.disabled():
            print("P5-NONFLAT-RECOVERY-DEBT " + json.dumps(rows, sort_keys=True))  # noqa: T201 -- Bounded counts/guard booleans/ratios only; no IDs, payloads or provider output.
