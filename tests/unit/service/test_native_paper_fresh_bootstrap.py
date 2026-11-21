"""Actual retained native flat startup: genuine GR1 before original Risk.

The public source uses real HTTPX2/WebSocket/SystemClock and original producer
custody. Peer frame values are explicitly synthetic. This proves neither ENTRY,
S9 nor a completed phase. Original profile refusal remains recorded, not a pass.
"""

import asyncio
import json
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from types import CodeType, FunctionType
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.fake_exchange import Recorded, Reply
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as exchange_peer
from tests.unit.marketdata.support import run_async
from tests.unit.paper import profile
from tests.unit.paper.test_native_flat_pool import flat_policy
from tests.unit.service.test_native_paper_financial_source import (
    actual_core,
    actual_unstarted_public_source,
)
from tests.unit.service.test_paper_runtime import _started
from tests.unit.store.test_native_paper_flat_root import TrapSource
from trader.adapters.paper.venue import PaperVenue
from trader.admin.ctl.clock_service import BinanceNativeClockParts
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring, production_market_config
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.risk.inputs import OwnedInstruments
from trader.risk.market_source import _compact_fences
from trader.risk.native_paper import NativePaperRiskRepository
from trader.risk.paper_config import NativePaperConfigurationOwner, PaperConfigurationUnavailable
from trader.store.audit_db import AuditLog
from trader.store.migrate import paper_database_settings
from trader.store.repos.base import RepositoryError
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_financial import PaperFinancialRepository
from trader.store.repos.paper_risk import (
    NativePaperPrimaryReadDeadlineError,
    PaperRiskRepository,
)
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_financial_source as owned_financial
from trader.sys.service import paper_funding as owned_funding
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialSource,
    load_native_flat_financial_source,
)
from trader.sys.service.paper_funding import NativePaperFunding, PaperFundingUnavailableError
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain import paper_financial as financial_codec
from trader_domain import paper_ports as transition_codec
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_source import _SourceFamily
from trader_domain.paper_config import PaperConfigAvailability
from trader_domain.paper_ports import PaperSaved
from trader_domain.risk_inputs import InstrumentRiskListing, InstrumentRiskSpec
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import StateStatus
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from types import FrameType

    from trader.store.connection import WriterConnection
    from trader_domain.market_models import SymbolSnapshot


