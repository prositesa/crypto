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
from pathlib import Path
from time import perf_counter_ns
from types import CodeType, FrameType

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import LoopbackRig, loopback_rig
from tests.unit.ctl import test_market_loopback_hub as exchange_peer
from tests.unit.marketdata.support import run_async
from tests.unit.service import test_native_paper_fresh_bootstrap as original_bootstrap
from tests.unit.service.test_native_paper_financial_source import actual_core
from tests.unit.service.test_native_paper_fresh_bootstrap import (
    BTC,
    FUNCTIONAL_NS,
    _gate_original_history,
    _quiesce_peer_at_original_bootstrap,
    _start_with_original_peer_drain,
)
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.admin.ctl.clock_service import BinanceNativeClockParts
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring, production_market_config
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.config.settings import Settings
from trader.risk.clock_source import ClockSourceView
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import NativePaperRiskRepository, decode_paper_root
from trader.store.audit_db import AuditLog
from trader.store.migrate import paper_database_settings
from trader.store.repos.paper import PaperRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_funding as original_funding
from trader.sys.service.paper_clock import NativePaperClockBundle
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
    OffsetBracketObservation,
    OffsetEstimate,
    SystemClock,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.paper_financial import PaperFinancialPolicy, encode_financial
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
    close_error: BaseException | None = None


type InitialInputs = tuple[
    LoopbackRig, exchange_peer.LoopbackStreams, Settings, ExecutionStoreRuntime
]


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
        "before_usable": before.usable_for_signing,
        "after_usable": after.usable_for_signing,
        "before_offset_present": before.offset_ns is not None,
        "offsets_equal": before.offset_ns == after.offset_ns,
        "before_sample_age_ns": before.sample_age_ns,
        "after_sample_age_ns": after.sample_age_ns,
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
    clause_lines = tuple(range(218, 228))  # Exact frozen original _point guard.
    monitor = sys.monitoring
    before_tools = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before_tools[i] is None)
    start_ns = perf_counter_ns()
    events: list[tuple[str, str, int, int]] = []
    point_calls: dict[int, tuple[int, int, list[int], bool]] = {}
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
        if code is point_code:
            calls += 1
            if calls > 32:
                overflow = True
                return
            frame = sys._getframe(1)
            assert frame.f_code is code
            point_calls[id(frame)] = (threading.get_ident(), calls, [], False)

    def returned(code: CodeType, _offset: int, _value: object) -> None:
        record(code, "RETURN")
        if code is point_code:
            frame = sys._getframe(1)
            assert frame.f_code is code
            row = point_calls.get(id(frame))
            if row is not None:
                point_calls[id(frame)] = (*row[:3], True)

    def line_seen(code: CodeType, line: int) -> None:
        nonlocal overflow
        assert code is point_code
        if line not in clause_lines:
            return
        frame = sys._getframe(1)
        assert frame.f_code is code
        row = point_calls.get(id(frame))
        if row is None or row[0] != threading.get_ident() or len(row[2]) >= 10:
            overflow = True
            return
        row[2].append(line)

    monitor.use_tool_id(tool, "initial-s9-bounded-setup-failure")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        assert monitor.register_callback(tool, monitor.events.LINE, line_seen) is None
        for code in codes:
            mask = monitor.events.PY_START | monitor.events.PY_RETURN
            if code is point_code:
                mask |= monitor.events.LINE
            monitor.set_local_events(tool, code, mask)
        try:
            yield
        except BaseException as error:
            caught_ns = perf_counter_ns() - start_ns
            point: dict[str, object] = {"grade": "UNKNOWN", "reason": "no exact failed point"}
            tb = error.__traceback__
            while tb is not None:
                frame = tb.tb_frame
                if (
                    frame.f_code is point_code
                    and tb.tb_lineno == 229
                    and type(error) is PaperFundingUnavailableError
                    and error.args == ("PAPER_FUNDING_OWNED_CLOCK_UNAVAILABLE",)
                ):
                    row = point_calls.get(id(frame))
                    if (
                        not overflow
                        and row is not None
                        and not row[3]
                        and row[2]
                        and tuple(row[2]) == clause_lines[: len(row[2])]
                    ):
                        point = {
                            "grade": "MATCHED_ORIGINAL_FAILED_FRAME",
                            "thread": row[0],
                            "call": row[1],
                            "clause_line": row[2][-1],
                            "clause_index": len(row[2]) - 1,
                            "stored": _stored_point_flags(frame),
                        }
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
        for event in (monitor.events.PY_START, monitor.events.PY_RETURN, monitor.events.LINE):
            monitor.register_callback(tool, event, None)
        monitor.free_tool_id(tool)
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
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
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

    def period_frame(name: str, now_ms: int, counter: int) -> str | None:
        raw = original_frame(name, now_ms, counter)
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
                assert saved.transition.utc_ns == cuts[0].utc_ns
                native_clock = NativePaperClockBundle(parts=parts, runtime=runtime)
                calibrated = await native_clock.service.calibrate_adapter()
                assert calibrated.usable_for_signing
                assert RepositoryClock(owner).now_utc_ns() is not None
                case = InitialCase(runtime, owner, paper, financial, native_clock)
                yield case
            finally:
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
