"""One short DIAG of actual default nonflat recovery debt; no outage/clock edit.

The seed/restart is the original protected default PAPER composition. The
observer sees only the real recovery observation's counts and type names. It
does not construct an observation, change a product call, clear debt or catch
the original refusal as success. No gap-replay/phase acceptance is claimed.
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections import Counter
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest

from tests.integration.service import test_p5_recorded_outage_recovery as outage
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.service import test_default_paper_full_path as default
from tests.unit.service import test_native_paper_inputs as inputs
from tests.unit.service import test_native_paper_order_records as actors
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_recovery
from trader_domain.clock import SystemClock
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from types import CodeType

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


@contextmanager
def _actual_recovery_counts() -> Iterator[list[dict[str, object]]]:
    """Observe the original producer's immutable argument, without replacing it."""
    original = paper_recovery._require_closed_obligations
    code = original.__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, value in enumerate(before) if value is None)
    rows: list[dict[str, object]] = []

    def entered(actual: CodeType, _offset: int) -> None:
        # Observer errors are metadata; they cannot replace the product result.
        try:
            if len(rows) >= 8:
                if not rows or rows[-1].get("grade") != "OVERFLOW":
                    rows.append({"grade": "OVERFLOW"})
                return
            frame = sys._getframe(1)
            if actual is not code or frame.f_code is not code:
                rows.append({"grade": "WRONG_OBSERVER_FRAME"})
                return
            observed = frame.f_locals.get("observed")
            if type(observed) is not paper_recovery.NativePaperRecoveryObservation:
                rows.append({"grade": "UNEXPECTED_ARGUMENT_TYPE", "type": type(observed).__name__})
                return
            rows.append(
                {
                    "grade": "ACTUAL_SOURCE_OBSERVATION_COUNTS_ONLY",
                    "pending_effects": _counts(observed.pending_effects),
                    "unresolved_dispatches": _counts(observed.unresolved_dispatches),
                    "cash_holds": _counts(observed.cash_holds),
                }
            )
        except BaseException as error:  # noqa: BLE001 -- Observer failure never substitutes for original recovery.
            rows.append({"grade": "OBSERVER_ERROR", "type": type(error).__name__})

    monitor.use_tool_id(tool, "p5-actual-nonflat-recovery-debt")
    callback = monitor.register_callback(tool, monitor.events.PY_START, entered)
    local = monitor.get_local_events(tool, code)
    monitor.set_local_events(tool, code, monitor.events.PY_START)
    try:
        yield rows
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_START, callback)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


def test_actual_default_nonflat_restart_reports_original_recovery_debts(  # noqa: PLR0915 -- One original seed, physical reopen and retained-money witness.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    """Same physical seed/restart, with no minute sleep and unchanged FJW waits."""
    rows: list[dict[str, object]] = []

    async def scenario() -> None:  # noqa: PLR0915 -- Keep native owner and both original Store lifetimes together.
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
                                with (
                                    default._startup_primary_peer(
                                        restart, restart_initial, exchange=exchange
                                    ),
                                    _actual_recovery_counts() as observed,
                                ):
                                    try:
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
                                        rows.extend(observed)
                    finally:
                        await asyncio.to_thread(reopened.close)

    try:
        asyncio.run(scenario())
    except Exception as error:
        error.add_note("P5-NONFLAT-RECOVERY-DEBT " + json.dumps(rows, sort_keys=True))
        raise
    finally:
        with capfd.disabled():
            print("P5-NONFLAT-RECOVERY-DEBT " + json.dumps(rows, sort_keys=True))  # noqa: T201 -- Bounded counts/types only, no IDs, payloads, locals or provider output.