def test_actual_retained_once_open_rejects_unissued_source_and_creates_no_gr1(
    tmp_path: Path,
) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, _core):
        store.open_paper(
            paper_database_settings(
                Path(settings.bootstrap.paths.data_dir),
                busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
        )
        paper = store._paper
        assert paper is not None
        before = paper.call(
            lambda writer: AuditLog(writer, clock).verify(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        supplied = TrapSource()

        async def scenario() -> None:
            async with actual_unstarted_public_source(clock) as source:
                bundle = source._bundle
                # Original unbound native clock parts, same actual hardware
                # Clock/transport/shared quotas. No sample or second clock root.
                parts = BinanceNativeClockParts(
                    settings=bundle._settings,
                    transport=bundle._transport,
                    clock=clock,
                    budgets=bundle._budgets,
                )
                runtime = NativePaperRuntime(
                    settings,
                    store,
                    parts.clock_config,
                    financial_policy=flat_policy((profile(),)),
                    financial_source=supplied,
                )
                try:
                    with pytest.raises(
                        RepositoryError, match=r"^PAPER_NATIVE_FLAT_CLOSED_SOURCE_REQUIRED$"
                    ):
                        await _started(runtime)
                    assert runtime.repository is None
                    assert runtime._startup_result is None
                    assert runtime._paper is None
                    assert runtime._job.physical_reaped
                    assert store._paper_repository_claimed
                    with pytest.raises(ValueError, match=r"^PAPER_REPOSITORY_ALREADY_CONSTRUCTED$"):
                        # This is deliberately an off-loop genuine public call.
                        await asyncio.to_thread(store.open_paper_repository)
                finally:
                    with pytest.raises(
                        RepositoryError, match=r"^PAPER_NATIVE_FLAT_CLOSED_SOURCE_REQUIRED$"
                    ):
                        await runtime.close()

        run_async(scenario())
        assert supplied.calls == 0
        assert paper.call(
            lambda writer: (
                AuditLog(writer, clock).verify(),
                writer.query("SELECT COUNT(*) FROM event_outbox"),
                writer.query("SELECT COUNT(*) FROM paper_order"),
                writer.query("SELECT COUNT(*) FROM paper_fill"),
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == (before, [(0,)], [(0,)], [(0,)])


BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")


FUNCTIONAL_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


@contextmanager
def original_gr1_order() -> Iterator[list[tuple[str, PaperSaved | None]]]:
    """Two fixed original code objects, no replacement or argument/local tracing."""
    monitor = sys.monitoring
    commit, initialize = PaperRepository.commit, PaperRepository.initialize_native_risk
    commit_code, initialize_code = commit.__code__, initialize.__code__
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)
    events: list[tuple[str, PaperSaved | None]] = []

    def returned(code: CodeType, _offset: int, value: object) -> None:
        assert code is commit_code
        assert len(events) < 8, "bounded original operation observer overflow"
        events.append(("COMMIT", value if type(value) is PaperSaved else None))

    def entered(code: CodeType, _offset: int) -> None:
        assert code is initialize_code
        assert len(events) < 8, "bounded original operation observer overflow"
        events.append(("RISK_INIT", None))

    monitor.use_tool_id(tool, "native-flat-original-gr1-order")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
        monitor.set_local_events(tool, commit_code, monitor.events.PY_RETURN)
        monitor.set_local_events(tool, initialize_code, monitor.events.PY_START)
        yield events
    finally:
        monitor.set_local_events(tool, commit_code, 0)
        monitor.set_local_events(tool, initialize_code, 0)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(i) for i in range(6)) == before
        assert PaperRepository.commit is commit
        assert PaperRepository.initialize_native_risk is initialize


def _risk_listing_fields(spec: InstrumentRiskSpec | None) -> dict[str, str] | None:
    if spec is None:
        return None
    return {
        "margin_asset": spec.margin_asset,
        "quote_asset": spec.quote_asset,
        "status_raw": spec.status_raw,
    }


def _risk_listing_failure_diagnostic(
    source: BinanceMarketSource, returned_listing: InstrumentRiskListing
) -> dict[str, object]:
    historical = source.reader.capture_risk_listing(ContractVenue.USD_M)
    current = OwnedInstruments(source._controller).instrument(BTC)
    market = source._controller._capture().market
    point = (
        None
        if market is None
        else _compact_fences(market.fences).states.get(
            (_SourceFamily.RISK_LISTING, (ContractVenue.USD_M.value,))
        )
    )
    return {
        "returned": _risk_listing_fields(returned_listing.spec(BTC.symbol)),
        "returned_skipped_btc": BTC.symbol in returned_listing.skipped_symbols,
        "historical": None
        if historical is None
        else _risk_listing_fields(historical.listing.spec(BTC.symbol)),
        "current": _risk_listing_fields(current),
        "risk_listing_fence": None
        if point is None
        else {
            "closed": point.closed,
            "sequence": point.sequence,
            "cause": None if point.cause is None else point.cause.value,
        },
    }


@contextmanager
def _note_risk_listing_refusal(
    source: BinanceMarketSource, returned_listing: InstrumentRiskListing
) -> Iterator[None]:
    try:
        yield
    except PaperConfigurationUnavailable as error:
        # Failure-only DATA, no default or permission. Rethrow the SAME refusal.
        error.add_note(
            "GENESIS-RISK-LISTING-DIAGNOSTIC "
            + json.dumps(_risk_listing_failure_diagnostic(source, returned_listing), sort_keys=True)
        )
        raise


@contextmanager
def _note_original_funding_pair_failure() -> Iterator[None]:
    """Failure ONLY: fixed original code frame, twelve booleans and time scalars.

    No generic locals/argument dump, payload, source Root, credential or guard
    replacement. The actual exception and every original invocation survive.
    """
    original = owned_funding._forecast
    code = original.__code__
    try:
        yield
    except PaperFundingUnavailableError as error:
        if str(error) == "PAPER_FUNDING_CURRENT_PAIR_UNAVAILABLE":
            diagnostic: dict[str, object] = {
                "matched_original_frame": False,
                "original_code_sha256": sha256(code.co_code).hexdigest(),
            }
            trace = error.__traceback__
            while trace is not None:
                if trace.tb_frame.f_code is code:
                    # Read ONLY these original public-data locals from the exact
                    # failing frame; never serialize their objects or mappings.
                    fields = trace.tb_frame.f_locals
                    point = cast("owned_funding._Point", fields["point"])
                    key = cast("InstrumentKey", fields["key"])
                    snapshot = cast("SymbolSnapshot", fields["snapshot"])
                    history = cast("owned_funding._History", fields["history"])
                    age = cast("int", fields["max_age_ns"])
                    mark, received = snapshot.mark, snapshot.mark_received_mono_ns
                    observation = history.observation
                    assert mark is not None
                    assert received is not None
                    rows = observation.page.rows
                    diagnostic["matched_original_frame"] = True
                    diagnostic["row_count"] = len(rows)
                    if len(rows) == 2:
                        conditions = {
                            "row_count": len(rows) == owned_funding._HISTORY_ROWS,
                            "ordered_settlements": rows[0].funding_time_ms
                            < rows[1].funding_time_ms,
                            "regular_types": all(
                                row.rate_type in (None, "Regular") for row in rows
                            ),
                            "same_next_funding": history.next_funding_ms == mark.next_funding_ms,
                            "same_observed_period": mark.next_funding_ms - rows[1].funding_time_ms
                            == rows[1].funding_time_ms - rows[0].funding_time_ms,
                            "mark_in_period": rows[1].funding_time_ms
                            <= mark.event_ms
                            < mark.next_funding_ms,
                            "next_is_future": mark.next_funding_ms * NS_PER_MS > point.utc_ns,
                            "monotonic_fresh": 0 <= point.mono_ns - received <= age,
                            "utc_fresh": 0 <= point.utc_ns - mark.event_ms * NS_PER_MS <= age,
                            "observed_page_order": observation.body_available_mono_ns
                            <= observation.page_accepted_mono_ns
                            <= point.mono_ns,
                            "same_symbol": observation.page.request.symbol == key.symbol,
                            "same_venue": observation.page.request.venue is key.segment,
                        }
                        diagnostic["conditions"] = conditions
                        diagnostic["false_conditions"] = [
                            name for name, good in conditions.items() if not good
                        ]
                        diagnostic["monotonic_age_ns"] = point.mono_ns - received
                        diagnostic["utc_age_ns"] = point.utc_ns - mark.event_ms * NS_PER_MS
                        diagnostic["maximum_age_ns"] = age
                    del fields, point, key, snapshot, history, mark, observation, rows
                    break
                trace = trace.tb_next
            del trace
            error.add_note(
                "GENESIS-FUNDING-PAIR-DIAGNOSTIC " + json.dumps(diagnostic, sort_keys=True)
            )
        raise
    finally:
        assert owned_funding._forecast is original
        assert original.__code__ is code


def _bootstrap_leaf_originals() -> dict[str, Callable[..., object]]:
    return {
        "PROPOSE": PaperFinancialRepository.propose,
        "DERIVE_FINANCIAL": financial_codec.derive_financial,
        "PUBLISH_FINANCIAL": PaperFinancialRepository.publish_pending,
        "PUBLISH_ECONOMIC": PaperRiskRepository.publish_economic_pending,
        "FINANCIAL_CODEC": financial_codec.encode_financial,
        "POLICY_HASH": financial_codec.policy_hash,
        "TRANSITION_ENCODE": transition_codec.encode_transition,
        "TRANSITION_DECODE": transition_codec.decode_transition,
        "STORE_GENERATION": ExecutionStoreRuntime.configuration_generation,
    }


@contextmanager
def _note_original_bootstrap_leaves(  # noqa: PLR0915 -- Fixed nine-code aggregate probe keeps admission, masks and unconditional cleanup together.
    clock: Clock, capsys: pytest.CaptureFixture[str]
) -> Iterator[None]:
    """Aggregate exact original leaves only; never stream hot calls or read their inputs."""
    functions = _bootstrap_leaf_originals()
    codes = {name: cast("FunctionType", fn).__code__ for name, fn in functions.items()}
    labels = {code: name for name, code in codes.items()}
    bootstrap = NativePaperFinancialSource.bootstrap.__code__
    capture = cast("FunctionType", dict(owned_funding._OWNER_METHODS)["capture"]).__code__
    watched = (*labels, bootstrap, capture)
    assert len(set(watched)) == 11
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)
    loop_thread = threading.get_ident()
    phase = "pre-bootstrap"
    pending: dict[tuple[int, CodeType], list[tuple[str, int]]] = {}
    totals: dict[tuple[str, int, str], list[int]] = {}
    overflow = False

    def entered(code: CodeType, _offset: int) -> None:
        nonlocal phase, overflow
        if code is bootstrap:
            phase = "before-cut"
            return
        if code is capture:
            return
        thread = threading.get_ident()
        key = (thread, code)
        aggregate = (phase, thread, labels[code])
        if aggregate not in totals and len(totals) >= 256:
            overflow = True
            return
        stack = pending.setdefault(key, [])
        if len(stack) >= 16:
            overflow = True
            return
        totals.setdefault(aggregate, [0, 0, 0, 0])[0] += 1
        stack.append((phase, clock.monotonic_ns()))

    def returned(code: CodeType, _offset: int, _value: object) -> None:
        nonlocal phase, overflow
        if code is capture:
            phase = "after-cut"
            return
        if code is bootstrap:
            return
        thread = threading.get_ident()
        stack = pending.get((thread, code))
        if not stack:
            overflow = True
            return
        entered_phase, began = stack.pop()
        elapsed = clock.monotonic_ns() - began
        aggregate = totals[(entered_phase, thread, labels[code])]
        aggregate[1] += 1
        aggregate[2] += elapsed
        aggregate[3] = max(aggregate[3], elapsed)

    monitor.use_tool_id(tool, "original-bootstrap-fixed-leaf-aggregates")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        for code in watched:
            monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        yield
    finally:
        for code in watched:
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(i) for i in range(6)) == before
        assert all(
            cast("FunctionType", fn).__code__ is codes[name] for name, fn in functions.items()
        )
        open_calls = sum(len(stack) for stack in pending.values())
        document = {
            "grade": "UNKNOWN_OVERFLOW_OR_INCOMPLETE"
            if overflow or open_calls
            else "BOUNDED_LEAF_DIAGNOSTIC_ONLY",
            "aggregate_cap": 256,
            "stack_cap": 16,
            "open_calls": open_calls,
            "observer_overhead": (
                "fixed-code callbacks and clock reads; inclusive nested times must not be summed"
            ),
            "original_code_sha256": {
                name: sha256(code.co_code).hexdigest() for name, code in codes.items()
            },
            "aggregates": [
                {
                    "phase": at,
                    "thread_id": thread,
                    "role": "loop" if thread == loop_thread else "worker",
                    "leaf": name,
                    "started": stats[0],
                    "returned": stats[1],
                    "inclusive_ns": stats[2],
                    "maximum_ns": stats[3],
                }
                for (at, thread, name), stats in sorted(totals.items())
            ],
        }
        with capsys.disabled():
            print(  # noqa: T201 -- Required bounded scalar leaf diagnostic in the official native log.
                "GENESIS-LEAF-DIAGNOSTIC " + json.dumps(document, sort_keys=True), flush=True
            )


def _bootstrap_stage_originals() -> tuple[
    dict[str, Callable[..., object]], dict[str, CodeType], dict[CodeType, str]
]:
    funding = dict(owned_funding._OWNER_METHODS)
    functions: dict[str, Callable[..., object]] = {
        "BOOTSTRAP": NativePaperFinancialSource.bootstrap,
        "CORE_GENERATION": owned_financial._core_generation,
        "HISTORY": PaperRepository.native_flat_history,
        "REFRESH": funding["refresh"],
        "CAPTURE": funding["capture"],
        "VALIDATE": funding["validate"],
        "GENESIS": PaperVenue._genesis,
        "ENROLL": NativePaperFinancialSource.enroll,
        "PREPARE_COMMIT": NativePaperFinancialSource.prepare_commit,
        "BEFORE_FULL": NativePaperFinancialSource.before_full,
        "AFTER_FULL": NativePaperFinancialSource.after_full,
        "FINANCIAL_CAPTURE": NativePaperFinancialSource.capture,
        "LATEST": NativePaperFinancialSource.latest,
        "INSTALL": NativePaperFinancialSource.install,
        "COMMIT": PaperRepository.commit,
        "COMMIT_PENDING": PaperRepository._commit_pending,
        "SYNC": PaperRepository._sync,
        "DRAIN": _drain_original_peer,
        "MARK_READ": _actual_native_mark,
    }
    codes = {name: cast("FunctionType", fn).__code__ for name, fn in functions.items()}
    codes["DATA_HTTP_GATE"] = next(
        value
        for value in _gate_original_history.__code__.co_consts
        if isinstance(value, CodeType) and value.co_name == "reply"
    )
    labels = {code: name for name, code in codes.items()}
    assert len(labels) == len(codes)
    return functions, codes, labels


def _stage_return_scalars(name: str, value: object) -> dict[str, int]:
    if name == "CAPTURE" and type(value) is owned_funding.NativePaperFundingCut:
        return {"cut_mono_ns": value.mono_ns, "cut_utc_ns": value.utc_ns}
    if name == "MARK_READ":
        assert type(value) is tuple
        assert len(value) == 2
        assert type(value[1]) is int
        return {"received_mono_ns": value[1]}
    return {}


@contextmanager
def _note_original_bootstrap_stages(
    clock: Clock, capsys: pytest.CaptureFixture[str]
) -> Iterator[None]:
    """Fixed-code timing only: no arguments, frame locals, replacements or new waits."""
    functions, codes, labels = _bootstrap_stage_originals()
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)
    origin, loop_thread = clock.monotonic_ns(), threading.get_ident()
    rows: list[dict[str, str | int]] = []
    overflow = False
    bootstrap_task: asyncio.Task[object] | None = None

    def record(code: CodeType, kind: str) -> dict[str, str | int] | None:
        nonlocal overflow
        if len(rows) == 256:
            overflow = True
            return None
        role = "worker"
        if threading.get_ident() == loop_thread:
            role = (
                "bootstrap-task" if asyncio.current_task() is bootstrap_task else "other-loop-task"
            )
        row: dict[str, str | int] = {
            "stage": labels[code],
            "event": kind,
            "elapsed_ns": clock.monotonic_ns() - origin,
            "role": role,
        }
        rows.append(row)
        return row

    def entered(code: CodeType, _offset: int) -> None:
        nonlocal bootstrap_task
        if code is codes["BOOTSTRAP"]:
            bootstrap_task = asyncio.current_task()
            assert bootstrap_task is not None
        record(code, "start")

    def returned(code: CodeType, _offset: int, value: object) -> None:
        row = record(code, "return")
        if row is not None:
            row.update(_stage_return_scalars(labels[code], value))

    monitor.use_tool_id(tool, "original-bootstrap-fixed-stage-timing")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        for code in labels:
            monitor.set_local_events(
                tool,
                code,
                monitor.events.PY_START | monitor.events.PY_RETURN,
            )
        yield
    finally:
        for code in labels:
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(i) for i in range(6)) == before
        assert all(
            cast("FunctionType", fn).__code__ is codes[name] for name, fn in functions.items()
        )
        document = {
            "grade": "UNKNOWN_OVERFLOW" if overflow else "BOUNDED_TIMING_DIAGNOSTIC_ONLY",
            "cap": 256,
            "clock_origin_mono_ns": origin,
            "observer_end_elapsed_ns": clock.monotonic_ns() - origin,
            "probe_changes_schedule": False,
            "observer_overhead": (
                "fixed-code callbacks and clock reads; inclusive diagnostic, "
                "not unprofiled performance"
            ),
            "original_code_sha256": {
                name: sha256(code.co_code).hexdigest() for name, code in codes.items()
            },
            "events": rows,
        }
        # Preserve metrics even if the original case passes; no native/Gate grade is inferred.
        with capsys.disabled():
            print(  # noqa: T201 -- Required bounded scalar diagnostic in the official native raw log.
                "GENESIS-STAGE-DIAGNOSTIC " + json.dumps(document, sort_keys=True), flush=True
            )


