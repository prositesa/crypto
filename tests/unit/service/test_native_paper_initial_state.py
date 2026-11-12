"""Actual initial PAPER S9 over original GR1/Clock/Source/Writer custody.

The exchange peer emits explicitly synthetic DATA. Native original construction,
HTTP/WS/clock samples, current local census and physical paper.db publication are
real. These controls do not qualify ENTRY, ACTIVE or general restart restoration.
"""

import asyncio
import copy
import json
import re
import sys
import threading
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from time import perf_counter_ns
from types import CodeType, FrameType

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import LoopbackRig, loopback_rig
from tests.unit.ctl import test_market_loopback_hub as exchange_peer
from tests.unit.marketdata.support import run_async
from tests.unit.service import test_native_paper_fresh_bootstrap as original_bootstrap
from tests.unit.service.paper_startup_observation import (
    FrozenFailure,
    freeze_original_raise,
    original_failure_site,
)
from tests.unit.service.test_native_paper_financial_source import actual_core
from tests.unit.service.test_native_paper_fresh_bootstrap import (
    BTC,
    FUNCTIONAL_NS,
    _gate_original_history,
    _quiesce_peer_at_original_bootstrap,
    _start_with_original_peer_drain,
)
from trader.adapters.base.transport.httpx2_transport import Httpx2Transport
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.admin.ctl.clock_service import BinanceNativeClockParts
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring, production_market_config
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.config.settings import Settings
from trader.risk.clock_source import ClockSourceView
from trader.risk.inputs import RepositoryClock
from trader.risk.market_source import OwnedMarketController, _OwnedMarket
from trader.risk.memory_store import InvalidCommit, _Root
from trader.risk.native_paper import NativePaperRiskRepository, decode_paper_root
from trader.risk.paper_config import NativePaperConfigurationOwner
from trader.store.audit_db import AuditLog
from trader.store.migrate import paper_database_settings
from trader.store.repos.paper import PaperRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_funding as original_funding
from trader.sys.service.paper_clock import NativePaperClockBundle
from trader.sys.service.paper_configuration import NativePaperConfiguration
from trader.sys.service.paper_financial_source import (
    _CHECK_SOURCE,
    NativePaperFinancialSource,
    NativePaperFinancialUnavailableError,
    load_native_flat_financial_source,
)
from trader.sys.service.paper_funding import NativePaperFunding, PaperFundingUnavailableError
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetSnapshot,
    OffsetBracketObservation,
    OffsetEstimate,
    SystemClock,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.paper_config import PaperConfigAvailability
from trader_domain.paper_financial import PaperFinancialPolicy, encode_financial
from trader_domain.paper_ports import PaperSaved, encode_transition
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import StateStatus
from trader_domain.venues import VenueId


@dataclass
class InitialCase:
    runtime: NativePaperRuntime
    owner: NativePaperRiskRepository
    paper: PaperRepository
    financial: NativePaperFinancialSource
    clock: NativePaperClockBundle
    wiring: BinanceMarketWiring
    public_source: BinanceMarketSource
    public_funding: NativePaperFunding
    peer_emitting: list[bool]
    peer_quiet: list[bool]
    close_error: BaseException | None = None


type InitialInputs = tuple[
    LoopbackRig, exchange_peer.LoopbackStreams, Settings, ExecutionStoreRuntime
]


def _returned_root_flags(pair: list[object]) -> dict[str, bool]:
    """Only identities from the two actual original capture returns; never recapture."""
    before, after = pair
    if type(before) is not _Root or type(after) is not _Root:
        return {"root_delta_complete": False}
    result = {
        "root_delta_complete": True,
        "same_root": before is after,
        "same_head": before.head is after.head,
        "same_books": before.books is after.books,
        "same_receipts": before.receipts is after.receipts,
        "same_contexts": before.contexts is after.contexts,
        "same_records": before.records is after.records,
        "same_clock": before.clock is after.clock,
        "same_market": before.market is after.market,
    }
    if type(before.market) is _OwnedMarket and type(after.market) is _OwnedMarket:
        result.update(
            same_market_governing=before.market.governing is after.market.governing,
            same_market_observations=before.market.observations is after.market.observations,
            same_market_fences=before.market.fences is after.market.fences,
            same_market_native_quality=before.market.native_quality is after.market.native_quality,
        )
    return result