@contextmanager
def _quiesce_peer_at_original_bootstrap(
    emitting: list[bool], started: threading.Event, response_gate: threading.Event
) -> Iterator[tuple[list[owned_funding.NativePaperFundingCut], asyncio.Event]]:
    """Pause only after Core prework, at the bootstrap's first funding refresh (the read that
    starts its cut); allow original pending frames to drain.

    The exchange keeps pushing while the bootstrap replays an existing paper.db: measured
    DIAG-LAT2-04bdc9f1-B, a reopen spent ~5.2 s between bootstrap entry and its first funding
    refresh, so a peer paused at bootstrap entry left that refresh a mark received 5944 ms
    earlier against its 4000 ms bound. A fresh start reaches the same refresh right after its
    empty replay."""
    owner_methods = dict(owned_funding._OWNER_METHODS)
    bootstrap, refresh, capture = (
        NativePaperFinancialSource.bootstrap,
        owner_methods["refresh"],
        owner_methods["capture"],
    )
    bootstrap_code, refresh_code, capture_code = (
        bootstrap.__code__,
        refresh.__code__,
        capture.__code__,
    )
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)
    task: asyncio.Task[object] | None = None
    paused = [False]
    cuts: list[owned_funding.NativePaperFundingCut] = []
    entered_event = asyncio.Event()

    def entered(code: CodeType, _offset: int) -> None:
        nonlocal task
        if code is bootstrap_code:
            assert task is None
            task = asyncio.current_task()
            return
        assert code is refresh_code
        if task is None or paused[0] or asyncio.current_task() is not task:
            return
        paused[0] = True
        response_gate.clear()
        emitting[0] = False
        started.set()
        entered_event.set()

    def returned(code: CodeType, _offset: int, value: object) -> None:
        assert code is capture_code
        if task is not None and asyncio.current_task() is task:
            assert type(value) is owned_funding.NativePaperFundingCut
            assert not cuts, "one original fresh bootstrap cut only"
            cuts.append(value)

    monitor.use_tool_id(tool, "original-bootstrap-fresh-funding-cut")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        monitor.set_local_events(tool, bootstrap_code, monitor.events.PY_START)
        monitor.set_local_events(tool, refresh_code, monitor.events.PY_START)
        monitor.set_local_events(tool, capture_code, monitor.events.PY_RETURN)
        yield cuts, entered_event
    finally:
        response_gate.set()
        monitor.set_local_events(tool, bootstrap_code, 0)
        monitor.set_local_events(tool, refresh_code, 0)
        monitor.set_local_events(tool, capture_code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert NativePaperFinancialSource.bootstrap is bootstrap
        assert dict(owned_funding._OWNER_METHODS)["capture"] is capture
        assert tuple(monitor.get_tool(i) for i in range(6)) == before


def _published_mark_reception(source: BinanceMarketSource) -> int | None:
    """The Source root's own reception time of the BTC stream mark; never a donated value."""
    market = source._controller._repository._capture_root().market
    row = None if market is None else market.observations.instruments.get(BTC)
    return None if row is None else row.snapshot.mark_received_mono_ns


@contextmanager
def _resume_peer_at_fresh_restore(
    emitting: list[bool], source: BinanceMarketSource
) -> Iterator[None]:
    """FRESH-FACTS-AT-RESTORE-20261121, as the order helper resumes the peer around a fresh
    observation: when a restart's final check starts its fresh funding observation the
    scripted exchange pushes again (until a new mark is published), and is quiet again after.

    The callback runs on the startup worker thread that calls the original
    _fresh_restore_cut, so its bounded wait never blocks the loop that receives the marks."""
    code = owned_financial._fresh_restore_cut.__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)
    clock = source._bundle._clock

    loop = asyncio.get_running_loop()

    async def new_mark(previous: int | None) -> None:
        deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
        while (received := _published_mark_reception(source)) is None or (
            previous is not None and received <= previous
        ):
            assert clock.monotonic_ns() < deadline, "the resumed peer published no new mark"
            await asyncio.sleep(0.01)

    def started(actual: CodeType, _offset: int) -> None:
        assert actual is code
        previous = _published_mark_reception(source)
        emitting[0] = True
        asyncio.run_coroutine_threadsafe(new_mark(previous), loop).result()

    def finished(actual: CodeType, _offset: int, _value: object) -> None:
        assert actual is code
        emitting[0] = False

    monitor.use_tool_id(tool, "fresh-restore-observation-peer")
    try:
        assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, finished) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        yield
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert owned_financial._fresh_restore_cut.__code__ is code
        assert tuple(monitor.get_tool(i) for i in range(6)) == before