def _stored_point_flags(frame: FrameType) -> dict[str, object]:
    """Only immutable locals of the actual failed original frame; no recapture."""
    held = frame.f_locals.get("held")
    projected = frame.f_locals.get("projected")
    before, after = frame.f_locals.get("before"), frame.f_locals.get("after")
    if (
        type(held) is not ClockSourceView
        or type(projected) is not OffsetBracketObservation
        or type(before) is not OffsetEstimate
        or type(after) is not OffsetEstimate
    ):
        return {"grade": "UNKNOWN", "reason": "missing exact immutable stored locals"}
    return {
        "source_is_binance": held.source is VenueId.BINANCE,
        "selection_stable": projected.selection_stable,
        "usable_membership_stable": projected.usable_membership_stable,
        "state_reasons_stable": projected.state_reasons_stable,
        "before_state": str(before.state),
        "after_state": str(after.state),
        "before_reasons": tuple(str(reason) for reason in before.reasons),
        "after_reasons": tuple(str(reason) for reason in after.reasons),
        "before_uncertainty_ns": before.uncertainty_ns,
        "after_uncertainty_ns": after.uncertainty_ns,
        "before_samples_usable": before.samples_usable,
        "after_samples_usable": after.samples_usable,
        "samples_held": before.samples_held,
        "bracket_host_utc_ns": projected.before.host_utc_ns,
        "bracket_before_mono_ns": projected.before.monotonic_ns,
        "bracket_after_mono_ns": projected.after.monotonic_ns,
        "snapshot_invalidated": projected.snapshot.invalidated,
        "sample_max_age_s": projected.snapshot.policy.max_sample_age_s,
        "drift_bound_ppm": projected.snapshot.policy.drift_bound_ppm,
        "sample_anchors": tuple(
            (sample.anchor_utc_ns, sample.anchor_mono_ns, sample.rtt_ns, sample.uncertainty_ns)
            for sample in projected.snapshot.samples[:16]
        ),
        "sample_anchors_complete": len(projected.snapshot.samples) <= 16,
        "before_offset_present": before.offset_ns is not None,
        "offsets_equal": before.offset_ns == after.offset_ns,
        "before_sample_age_ns": before.sample_age_ns,
        "after_sample_age_ns": after.sample_age_ns,
    }


def _stored_cut_flags(frame: FrameType) -> dict[str, object]:
    """Snapshot original failed validate locals; never obtain another point or pair."""
    current, cut = frame.f_locals.get("current"), frame.f_locals.get("cut")
    issued, age = frame.f_locals.get("issued"), frame.f_locals.get("age")
    if (
        type(current) is not original_funding._Point
        or type(cut) is not original_funding.NativePaperFundingCut
        or type(issued) is not original_funding._Issued
        or type(age) is not int
        or type(current.clock_snapshot) is not ClockOffsetSnapshot
        or type(issued.point.clock_snapshot) is not ClockOffsetSnapshot
    ):
        return {"grade": "UNKNOWN", "reason": "missing exact original cut locals"}
    return {
        "current_mono_ns": current.mono_ns,
        "cut_mono_ns": cut.mono_ns,
        "cut_age_ns": current.mono_ns - cut.mono_ns,
        "max_age_ns": age,
        "same_clock_snapshot_object": current.clock_snapshot is issued.point.clock_snapshot,
        "current_clock_invalidated": current.clock_snapshot.invalidated,
        "issued_clock_invalidated": issued.point.clock_snapshot.invalidated,
        "current_clock_samples": len(current.clock_snapshot.samples),
        "issued_clock_samples": len(issued.point.clock_snapshot.samples),
    }