def _actual_native_mark(source: BinanceMarketSource) -> tuple[object, int]:
    """Read actual published/native and raw reception together; never donate it."""
    root = source._controller._repository._capture_root()
    assert root.market is not None
    row = root.market.observations.instruments.get(BTC)
    assert row is not None
    snapshot = row.snapshot
    raw = source._hub_required()._store.snapshot(BTC.symbol)
    assert raw is not None
    assert snapshot.mark is not None
    assert snapshot.mark == raw.mark
    assert snapshot.mark_received_mono_ns is not None
    assert snapshot.mark_received_mono_ns == raw.mark_received_mono_ns
    return snapshot.mark, snapshot.mark_received_mono_ns


async def _drain_original_peer(
    entered: asyncio.Event, response_gate: threading.Event, source: BinanceMarketSource
) -> None:
    try:
        await asyncio.wait_for(entered.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        # Existing fake-peer period, not a production sleep/clock/budget change.
        # The original bootstrap HTTP read awaits its unchanged response body.
        await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
        first = _actual_native_mark(source)
        await asyncio.sleep(exchange_peer.PUSH_EVERY_S)
        second = _actual_native_mark(source)
        assert second == first, "original selected STREAM reception has not quiesced"
        assert source._bundle._clock.monotonic_ns() >= second[1]
    finally:
        response_gate.set()


def _gate_original_history(
    original: Callable[[Recorded], Reply],
    entered: threading.Event,
    response_gate: threading.Event,
) -> Callable[[Recorded], Reply]:
    def reply(recorded: Recorded) -> Reply:
        if entered.is_set():
            assert response_gate.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000), (
                "bounded original bootstrap HTTP gate expired"
            )
        return original(recorded)

    return reply


async def _start_with_original_peer_drain(
    runtime: NativePaperRuntime,
    entered: asyncio.Event,
    response_gate: threading.Event,
    source: BinanceMarketSource,
) -> NativePaperRiskRepository:
    drain = asyncio.create_task(_drain_original_peer(entered, response_gate, source))
    try:
        owner = await _started(runtime)
        assert await runtime.start() is owner
        await drain
        return owner
    finally:
        response_gate.set()
        if not drain.done():
            drain.cancel()
            with pytest.raises(asyncio.CancelledError):
                await drain
        else:
            drain.result()


class _ProjectionBudgetCutError(Exception):
    """Causal cut through the original Writer, never a replacement clock or owner."""


async def _assert_original_empty_engine_projection_budget(
    paper: PaperRepository, journal: PaperRiskRepository, saved: PaperSaved
) -> None:
    assert saved.transition.state.engines
    assert all(not row.orders for row in saved.transition.state.engines)

    def exercise(writer: "WriterConnection") -> None:
        publication = journal._publication
        assert publication is not None
        before = AuditLog(writer, paper.owner.clock).verify()
        journal.check_primary_core_projection(writer, saved)
        error = _ProjectionBudgetCutError("original empty engine")
        fired = False

        def budget() -> None:
            nonlocal fired
            frame: FrameType | None = sys._getframe(1)
            while frame is not None:
                if frame.f_code is PaperRiskRepository.check_primary_core_projection.__code__:
                    if "engine" in frame.f_locals:
                        fired = True
                        raise error
                    return
                frame = frame.f_back

        with pytest.raises(_ProjectionBudgetCutError) as caught, writer.read_budget(budget):
            journal.check_primary_core_projection(writer, saved)
        assert fired
        assert caught.value is error
        journal.check_primary_core_projection(writer, saved)
        assert journal._publication is publication
        assert AuditLog(writer, paper.owner.clock).verify() == before

    await paper.owner.run(exercise)