@contextmanager
def observe_original_setup_failure() -> Iterator[None]:  # noqa: C901, PLR0915 -- Keep bounded fixed-code observations, exact-error rethrow and tool retirement together.
    """Failure-only timings/guard facts; no production function is replaced."""
    gate = next(
        value
        for value in original_bootstrap._gate_original_history.__code__.co_consts
        if type(value) is CodeType and value.co_name == "reply"
    )
    codes = {
        NativePaperFinancialSource.bootstrap.__code__: "BOOTSTRAP",
        NativePaperFunding.refresh.__code__: "FUNDING_REFRESH",
        NativePaperFunding.capture.__code__: "FUNDING_CAPTURE",
        NativePaperFunding.validate.__code__: "FUNDING_VALIDATE",
        original_funding._point.__code__: "OWNED_POINT",
        BinanceMarketClient.fetch_usdm_funding_history_observed.__code__: "HISTORY_IO",
        original_bootstrap._drain_original_peer.__code__: "DRAIN",
        original_bootstrap._actual_native_mark.__code__: "MARK_READ",
        gate: "FAKE_HISTORY_GATE",
    }
    assert len(codes) == 9
    point_code = original_funding._point.__code__
    validate_code = NativePaperFunding.validate.__code__
    validate_site = original_failure_site(
        NativePaperFunding.validate,
        "not 0 <= current.mono_ns - cut.mono_ns <= age "
        "or current.clock_snapshot != issued.point.clock_snapshot "
        "or any(_pair_material(origin, pair.key, current) != pair.material "
        "for pair in issued.pairs)",
        "PAPER_FUNDING_CUT_NO_LONGER_CURRENT",
    )
    point_site = original_failure_site(
        original_funding._point,
        "held.source is not VenueId.BINANCE or not projected.selection_stable "
        "or not projected.usable_membership_stable or not projected.state_reasons_stable "
        "or not before.usable_for_signing or not after.usable_for_signing "
        "or before.offset_ns is None or before.offset_ns != after.offset_ns "
        "or _CAPTURE(origin.reader._owner) != held "
        "or _NQ_CONTROLLER_CAPTURE(origin.source._controller) is not root",
        "PAPER_FUNDING_OWNED_CLOCK_UNAVAILABLE",
        assignment=("root", "_NQ_CONTROLLER_CAPTURE(origin.source._controller)"),
    )
    validate_clauses = validate_site.clauses
    root_code = OwnedMarketController._capture.__code__
    assert vars(original_funding)["_NQ_CONTROLLER_CAPTURE"] is OwnedMarketController._capture
    clause_lines = point_site.clauses
    root_line = point_site.assignment_line
    assert root_line is not None
    monitor = sys.monitoring
    before_tools = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before_tools[i] is None)
    start_ns = perf_counter_ns()
    events: list[tuple[str, str, int, int]] = []
    point_calls: dict[int, tuple[int, int, list[int], bool]] = {}
    root_pairs: dict[int, list[object]] = {}
    root_pending: dict[int, tuple[int, int]] = {}
    validate_calls: dict[int, tuple[int, list[int]]] = {}
    failed_frames: dict[int, FrozenFailure] = {}
    calls, overflow = 0, False

    def record(code: CodeType, phase: str) -> None:
        nonlocal overflow
        if len(events) >= 256:
            overflow = True
            return
        events.append((codes[code], phase, threading.get_ident(), perf_counter_ns() - start_ns))

    def entered(code: CodeType, _offset: int) -> None:
        nonlocal calls, overflow
        record(code, "START")
        if code is validate_code:
            frame = sys._getframe(1)
            assert frame.f_code is code
            if len(validate_calls) >= 32:
                overflow = True
            else:
                validate_calls[id(frame)] = (threading.get_ident(), [])
        if code is point_code:
            calls += 1
            if calls > 32:
                overflow = True
                return
            frame = sys._getframe(1)
            assert frame.f_code is code
            point_calls[id(frame)] = (threading.get_ident(), calls, [], False)
            root_pairs[id(frame)] = [None, None]

    def returned(code: CodeType, _offset: int, _value: object) -> None:
        if code is root_code:
            pending = root_pending.pop(threading.get_ident(), None)
            if pending is not None and pending[0] in root_pairs:
                root_pairs[pending[0]][pending[1]] = _value
            return
        record(code, "RETURN")
        if code is validate_code:
            frame = sys._getframe(1)
            assert frame.f_code is code
            validate_calls.pop(id(frame), None)
        if code is point_code:
            frame = sys._getframe(1)
            assert frame.f_code is code
            row = point_calls.get(id(frame))
            if row is not None:
                point_calls[id(frame)] = (*row[:3], True)
                root_pairs.pop(id(frame), None)
                root_pending.pop(row[0], None)

    def validate_line(frame: FrameType, line: int) -> None:
        nonlocal overflow
        cut_row = validate_calls.get(id(frame))
        if cut_row is None or cut_row[0] != threading.get_ident():
            overflow = True
            return
        if line == validate_site.refusal_line:
            captured = freeze_original_raise(
                validate_site, frame, tuple(cut_row[1]), _stored_cut_flags(frame)
            )
            if captured is None:
                overflow = True
            else:
                failed_frames[id(frame)] = captured
        elif line not in cut_row[1]:
            # A generator may revisit its line; only each original first reach matters.
            cut_row[1].append(line)

    def point_line(frame: FrameType, line: int) -> None:
        nonlocal overflow
        row = point_calls.get(id(frame))
        if row is None or row[0] != threading.get_ident():
            overflow = True
            return
        if line == point_site.refusal_line:
            captured = freeze_original_raise(
                point_site,
                frame,
                tuple(row[2]),
                {
                    "call": row[1],
                    "point": _stored_point_flags(frame),
                    "actual_returned_root_delta": _returned_root_flags(
                        root_pairs.get(id(frame), [None, None])
                    ),
                },
            )
            if captured is None:
                overflow = True
            else:
                failed_frames[id(frame)] = captured
            return
        if line == root_line:
            root_pending[row[0]] = (id(frame), 0)
            return
        if line == clause_lines[-1]:
            root_pending[row[0]] = (id(frame), 1)
        if line not in row[2]:
            row[2].append(line)

    def line_seen(code: CodeType, line: int) -> None:
        if code is validate_code:
            if line not in validate_clauses and line != validate_site.refusal_line:
                return
            frame = sys._getframe(1)
            assert frame.f_code is code
            validate_line(frame, line)
        else:
            assert code is point_code
            if line not in clause_lines and line not in (root_line, point_site.refusal_line):
                return
            frame = sys._getframe(1)
            assert frame.f_code is code
            point_line(frame, line)

    monitor.use_tool_id(tool, "initial-s9-bounded-setup-failure")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        assert monitor.register_callback(tool, monitor.events.LINE, line_seen) is None
        for code in codes:
            mask = monitor.events.PY_START | monitor.events.PY_RETURN
            if code is point_code or code is validate_code:
                mask |= monitor.events.LINE
            monitor.set_local_events(tool, code, mask)
        monitor.set_local_events(tool, root_code, monitor.events.PY_RETURN)
        try:
            yield
        except BaseException as error:
            caught_ns = perf_counter_ns() - start_ns
            point: dict[str, object] = {"grade": "UNKNOWN", "reason": "no exact failed point"}
            cut: dict[str, object] = {"grade": "UNKNOWN", "reason": "no exact failed cut"}
            tb = error.__traceback__
            while tb is not None:
                frame = tb.tb_frame
                observed = failed_frames.get(id(frame))
                if (
                    not overflow
                    and observed is not None
                    and type(error) is PaperFundingUnavailableError
                    and observed.matches(tb, error)
                ):
                    if frame.f_code is validate_code:
                        cut = observed.report()
                        cut["clause"] = ("AGE", "CLOCK_SNAPSHOT", "FORECAST")[
                            len(observed.reached) - 1
                        ]
                    elif frame.f_code is point_code:
                        point = observed.report()
                        frozen = point["stored"]
                        if type(frozen) is dict:
                            point["stored"] = frozen["point"]
                            point["call"] = frozen["call"]
                            point["actual_returned_root_delta"] = frozen[
                                "actual_returned_root_delta"
                            ]
                tb = tb.tb_next
            BaseException.add_note(
                error,
                "INITIAL-SETUP-DIAGNOSTIC "
                + json.dumps(
                    {
                        "grade": "UNKNOWN" if overflow else "BOUNDED_DIAGNOSTIC_ONLY",
                        "python": sys.version.split()[0],
                        "overflow": overflow,
                        "catch_ns": caught_ns,
                        "events": events,
                        "point": point,
                        "cut": cut,
                        "limits": (
                            "observer overhead; absent RETURN start-to-catch is UPPER_BOUND, "
                            "not exact unwind; no guard recapture/performance acceptance"
                        ),
                    },
                    separators=(",", ":"),
                ),
            )
            raise
    finally:
        for code in codes:
            monitor.set_local_events(tool, code, 0)
        monitor.set_local_events(tool, root_code, 0)
        for event in (monitor.events.PY_START, monitor.events.PY_RETURN, monitor.events.LINE):
            monitor.register_callback(tool, event, None)
        monitor.free_tool_id(tool)
        root_pairs.clear()
        root_pending.clear()
        validate_calls.clear()
        failed_frames.clear()
        assert tuple(monitor.get_tool(i) for i in range(6)) == before_tools