def test_genuine_wire_fresh_flat_gr1_precedes_original_risk_and_seeds_one_pool(  # noqa: PLR0915 -- One complete actual wire/Core/Writer/GR1/retirement lifecycle.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with loopback_rig() as rig, exchange_peer.LoopbackStreams() as streams:
        exchange_peer.serve_rest(rig)
        assert type(rig.clock) is SystemClock
        anchor = rig.clock.now_utc_ns() // NS_PER_MS - 60_000
        interval = exchange_peer.HOUR_MS  # Explicit peer period, never a product default.
        next_ms = anchor + interval
        rig.futures.respond(
            "/fapi/v1/fundingRate",
            [
                {
                    "symbol": "BTCUSDT",
                    "fundingTime": anchor - interval,
                    "fundingRate": "0.0003000",
                    "rateType": "Regular",
                },
                {
                    "symbol": "BTCUSDT",
                    "fundingTime": anchor,
                    "fundingRate": "-0.0002500",
                    "rateType": "Regular",
                },
            ],
        )
        bootstrap_entered = threading.Event()
        response_gate = threading.Event()
        response_gate.set()
        original_history_reply = rig.futures.routes["/fapi/v1/fundingRate"]

        rig.futures.route(
            "/fapi/v1/fundingRate",
            _gate_original_history(original_history_reply, bootstrap_entered, response_gate),
        )
        original_frame = exchange_peer.synthetic_frame
        emitting = [True]

        def period_frame(name: str, now_ms: int, counter: int) -> str | None:
            raw = original_frame(name, now_ms, counter)
            if raw is None or name != "!markPrice@arr@1s":
                return raw
            if not emitting[0]:
                return None
            document = json.loads(raw)
            for mark in document["data"]:
                mark["T"], mark["r"] = next_ms, "0.00010000"
            return json.dumps(document)

        with actual_core(tmp_path, rig.clock) as (settings, store, _core):
            store.open_paper(
                paper_database_settings(
                    Path(settings.bootstrap.paths.data_dir),
                    busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
            )
            paper_writer = store._paper
            assert paper_writer is not None
            # Actual empty SQL is established before constructing any financial Repo.
            assert paper_writer.call(
                lambda writer: writer.query("SELECT COUNT(*) FROM event_outbox"),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            ) == [(0,)]

            async def scenario() -> None:  # noqa: PLR0915 -- Retain the genuine same-owner lifecycle and unconditional cleanup together.
                with monkeypatch.context() as patch:
                    # Only the controlled exchange emits synthetic frames.
                    patch.setattr(exchange_peer, "synthetic_frame", period_frame)
                    wiring = BinanceMarketWiring(
                        production_market_config(),
                        rig.settings(),
                        stream_origins=streams.origins,
                        allow_plaintext_loopback=True,
                    )
                    async with wiring.runtime(rig.clock) as public:
                        source = public.hub._store._source_operations._sink
                        assert type(source) is BinanceMarketSource
                        warm = NativePaperFunding(source, (BTC,))
                        runtime: NativePaperRuntime | None = None
                        financial = None
                        try:
                            calibrated = await source._bundle.service.calibrate_adapter()
                            assert calibrated.usable_for_signing
                            # Complete the genuine initial filter read before
                            # competing Hub producers; original CAS stays strict.
                            returned_listing = await source._bundle.market.fetch_instrument_risk(
                                ContractVenue.USD_M
                            )
                            await public.hub.start()
                            public.hub.watch((BTC.symbol,))
                            # The genuine measured RTT remains separate from both
                            # initial filter reading and clock calibration.
                            await source._bundle.metered_rest.fetch_server_time()
                            deadline = rig.clock.monotonic_ns() + FUNCTIONAL_NS
                            last: PaperFundingUnavailableError | None = None
                            while rig.clock.monotonic_ns() < deadline:
                                try:
                                    await warm.refresh(
                                        BTC, deadline_ns=deadline, max_age_ns=3 * NS_PER_S
                                    )
                                except PaperFundingUnavailableError as failure:
                                    last = failure
                                    await asyncio.sleep(0.02)
                                else:
                                    break
                            else:
                                raise AssertionError(f"actual original funding unavailable: {last}")
                            with _note_risk_listing_refusal(source, returned_listing):
                                financial = await asyncio.to_thread(
                                    load_native_flat_financial_source,
                                    settings,
                                    store,
                                    source,
                                    (BTC,),
                                    deadline_ns=rig.clock.monotonic_ns() + FUNCTIONAL_NS,
                                )
                            # Keep real peer observations fresh through original
                            # Core/config startup, then drain before its original cut.
                            parts = BinanceNativeClockParts(
                                settings=source._bundle._settings,
                                transport=source._bundle._transport,
                                clock=rig.clock,
                                budgets=source._bundle._budgets,
                            )
                            runtime = NativePaperRuntime(
                                settings,
                                store,
                                parts.clock_config,
                                financial_policy=financial.policy,
                                financial_source=financial,
                            )
                            with (
                                original_gr1_order() as events,
                                _note_original_bootstrap_stages(rig.clock, capsys),
                                _note_original_bootstrap_leaves(rig.clock, capsys),
                                _note_original_funding_pair_failure(),
                                _quiesce_peer_at_original_bootstrap(
                                    emitting, bootstrap_entered, response_gate
                                ) as (cuts, entered),
                            ):
                                owner = await _start_with_original_peer_drain(
                                    runtime, entered, response_gate, source
                                )
                            assert type(owner) is NativePaperRiskRepository
                            assert [name for name, _value in events] == ["COMMIT", "RISK_INIT"]
                            saved = events[0][1]
                            assert type(saved) is PaperSaved
                            assert saved.transition.operation == "GENESIS"
                            assert saved.transition.operation_id == "GENESIS"
                            assert saved.transition.expected_revision == 0
                            assert saved.revision == 1
                            assert len(cuts) == 1
                            assert cuts[0].utc_ns == saved.transition.utc_ns
                            assert runtime.require_started_repository() is owner
                            assert runtime.require_opened_configuration_store() is store
                            paper = runtime._paper
                            assert type(paper) is PaperRepository
                            assert paper.owner is paper_writer
                            history = await paper.native_flat_history()
                            assert history.latest == (saved,)
                            # Actual SystemClock/Writer/GR1; expiry must never return a partial cut.
                            with pytest.raises(
                                NativePaperPrimaryReadDeadlineError,
                                match=r"^PAPER_PRIMARY_PHYSICAL_READ_DEADLINE_EXPIRED$",
                            ):
                                await paper.native_flat_history(
                                    deadline_ns=rig.clock.monotonic_ns() - 1
                                )
                            assert paper._trust is None
                            journal = paper._risk
                            assert journal is not None
                            assert journal._effect_index_state == "UNTRUSTED"
                            bounded_history = await paper.native_flat_history(
                                deadline_ns=rig.clock.monotonic_ns() + FUNCTIONAL_NS
                            )
                            assert bounded_history.latest == history.latest
                            assert bounded_history.financial == history.financial
                            assert bounded_history.risk == history.risk
                            assert str(journal._effect_index_state) == "COMPLETE"
                            await _assert_original_empty_engine_projection_budget(
                                paper, journal, saved
                            )
                            cut = history.financial
                            assert cut is not None
                            assert history.risk is not None
                            assert cut.inputs.utc_ns == saved.transition.utc_ns
                            assert cut.states == (saved.transition.state,)
                            assert len(cut.pools) == 1
                            pool = cut.pools[0]
                            assert pool.seed == pool.wallet == pool.available_cash == Decimal(10000)
                            assert pool.posted_margin == pool.pending_margin == 0
                            assert pool.undispatched_reservation_margin == 0
                            assert pool.commissions == pool.external_flows == pool.funding == 0
                            assert (
                                cut.inputs.prices[0].source
                                == "ORIGINAL_VIRTUAL_USD_SEED_ACCOUNTING_UNIT"
                            )
                            assert not cut.inputs.intents
                            assert not cut.inputs.reservation_ledger.items
                            for row in saved.transition.state.engines:
                                assert row.collateral == row.quantity == 0
                                assert row.native_allocation is not None
                                assert row.native_allocation.principal == 0
                                assert row.native_allocation.selected_leverage is None
                            snapshot = owner.read(RiskBook.PAPER)
                            assert snapshot is not None
                            assert all(
                                row.status is StateStatus.UNRESTORED for row in snapshot.states
                            )
                            assert owner.virtual_account(RiskBook.PAPER) is None
                            configured = owner.paper_configuration(RiskBook.PAPER)
                            assert type(configured) is NativePaperConfigurationOwner
                            assert configured._repository is owner
                            assert configured._source is runtime._configuration_load
                            assert configured._record is None
                            view = configured.capture()
                            assert view.availability is PaperConfigAvailability.UNAVAILABLE
                            assert view.activation is None
                            assert view.publication_id is None
                            assert owner.paper_guard(RiskBook.PAPER) is None
                            assert len(events) == 2
                        finally:
                            emitting[0] = True
                            try:
                                if runtime is not None:
                                    try:
                                        await runtime.close()
                                    finally:
                                        assert runtime._job.physical_reaped
                                elif financial is not None:
                                    financial.close()
                            finally:
                                # Original close can rethrow the actual startup
                                # error; the separately owned warm source still closes.
                                warm.close()
                                assert not paper_writer.closed  # Store remains the actual owner.

            run_async(scenario())