@pytest.fixture
def initial_inputs(tmp_path: Path) -> Iterator[InitialInputs]:
    # SAME original SystemClock/Core/Store constructors run outside asyncio.
    # The actual backend guard stays intact; no fixture supplies an owner flag.
    with loopback_rig() as rig, exchange_peer.LoopbackStreams() as streams:
        assert type(rig.clock) is SystemClock
        with actual_core(tmp_path, rig.clock) as (settings, store, _core):
            store.open_paper(
                paper_database_settings(
                    Path(settings.bootstrap.paths.data_dir),
                    busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
            )
            yield rig, streams, settings, store


@asynccontextmanager
async def actual_initial_case(  # noqa: PLR0912, PLR0915 -- Keep original close-error identity and unconditional physical cleanup in one genuine lifecycle.
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    *,
    expected_retained_saved: PaperSaved | None = None,
) -> AsyncIterator[InitialCase]:
    rig, streams, settings, store = initial_inputs
    exchange_peer.serve_rest(rig)
    assert type(rig.clock) is SystemClock
    anchor = rig.clock.now_utc_ns() // NS_PER_MS - 60_000
    interval = exchange_peer.HOUR_MS  # Explicit synthetic peer period.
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
    bootstrap_entered, response_gate = threading.Event(), threading.Event()
    response_gate.set()
    rig.futures.route(
        "/fapi/v1/fundingRate",
        _gate_original_history(
            rig.futures.routes["/fapi/v1/fundingRate"], bootstrap_entered, response_gate
        ),
    )
    original_frame = exchange_peer.synthetic_frame
    emitting = [True]
    quiet_public_data = [False]

    def period_frame(name: str, now_ms: int, counter: int) -> str | None:
        raw = None if quiet_public_data[0] else original_frame(name, now_ms, counter)
        if raw is None or name != "!markPrice@arr@1s":
            return raw
        if not emitting[0]:
            return None
        document = json.loads(raw)
        for mark in document["data"]:
            mark["T"], mark["r"] = anchor + interval, "0.00010000"
        return json.dumps(document)

    with monkeypatch.context() as patch:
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
            runtime = None
            financial = None
            native_clock = None
            case = None
            try:
                assert (await source._bundle.service.calibrate_adapter()).usable_for_signing
                # Measured genuine initial ordering: strict Root CAS intact.
                await source._bundle.market.fetch_instrument_risk(ContractVenue.USD_M)
                await public.hub.start()
                public.hub.watch((BTC.symbol,))
                await source._bundle.metered_rest.fetch_server_time()
                deadline = rig.clock.monotonic_ns() + FUNCTIONAL_NS
                last = None
                while rig.clock.monotonic_ns() < deadline:
                    try:
                        await warm.refresh(BTC, deadline_ns=deadline, max_age_ns=3 * NS_PER_S)
                    except PaperFundingUnavailableError as failure:
                        last = failure
                        await asyncio.sleep(0.02)
                    else:
                        break
                else:
                    raise AssertionError(f"actual original funding unavailable: {last}")
                financial = await asyncio.to_thread(
                    load_native_flat_financial_source,
                    settings,
                    store,
                    source,
                    (BTC,),
                    deadline_ns=rig.clock.monotonic_ns() + FUNCTIONAL_NS,
                )
                # Measured G1: startup preparation consumes mark age.
                # Quiesce its real peer/receiver before the original cut.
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
                    _quiesce_peer_at_original_bootstrap(
                        emitting, bootstrap_entered, response_gate
                    ) as (cuts, entered),
                    observe_original_setup_failure(),
                ):
                    owner = await _start_with_original_peer_drain(
                        runtime, entered, response_gate, source
                    )
                assert len(cuts) == 1
                assert type(owner) is NativePaperRiskRepository
                paper = runtime._paper
                assert type(paper) is PaperRepository
                genesis = await paper.native_flat_history()
                assert len(genesis.latest) == 1
                saved = genesis.latest[0]
                assert saved is not None
                assert saved.transition.operation == "GENESIS"
                # Expected bytes are comparison DATA, never startup authority.
                assert (
                    expected_retained_saved is not None or saved.transition.utc_ns == cuts[0].utc_ns
                )
                assert (
                    expected_retained_saved is None or type(expected_retained_saved) is PaperSaved
                )
                assert expected_retained_saved is None or saved.revision == 1
                assert expected_retained_saved is None or saved.transition.operation_id == "GENESIS"
                assert expected_retained_saved is None or saved.transition.expected_revision == 0
                assert expected_retained_saved is None or (
                    saved.event_id,
                    saved.revision,
                    saved.sequence,
                    saved.audit_sequence,
                ) == (
                    expected_retained_saved.event_id,
                    expected_retained_saved.revision,
                    expected_retained_saved.sequence,
                    expected_retained_saved.audit_sequence,
                )
                assert expected_retained_saved is None or encode_transition(
                    saved.transition
                ) == encode_transition(expected_retained_saved.transition)
                assert expected_retained_saved is None or (
                    saved.transition.utc_ns == expected_retained_saved.transition.utc_ns
                )
                transitions = (
                    None
                    if expected_retained_saved is None
                    else await paper.owner.run(
                        lambda writer: tuple(
                            writer.query(
                                "SELECT event_id FROM event_outbox WHERE kind=? ORDER BY seq",
                                ("PAPER_TRANSITION_V1",),
                            )
                        )
                    )
                )
                assert expected_retained_saved is None or transitions == (
                    (expected_retained_saved.event_id,),
                )
                native_clock = NativePaperClockBundle(parts=parts, runtime=runtime)
                calibrated = await native_clock.service.calibrate_adapter()
                assert calibrated.usable_for_signing
                assert RepositoryClock(owner).now_utc_ns() is not None
                case = InitialCase(
                    runtime,
                    owner,
                    paper,
                    financial,
                    native_clock,
                    wiring,
                    source,
                    warm,
                    emitting,
                    quiet_public_data,
                )
                yield case
            finally:
                quiet_public_data[0] = False
                emitting[0] = True
                try:
                    try:
                        if native_clock is not None:
                            await native_clock.quiesce()
                    finally:
                        if runtime is not None:
                            try:
                                if case is None or case.close_error is None:
                                    await runtime.close()
                                else:
                                    error = case.close_error
                                    with pytest.raises(
                                        type(error), match="^" + re.escape(str(error)) + "$"
                                    ) as caught:
                                        await runtime.close()
                                    assert caught.value is error
                            finally:
                                assert runtime._job.physical_reaped
                        elif financial is not None:
                            financial.close()
                finally:
                    warm.close()


async def physical_census(
    case: InitialCase,
) -> tuple[
    object,
    tuple[tuple[object, ...], ...],
    tuple[tuple[object, ...], ...],
    tuple[tuple[object, ...], ...],
]:
    return await case.paper.owner.run(
        lambda writer: (
            AuditLog(writer, case.paper.owner.clock).verify(),
            tuple(
                writer.query("SELECT seq,kind,event_id,audit_seq FROM event_outbox ORDER BY seq")
            ),
            tuple(writer.query("SELECT * FROM paper_order")),
            tuple(writer.query("SELECT * FROM paper_fill")),
        )
    )


async def fresh_public_peer_then_quiet(case: InitialCase) -> None:
    """Opt-in fake DATA schedule; require a new real published reception first."""
    before = original_bootstrap._actual_native_mark(case.public_source)[1]
    case.peer_quiet[0] = False
    case.peer_emitting[0] = True
    clock = case.paper.owner.clock
    deadline = clock.monotonic_ns() + FUNCTIONAL_NS
    last: PaperFundingUnavailableError | None = None
    while clock.monotonic_ns() < deadline:
        try:
            await case.public_funding.refresh(BTC, deadline_ns=deadline, max_age_ns=3 * NS_PER_S)
        except PaperFundingUnavailableError as error:
            last = error
        else:
            if original_bootstrap._actual_native_mark(case.public_source)[1] > before:
                break
        await asyncio.sleep(0.02)
    else:
        raise AssertionError("no new actual published public mark reception") from last
    case.peer_quiet[0] = True
    # Existing synthetic peer period/drain; no product clock, stamp or budget change.
    await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
    first = original_bootstrap._actual_native_mark(case.public_source)
    await asyncio.sleep(exchange_peer.PUSH_EVERY_S)
    assert original_bootstrap._actual_native_mark(case.public_source) == first


def test_genuine_fresh_s9_active_full_and_current_native_paper_market(  # noqa: PLR0915 -- One real GR1/S9/ACTIVE FULL/native market and physical retirement lifecycle.
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- Keep real owner/FULL/conservation and borrowed transport lifetime together.
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            try:
                await fresh_public_peer_then_quiet(case)
                restored = await case.runtime.restore_initial_risk()
                assert len(restored) == 2
                assert all(row.status is StateStatus.RESTORED for row in restored)
                snapshot = case.owner.read(RiskBook.PAPER)
                assert snapshot is not None
                configuration = case.owner.paper_configuration(RiskBook.PAPER)
                assert type(configuration) is NativePaperConfigurationOwner
                assert configuration.capture().availability is PaperConfigAvailability.UNAVAILABLE
                configuration_source = case.runtime._configuration_load
                assert type(configuration_source) is NativePaperConfiguration
                original_audit = configuration_source.configuration_audit()
                before = await case.paper.native_flat_history()
                census = await physical_census(case)
                root = case.owner._capture_root()
                view = await configuration.activate_initial_async()
                assert view.availability is PaperConfigAvailability.ACTIVE
                assert view.activation is not None
                assert case.owner._capture_root() is root
                assert view.activation.origins.configuration_audit_sequence == original_audit[0]
                assert view.activation.origins.configuration_audit_head == original_audit[1]
                profile = case.financial.policy.instruments[0].profile
                assert view.activation.selection.maker_rate == profile.maker_fee
                assert view.activation.selection.taker_rate == profile.taker_fee
                publication = case.paper._configuration_publication
                assert publication is not None
                assert publication.event_id == view.publication_id
                journal = case.paper._risk
                assert journal is not None
                digest = await case.paper.owner.run(journal.current_digest)
                assert case.owner._digest == digest
                after = await case.paper.native_flat_history()
                assert after.financial == before.financial
                assert after.latest == before.latest
                now_census = await physical_census(case)
                assert now_census[2:] == census[2:]
                assert now_census[1][:-1] == census[1]
                assert len(now_census[1]) == len(census[1]) + 1
                assert now_census[1][-1][2] == view.publication_id
                read = await case.owner.capture_source_async(snapshot.stamp)
                assert read.reservation_ledger == snapshot.ledger
                assert configuration.capture().availability is PaperConfigAvailability.ACTIVE
                case.clock.require_current_metadata()
                original_http = case.clock._transport
                assert type(original_http) is Httpx2Transport
                assert not original_http._closed
                case.peer_quiet[0] = False
                case.peer_emitting[0] = True
                async with case.wiring.paper_runtime(case.clock) as market:
                    source = market.hub._store._source_operations._sink
                    assert type(source) is BinanceMarketSource
                    assert source._bundle is case.clock
                    assert source._controller is case.owner.market_source()
                    assert source._hub_required() is market.hub
                    assert market.clock is case.paper.owner.clock
                    # Original strict publication order, before this new hub starts.
                    await source._bundle.market.fetch_instrument_risk(ContractVenue.USD_M)
                    await market.hub.start()
                    market.hub.watch((BTC.symbol,))
                    await case.clock.metered_rest.fetch_server_time()
                    funding = NativePaperFunding(source, (BTC,))
                    try:
                        deadline = market.clock.monotonic_ns() + FUNCTIONAL_NS
                        while True:
                            try:
                                await funding.refresh(
                                    BTC, deadline_ns=deadline, max_age_ns=3 * NS_PER_S
                                )
                            except PaperFundingUnavailableError:
                                if market.clock.monotonic_ns() >= deadline:
                                    raise
                                await asyncio.sleep(0.02)
                            else:
                                break
                        case.peer_quiet[0] = True
                        await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
                        cut = funding.capture(max_age_ns=3 * NS_PER_S)
                        (forecast,) = cut.forecasts
                        assert (
                            forecast.predicted_rate.as_tuple() == Decimal("0.00010000").as_tuple()
                        )
                        assert forecast.last_rate.as_tuple() == Decimal("-0.0002500").as_tuple()
                        funding.validate(cut, max_age_ns=3 * NS_PER_S)
                        assert case.owner._digest == digest
                        assert (await case.paper.native_flat_history()).financial == after.financial
                        assert (await physical_census(case))[1:] == now_census[1:]
                        current = case.owner.read(RiskBook.PAPER)
                        assert current is not None
                        assert current.states == restored
                        assert current.ledger == snapshot.ledger
                        current_read = await case.owner.capture_source_async(current.stamp)
                        assert current_read.reservation_ledger == current.ledger
                        assert (
                            configuration.capture().availability is PaperConfigAvailability.ACTIVE
                        )
                    finally:
                        funding.close()
                assert not original_http._closed
                case.clock.require_current_metadata()
            finally:
                case.peer_quiet[0] = False
                case.peer_emitting[0] = True

    run_async(scenario())


@contextmanager
def hold_original_publish() -> Iterator[tuple[asyncio.Event, threading.Event]]:
    """Pause ONE original worker entry; no replacement, locals or changed payload."""
    original = PaperRepository._publish_native_decision
    code = original.__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)
    loop = asyncio.get_running_loop()
    entered, release = asyncio.Event(), threading.Event()
    calls = 0

    def started(actual: CodeType, _offset: int) -> None:
        nonlocal calls
        assert actual is code
        calls += 1
        assert calls == 1, "one original publication only"
        loop.call_soon_threadsafe(entered.set)
        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000), "bounded worker observer expired"

    monitor.use_tool_id(tool, "initial-paper-state-original-worker")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield entered, release
    finally:
        release.set()
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert PaperRepository._publish_native_decision is original
        assert tuple(monitor.get_tool(i) for i in range(6)) == before


async def wait_entered(entered: asyncio.Event) -> None:
    await asyncio.wait_for(entered.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)


def test_actual_initial_s9_commits_states_after_gr1_and_replays_same_paper(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await case.paper.native_flat_history()
            snapshot = case.owner.read(RiskBook.PAPER)
            assert snapshot is not None
            assert all(row.status is StateStatus.UNRESTORED for row in snapshot.states)
            census = await physical_census(case)
            restored = await case.runtime.restore_initial_risk()
            assert len(restored) == len(snapshot.states) == 2
            assert all(row.status is StateStatus.RESTORED for row in restored)
            current = case.owner.read(RiskBook.PAPER)
            assert current is not None
            assert current.states == restored
            assert current.stamp.revision == snapshot.stamp.revision + 1
            assert current.ledger == snapshot.ledger
            after = await case.paper.native_flat_history()
            assert after.financial == before.financial
            assert after.latest == before.latest
            assert len((await physical_census(case))[1]) == len(census[1]) + 1
            assert (await physical_census(case))[2:] == census[2:]
            replay = await asyncio.to_thread(case.paper.restore_native_risk)
            graph = decode_paper_root(replay.risk_snapshot).financial
            assert graph.books[0].states == restored
            assert graph.books[0].revision == current.stamp.revision
            assert len(graph.records) == 2
            assert case.owner.paper_guard(RiskBook.PAPER) is None
            with pytest.raises(
                NativePaperFinancialUnavailableError,
                match=r"^PAPER_INITIAL_STATE_PRISTINE_CURRENT_DAY_REQUIRED$",
            ):
                await case.runtime.restore_initial_risk()
            assert (await case.paper.native_flat_history()).financial == after.financial

    run_async(scenario())


def test_actual_missing_actor_never_donates_reconciled_or_publishes_state(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            binding = _CHECK_SOURCE(case.financial).bound[0]
            actors = tuple(binding.venues)
            before = await physical_census(case)
            binding.venues.clear()
            try:
                with pytest.raises(
                    NativePaperFinancialUnavailableError,
                    match=r"^PAPER_INITIAL_STATE_COMPLETE_ACTORS_REQUIRED$",
                ):
                    await case.runtime.restore_initial_risk()
            finally:
                binding.venues.extend(actors)
            assert await physical_census(case) == before
            unchanged = case.owner.read(RiskBook.PAPER)
            assert unchanged is not None
            assert all(row.status is StateStatus.UNRESTORED for row in unchanged.states)
            assert all(
                row.status is StateStatus.RESTORED
                for row in await case.runtime.restore_initial_risk()
            )

    run_async(scenario())


def test_copied_actual_s9_cut_is_refused_on_original_writer_and_original_continues(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            with hold_original_publish() as (entered, release):
                operation = asyncio.create_task(case.runtime.restore_initial_risk())
                try:
                    await wait_entered(entered)
                    binding = _CHECK_SOURCE(case.financial).bound[0]
                    cut = next(iter(binding.initial_cuts))
                    work = next(iter(case.owner._works))
                    copied = copy.copy(cut)
                    with pytest.raises(
                        NativePaperFinancialUnavailableError,
                        match=r"^PAPER_INITIAL_STATE_CUT_OWNER_CHANGED$",
                    ):
                        await case.paper.owner.run(
                            lambda writer: case.financial.initial_state_unit(copied, work, writer)
                        )
                    assert await physical_census(case) == before
                finally:
                    release.set()
                    result = await operation
                assert all(row.status is StateStatus.RESTORED for row in result)

    run_async(scenario())


def test_cancelled_s9_observer_retains_actual_worker_before_full_and_no_state_ack(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            with hold_original_publish() as (entered, release):
                operation = asyncio.create_task(case.runtime.restore_initial_risk())
                try:
                    try:
                        await wait_entered(entered)
                    except BaseException:
                        release.set()
                        await (
                            operation
                        )  # Preserve the actual early failure; never leave its Task unobserved.
                        raise
                    binding = _CHECK_SOURCE(case.financial).bound[0]
                    operation.cancel()
                    await asyncio.sleep(0)
                    assert not operation.done()
                    assert all(venue._lock.locked() for venue in binding.venues)
                finally:
                    release.set()
                with pytest.raises(asyncio.CancelledError):
                    await operation
            assert case.runtime._job.physical_reaped
            error = case.runtime._failure
            assert type(error) is InvalidCommit
            assert str(error) == "native PAPER operation lifetime/root/task changed"
            case.close_error = error
            assert await physical_census(case) == before
            assert not binding.initial_cuts
            assert all(not venue._lock.locked() for venue in binding.venues)

    run_async(scenario())


@pytest.mark.parametrize("mutation", ["replacement", "inplace"])
def test_actual_local_state_tamper_refuses_before_full_and_original_continues(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            binding = _CHECK_SOURCE(case.financial).bound[0]
            venue = binding.venues[0]
            original = venue._state
            assert original is not None
            counter = original.wire_counter
            before = await physical_census(case)
            venue._state = original.model_copy(update={"wire_counter": counter + 1})
            try:
                with pytest.raises(
                    NativePaperFinancialUnavailableError,
                    match=r"^PAPER_INITIAL_STATE_LOCAL_RECONCILIATION_CHANGED$",
                ):
                    await case.runtime.restore_initial_risk()
            finally:
                venue._state = original
            assert await physical_census(case) == before
            with hold_original_publish() as (entered, release):
                operation = asyncio.create_task(case.runtime.restore_initial_risk())
                try:
                    await wait_entered(entered)
                    cut = next(iter(binding.initial_cuts))
                    work = next(iter(case.owner._works))
                    if mutation == "replacement":
                        venue._state = original.model_copy(update={"wire_counter": counter + 1})
                        expected = "PAPER_INITIAL_STATE_ACTOR_CHANGED"
                    else:
                        object.__setattr__(original, "wire_counter", counter + 1)
                        expected = "PAPER_INITIAL_STATE_LOCAL_RECONCILIATION_CHANGED"
                    with pytest.raises(
                        NativePaperFinancialUnavailableError,
                        match="^" + expected + "$",
                    ):
                        await case.paper.owner.run(
                            lambda writer: case.financial.initial_state_unit(cut, work, writer)
                        )
                    assert await physical_census(case) == before
                finally:
                    object.__setattr__(original, "wire_counter", counter)
                    venue._state = original
                    release.set()
                    result = await operation
                assert all(row.status is StateStatus.RESTORED for row in result)

    run_async(scenario())


def test_only_original_bound_financial_policy_clone_qualifies_and_foreign_copy_refuses(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            binding = _CHECK_SOURCE(case.financial).bound[0]
            repository = case.paper.financial
            assert repository is binding.financial
            assert repository is not None
            producer = case.financial.policy
            original = repository.policy
            assert original is binding.financial_policy
            assert original is not producer
            raw = encode_financial(producer)
            assert encode_financial(original) == raw
            foreign = PaperFinancialPolicy.model_validate_json(raw, strict=True)
            assert foreign is not original
            assert foreign is not producer
            ports = case.paper._native_flat_ports
            assert ports is not None
            check_policy = tuple.__getitem__(ports, 2)
            check_policy(case.financial, producer)
            check_policy(case.financial, original)
            before = await physical_census(case)
            with pytest.raises(
                NativePaperFinancialUnavailableError,
                match=r"^PAPER_FINANCIAL_ORIGINAL_POLICY_REQUIRED$",
            ):
                check_policy(case.financial, foreign)
            repository.policy = foreign
            try:
                with pytest.raises(InvalidCommit, match=r"^native PAPER backend lifetime changed$"):
                    check_policy(case.financial, original)
            finally:
                repository.policy = original
            assert await physical_census(case) == before
            check_policy(case.financial, original)
            restored = await case.runtime.restore_initial_risk()
            assert all(row.status is StateStatus.RESTORED for row in restored)

    run_async(scenario())
