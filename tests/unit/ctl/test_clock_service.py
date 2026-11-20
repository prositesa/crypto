"""Native Binance clock bootstrap, fixed source and resource ownership.

Scripted transports perform the real request/parse/probe/CAS pipeline. Real tasks
exercise task-local ownership; no actual network, source authentication, old
runtime-hook closure, current ENTRY or durable restoration is claimed.
"""

import asyncio
import sys
from collections.abc import Coroutine
from dataclasses import dataclass, replace
from datetime import datetime
from fractions import Fraction
from typing import TYPE_CHECKING, Any, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read import fixtures
from tests.unit.binance_read.scripted import ScriptedTransport, query_of, response
from tests.unit.binance_read.scripted_session import ScriptedSessionTransport
from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.risk.test_memory_store import _case, _unit
from trader.adapters.base.transport import (
    Deadlines,
    HttpRequest,
    HttpResponse,
    HttpSession,
    Secret,
    TransportFault,
)
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import ReadCredentials, default_budgets
from trader.adapters.binance.endpoints import ACCOUNT_CONFIG, HostKind
from trader.admin.ctl import clock_service as native
from trader.admin.ctl.clock_service import (
    BinanceClockBundle,
    build_binance_clock_bundle,
)
from trader.risk.durable_repository import DurableRiskRepository
from trader.risk.memory_store import Committed
from trader.store import core_database_settings
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.execution_bootstrap import restore_durable_binance_clock_bundle
from trader_domain.clock import (
    ClockOffsetPolicy,
    ClockOffsetState,
    ClockOffsetUnavailableError,
    ManualClock,
    OffsetEstimate,
    OffsetReason,
    TimeSourceError,
)
from trader_domain.clock_service import ClockRefreshResult, OwnedClockRound, OwnedRoundStop
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.outcomes import ExchangeReadError
from trader_domain.risk_reservations import empty_ledger
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path


MS = 1_000_000
UTC = 1_700_000_000_000 * MS
ORIGIN = "https://clock.example.invalid"
TIME = "/fapi/v1/time"
BOUND = 10


class CountedClock(ManualClock):
    """Keep literal native read order; advance remains explicitly scripted."""

    def __init__(self, utc: int = UTC) -> None:
        super().__init__(utc, start_monotonic_ns=1_000_000_000)
        self.forbid = False
        self.trace: list[str] = []

    def _note(self, name: str) -> None:
        assert not self.forbid, "construction must not read a clock"
        self.trace.append(name)

    def monotonic_ns(self) -> int:
        """Read the actual explicit scalar."""
        self._note("M")
        return super().monotonic_ns()

    def now_utc_ns(self) -> int:
        """Read the actual explicit scalar."""
        self._note("U")
        return super().now_utc_ns()

    def now_utc(self) -> datetime:
        """No convenience datetime read belongs in these native clock operations."""
        raise AssertionError("unexpected datetime clock read")


@dataclass
class Parts:
    """Explicit native borrowed collaborators; no repository has been built yet."""

    clock: CountedClock
    transport: ScriptedTransport
    settings: BinanceReadSettings
    budgets: dict[HostKind, Any]


class RecordingKey:
    """Synthetic test signing port; RequestSigner itself remains actual."""

    def __init__(self) -> None:
        self.calls: list[bytes] = []

    def sign(self, payload: bytes) -> str:
        """Record a synthetic public test request without any real credential."""
        self.calls.append(payload)
        return "synthetic-signature"


def _parts(*, sessions: bool = False, count: int = 3, utc: int = UTC) -> Parts:
    clock = CountedClock(utc)
    transport: ScriptedTransport
    if sessions:
        transport = ScriptedSessionTransport(
            clock, uplink_ns=10 * MS, downlink_ns=10 * MS, setup_ns=40 * MS
        )
    else:
        transport = ScriptedTransport(clock, uplink_ns=10 * MS, downlink_ns=10 * MS)
    transport.respond_time()
    settings = BinanceReadSettings(
        futures_origin=ORIGIN,
        clock_policy=ClockOffsetPolicy(sample_count=count),
        sync_clock_on_connect=False,
    )
    return Parts(clock, transport, settings, dict(default_budgets(settings, clock)))


def _args(parts: Parts) -> dict[str, Any]:
    return {
        "settings": parts.settings,
        "transport": parts.transport,
        "clock": parts.clock,
        "budgets": parts.budgets,
        "states": (),
        "ledgers": (),
    }


def _bundle(parts: Parts) -> BinanceClockBundle:
    return BinanceClockBundle(**_args(parts))


def _run[T](coroutine: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(coroutine)


def _credentials() -> tuple[ReadCredentials, RecordingKey]:
    key = RecordingKey()
    return ReadCredentials(signing_key=key, api_key=Secret("SYNTHETIC_CLOCK_SERVICE_KEY")), key


def _script(
    parts: Parts, outcomes: list[str], bundle: BinanceClockBundle | None = None
) -> list[str]:
    seen: list[str] = []

    def answer(_request: HttpRequest) -> HttpResponse:
        assert len(seen) < len(outcomes), "unexpected extra physical attempt/retry"
        mode = outcomes[len(seen)]
        seen.append(mode)
        if mode == "failure":
            return response(b"", status=503)
        if mode == "abort":
            return response(fixtures.error_body(-1003), status=429)
        if mode == "reject":
            parts.clock.step_utc_ns(50 * MS)
        if mode == "stale":
            assert bundle is not None
            bundle.service.invalidate()
        return response(fixtures.time_body(parts.clock.now_utc_ns() // MS))

    parts.transport.on(TIME, answer)
    return seen


def _financial_projection(bundle: BinanceClockBundle) -> tuple[object, ...]:
    repo = bundle.repository
    root = repo._capture_root()
    return (
        {book: repo.read(book) for book in root.books},
        {key: repo.lookup(value.request) for key, value in root.receipts.items()},
        {key: repo.load_context(key) for key in root.contexts},
        tuple(root.records),
    )


@pytest.mark.parametrize("factory", [False, True])
def test_complete_native_construction_reads_nothing_and_creates_no_resources(
    *, factory: bool
) -> None:
    parts = _parts(sessions=True)
    parts.clock.trace.clear()
    parts.clock.forbid = True
    bundle = build_binance_clock_bundle(**_args(parts)) if factory else _bundle(parts)
    assert parts.clock.trace == []
    assert parts.transport.requests == []
    assert isinstance(parts.transport, ScriptedSessionTransport)
    assert parts.transport.sessions == []
    assert parts.transport.opened_origins == []
    assert not parts.transport.closed
    assert bundle.repository.is_durable() is False
    assert bundle.repository._capture_root().books == {}
    assert bundle.service.source is VenueId.BINANCE
    view = bundle.repository.clock_source().capture()
    assert view.snapshot.samples == ()
    assert view.snapshot.invalidated is False
    assert bundle.exchange_time is bundle.service.exchange_time
    with pytest.raises(RuntimeError):
        BinanceClockBundle.__init__(bundle, **_args(parts))
    assert parts.transport.requests == []
    assert not parts.transport.closed


@pytest.mark.parametrize(
    "missing", ["settings", "transport", "clock", "budgets", "states", "ledgers"]
)
def test_every_factory_dependency_is_required(missing: str) -> None:
    parts = _parts()
    values = _args(parts)
    values.pop(missing)
    with pytest.raises(TypeError):
        build_binance_clock_bundle(**values)
    assert not parts.transport.requests


@pytest.mark.parametrize(
    "donation", ["repository", "controller", "estimator", "metered_rest", "source"]
)
def test_no_external_owner_history_or_meter_can_be_donated(donation: str) -> None:
    parts = _parts()
    values = {**_args(parts), donation: object()}
    with pytest.raises(TypeError):
        build_binance_clock_bundle(**values)
    assert not parts.transport.requests


@pytest.mark.parametrize(
    "forgery",
    [
        "settings-missing",
        "settings-paired",
        "settings-extra",
        "settings-bool",
        "origin-normalized",
        "policy-missing",
        "policy-paired",
        "policy-fraction",
    ],
)
def test_original_settings_and_nested_policy_refuse_repair_or_coercion(forgery: str) -> None:
    parts = _parts()
    if forgery in {"settings-missing", "settings-paired"}:
        parts.settings.__dict__.pop("recv_window_ms")
        if forgery == "settings-paired":
            parts.settings.__pydantic_fields_set__.discard("recv_window_ms")
    elif forgery == "settings-extra":
        parts.settings.__dict__["unknown_original"] = 1
    elif forgery == "settings-bool":
        parts.settings.__dict__["connect_ms"] = True
    elif forgery == "origin-normalized":
        parts.settings.__dict__["futures_origin"] = "https://CLOCK.example.invalid/"
    elif forgery in {"policy-missing", "policy-paired"}:
        parts.settings.clock_policy.__dict__.pop("max_uncertainty_ms")
        if forgery == "policy-paired":
            parts.settings.clock_policy.__pydantic_fields_set__.discard("max_uncertainty_ms")
    else:
        parts.settings.clock_policy.__dict__["degraded_fraction"] = Fraction(1, 2)
    parts.clock.trace.clear()
    with pytest.raises((TypeError, ValueError)):
        _bundle(parts)
    assert parts.clock.trace == []
    assert not parts.transport.requests
    assert not parts.transport.closed


def test_native_associations_and_caller_mutation_do_not_replace_owned_settings_or_pool() -> None:
    parts = _parts()
    bundle = _bundle(parts)
    kept = dict(parts.budgets)
    assert bundle.market._client.budgets[HostKind.FUTURES] is kept[HostKind.FUTURES]
    assert bundle.market._client.budgets[HostKind.COIN_M] is kept[HostKind.FUTURES]
    assert bundle.metered_rest._inner is bundle.market
    assert bundle.metered_rest._window is bundle.rtt_window
    policy = bundle.service.policy
    parts.settings.__dict__["recv_window_ms"] = 999
    parts.settings.clock_policy.__dict__["sample_count"] = 1
    policy.__dict__["sample_count"] = 2
    parts.budgets.clear()
    report = _run(bundle.service.refresh_round())
    assert report.attempted == report.installed == 3
    assert bundle.service.policy.sample_count == 3
    assert set(bundle.market._client.budgets) == set(HostKind)
    credentials, key = _credentials()
    signed = bundle.new_signed_read_client(credentials=credentials)
    assert signed is not bundle.market._client
    assert signed.budgets[HostKind.FUTURES] is kept[HostKind.FUTURES]
    assert signed.budgets[HostKind.COIN_M] is kept[HostKind.FUTURES]
    assert key.calls == []
    parts.transport.on(ACCOUNT_CONFIG.path, response(fixtures.account_config_body()))
    _run(signed.get(ACCOUNT_CONFIG))
    assert query_of(parts.transport.requests[-1])["recvWindow"] == "5000"


def test_actual_fixed_sync_provider_installs_once_without_session_or_bootstrap_recursion() -> None:
    parts = _parts(sessions=True)
    bundle = _bundle(parts)
    result = _run(bundle.service.refresh_once())
    assert result is ClockRefreshResult.INSTALLED
    assert len(parts.transport.requests) == 1
    assert parts.transport.requests[0].query == ()
    assert parts.transport.requests[0].headers == ()
    assert isinstance(parts.transport, ScriptedSessionTransport)
    assert parts.transport.sessions == []
    assert bundle.metered_rest.samples == 1
    held = bundle.repository.clock_source().capture().snapshot.samples
    assert len(held) == 1
    assert held[0].rtt_ns == 20 * MS
    assert held[0].uncertainty_ns == (20 * MS + MS) // 2
    assert bundle.service.estimate() == bundle.exchange_time.estimate()


@pytest.mark.parametrize("outcome", ["stale", "reject", "failure"])
def test_physical_success_is_metered_once_even_when_candidate_does_not_install(
    outcome: str,
) -> None:
    parts = _parts(count=1)
    bundle = _bundle(parts)
    _script(parts, [outcome], bundle)
    if outcome == "reject":
        report = _run(bundle.service.refresh_round())
        assert report.rejected == 1
        assert report.installed == 0
    elif outcome == "failure":
        with pytest.raises(TimeSourceError) as caught:
            _run(bundle.service.refresh_once())
        assert isinstance(caught.value.__cause__, MarketRestError)
        assert caught.value.__cause__.fault is MarketRestFault.SERVER_ERROR
    else:
        assert _run(bundle.service.refresh_once()) is ClockRefreshResult.STALE
    assert bundle.metered_rest.samples == (0 if outcome == "failure" else 1)
    assert len(parts.transport.requests) == 1
    assert bundle.repository.clock_source().capture().snapshot.samples == ()


def test_direct_controller_still_uses_fixed_bound_standalone_sync_path() -> None:
    parts = _parts()
    bundle = _bundle(parts)
    result = _run(bundle.repository.clock_source().probe_once())
    assert type(result).__name__ == "ClockProbeInstalled"
    assert len(parts.transport.requests) == bundle.metered_rest.samples == 1


@pytest.mark.parametrize("sessions", [False, True])
def test_calibration_preserves_optional_warmup_and_never_adds_quality_rtt(
    *, sessions: bool
) -> None:
    parts = _parts(sessions=sessions)
    bundle = _bundle(parts)
    seen: list[int] = []

    def answer(_request: HttpRequest) -> HttpResponse:
        seen.append(1)
        warm = sessions and len(seen) == 1
        now = parts.clock.now_utc_ns() // MS
        return response(fixtures.time_body(now + (7_000_000 if warm else 0)))

    parts.transport.on(TIME, answer)
    estimate = _run(bundle.service.calibrate_adapter())
    held = bundle.repository.clock_source().capture().snapshot.samples
    assert len(parts.transport.requests) == 3 + int(sessions)
    assert len(held) == 3
    assert estimate.samples_held == 3
    assert bundle.metered_rest.samples == 0
    assert parts.budgets[HostKind.FUTURES].snapshot().own_in_window == 3 + int(sessions)
    for sample in held:
        assert sample.rtt_ns == 20 * MS
        assert abs(sample.offset_ns) <= sample.uncertainty_ns
    if sessions:
        assert isinstance(parts.transport, ScriptedSessionTransport)
        assert parts.transport.cold_flags == [True, False, False, False]
        assert [session.closed for session in parts.transport.sessions] == [True]
    assert not parts.transport.closed


@pytest.mark.parametrize(
    ("outcomes", "count", "expected", "stop"),
    [
        (
            ["failure", "reject", "failure", "reject", "failure"],
            8,
            (5, 0, 0, 3, 2),
            OwnedRoundStop.FAILURE_LIMIT,
        ),
        (["failure", "good", "failure", "failure"], 4, (4, 1, 0, 3, 0), OwnedRoundStop.COMPLETE),
        (["abort"], 1, (1, 0, 0, 1, 0), OwnedRoundStop.SOURCE_ABORT),
        (["failure", "failure", "abort"], 3, (3, 0, 0, 3, 0), OwnedRoundStop.SOURCE_ABORT),
        (["failure", "failure", "failure"], 3, (3, 0, 0, 3, 0), OwnedRoundStop.FAILURE_LIMIT),
        (["stale"], 1, (1, 0, 1, 0, 0), OwnedRoundStop.OWNER_CHANGED),
        (["good"], 1, (1, 1, 0, 0, 0), OwnedRoundStop.COMPLETE),
    ],
)
def test_literal_round_partition_failure_streak_and_overlapping_stop_precedence(
    outcomes: list[str], count: int, expected: tuple[int, ...], stop: OwnedRoundStop
) -> None:
    parts = _parts(count=count)
    bundle = _bundle(parts)
    seen = _script(parts, outcomes, bundle)
    report = _run(bundle.service.refresh_round())
    assert (
        report.attempted,
        report.installed,
        report.stale_candidates,
        report.failed,
        report.rejected,
    ) == expected
    assert report.stop is stop
    assert seen == outcomes
    assert not hasattr(report, "accepted")
    assert (
        report.attempted
        == report.installed + report.stale_candidates + report.failed + report.rejected
    )
    assert report.estimate == bundle.service.estimate()


@pytest.mark.parametrize("mode", ["rate", "good", "stale", "all-failed"])
def test_actual_warmup_last_error_distinguishes_no_candidate_from_valid_stale(mode: str) -> None:
    parts = _parts(sessions=True, count=1)
    bundle = _bundle(parts)
    calls = 0

    def answer(_request: HttpRequest) -> HttpResponse:
        nonlocal calls
        calls += 1
        if calls == 1:
            return (
                response(fixtures.error_body(-1003), status=429)
                if mode == "rate"
                else response(b"warmup-error", status=503)
            )
        if mode == "all-failed":
            return response(b"candidate-error", status=502)
        if mode == "stale":
            bundle.service.invalidate()
        return response(fixtures.time_body(parts.clock.now_utc_ns() // MS))

    parts.transport.on(TIME, answer)
    if mode in {"rate", "all-failed"}:
        with pytest.raises(ExchangeReadError) as caught:
            _run(bundle.service.calibrate_adapter())
        assert caught.value.outcome.http_status == (429 if mode == "rate" else 502)
    else:
        estimate = _run(bundle.service.calibrate_adapter())
        if mode == "stale":
            assert estimate.state is ClockOffsetState.NO_TRADE
            assert estimate.reasons == (OffsetReason.INVALIDATED,)
        else:
            assert estimate.usable_for_signing
    assert calls == (1 if mode == "rate" else 2)
    assert bundle.metered_rest.samples == 0
    assert isinstance(parts.transport, ScriptedSessionTransport)
    assert [session.closed for session in parts.transport.sessions] == [True]


def test_read_facade_uses_actual_negative_nanosecond_sample_and_native_rounding() -> None:
    parts = _parts(count=1, utc=10_500_001)
    parts.transport.uplink_ns = parts.transport.downlink_ns = 0
    parts.transport.on(TIME, response(fixtures.time_body(10)))
    bundle = _bundle(parts)
    assert _run(bundle.service.refresh_once()) is ClockRefreshResult.INSTALLED
    sample = bundle.repository.clock_source().capture().snapshot.samples[0]
    assert sample.offset_ns == -1
    assert sample.uncertainty_ns == 500_000
    parts.clock.trace.clear()
    assert bundle.exchange_time.corrected_utc_ns() == 10_500_000
    assert parts.clock.trace == ["M", "U", "U"]
    parts.clock.trace.clear()
    assert bundle.exchange_time.signing_timestamp_ms() == 10
    assert parts.clock.trace == ["M", "U", "U"]
    reading = bundle.market._exchange_now()
    assert reading.now_ms == 10
    assert reading.uncertainty_ms == 1
    assert parts.clock.now_utc_ns() // MS + sample.offset_ns // MS == 9
    bundle.service.invalidate()
    with pytest.raises(ClockOffsetUnavailableError):
        bundle.exchange_time.corrected_utc_ns()


def test_distinct_signed_client_uses_actual_owner_without_mutating_unsigned_raw_client() -> None:
    parts = _parts(count=1)
    bundle = _bundle(parts)
    credentials, key = _credentials()
    before = len(parts.transport.requests)
    parts.clock.forbid = True
    signed = bundle.new_signed_read_client(credentials=credentials)
    parts.clock.forbid = False
    assert key.calls == []
    assert len(parts.transport.requests) == before
    assert signed is not bundle.market._client
    for host in HostKind:
        assert signed.budgets[host] is bundle.market._client.budgets[host]
    parts.transport.on(ACCOUNT_CONFIG.path, response(fixtures.account_config_body()))
    with pytest.raises(ExchangeReadError):
        _run(signed.get(ACCOUNT_CONFIG))
    assert len(parts.transport.requests) == before
    assert _run(bundle.service.refresh_once()) is ClockRefreshResult.INSTALLED
    estimate = bundle.exchange_time.estimate()
    assert estimate.offset_ns is not None
    assert estimate.uncertainty_ns is not None
    expected_timestamp = (
        parts.clock.now_utc_ns() + estimate.offset_ns - estimate.uncertainty_ns
    ) // MS
    _run(signed.get(ACCOUNT_CONFIG))
    assert key.calls
    assert query_of(parts.transport.requests[-1])["timestamp"] == str(expected_timestamp)
    parts.transport.on(ACCOUNT_CONFIG.path, response(fixtures.error_body(-1021), status=400))
    with pytest.raises(ExchangeReadError):
        _run(signed.get(ACCOUNT_CONFIG))
    assert bundle.repository.clock_source().capture().snapshot.invalidated
    assert bundle.market._client._signer is None


def _operation(bundle: BinanceClockBundle, name: str) -> Coroutine[Any, Any, object]:
    if name == "once":
        return bundle.service.refresh_once()
    if name == "round":
        return bundle.service.refresh_round()
    if name == "calibration":
        return bundle.service.calibrate_adapter()
    assert name == "direct"
    return bundle.repository.clock_source().probe_once()


def _immediate_refusal(coroutine: Coroutine[Any, Any, object]) -> None:
    """Actually enter the async body in the current real task, without waiting on itself."""
    try:
        with pytest.raises(RuntimeError):
            coroutine.send(None)
    finally:
        coroutine.close()


def test_bootstrap_and_once_only_bindings_refuse_early_use_without_transport() -> None:
    parts = _parts()
    bundle = _bundle(parts)
    provider = native._Provider()
    cell = native._InvalidationCell()
    with pytest.raises(RuntimeError):
        _run(provider.server_time_ms())
    with pytest.raises(RuntimeError):
        cell.invalidate()
    provider.bind(bundle.repository.clock_source(), bundle.metered_rest)
    cell.bind(bundle.repository.clock_source())
    with pytest.raises(RuntimeError):
        provider.bind(bundle.repository.clock_source(), bundle.metered_rest)
    with pytest.raises(RuntimeError):
        cell.bind(bundle.repository.clock_source())
    partial = object.__new__(BinanceClockBundle)
    partial._ready = False
    for attribute in (
        "repository",
        "service",
        "exchange_time",
        "market",
        "metered_rest",
        "rtt_window",
    ):
        with pytest.raises(RuntimeError):
            getattr(partial, attribute)
    credentials, _key = _credentials()
    with pytest.raises(RuntimeError):
        partial.new_signed_read_client(credentials=credentials)
    assert not parts.transport.requests
    assert not parts.transport.closed


@pytest.mark.parametrize("kind", ["missing", "string-key", "different-futures"])
def test_native_budget_graph_cannot_silently_create_or_split_the_futures_pool(kind: str) -> None:
    parts = _parts()
    values = _args(parts)
    budgets: dict[Any, Any] = dict(parts.budgets)
    if kind == "missing":
        budgets.pop(HostKind.COIN_M)
    elif kind == "string-key":
        value = budgets.pop(HostKind.FUTURES)
        budgets[HostKind.FUTURES.value] = value
    else:
        budgets[HostKind.COIN_M] = default_budgets(parts.settings, parts.clock)[HostKind.FUTURES]
    values["budgets"] = budgets
    with pytest.raises((TypeError, ValueError)):
        BinanceClockBundle(**values)
    assert not parts.transport.requests
    assert not parts.transport.closed


def test_genuine_financial_publication_during_http_makes_actual_sample_stale() -> None:
    parts = _parts(count=1)
    case = _case()
    bundle = BinanceClockBundle(
        **{**_args(parts), "states": (case[3],), "ledgers": (empty_ledger(case[0].book),)}
    )
    prepared = _unit(bundle.repository, case)

    async def scenario() -> None:
        parts.transport.hold = asyncio.Event()
        parts.transport.arrived = asyncio.Event()
        pending = asyncio.create_task(bundle.service.refresh_once())
        try:
            await asyncio.wait_for(parts.transport.arrived.wait(), BOUND)
            winner = bundle.repository.commit(prepared)
            assert isinstance(winner, Committed)
            winner_root = bundle.repository._capture_root()
            winner_projection = _financial_projection(bundle)
            parts.transport.hold.set()
            assert await asyncio.wait_for(pending, BOUND) is ClockRefreshResult.STALE
            assert bundle.repository._capture_root() is winner_root
            assert _financial_projection(bundle) == winner_projection
            assert bundle.repository.lookup(prepared.request) == winner.receipt
            assert bundle.repository.clock_source().capture().snapshot.samples == ()
        finally:
            if not pending.done():
                pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)

    _run(scenario())
    assert len(parts.transport.requests) == bundle.metered_rest.samples == 1


def test_invalidation_does_not_wait_for_measurement_and_sample_cannot_resurrect_history() -> None:
    parts = _parts(count=1)
    bundle = _bundle(parts)
    assert _run(bundle.service.refresh_once()) is ClockRefreshResult.INSTALLED

    async def scenario() -> None:
        parts.transport.hold = asyncio.Event()
        parts.transport.arrived = asyncio.Event()
        pending = asyncio.create_task(bundle.service.refresh_once())
        try:
            await asyncio.wait_for(parts.transport.arrived.wait(), BOUND)
            bundle.service.invalidate()
            invalidated = bundle.repository._capture_root()
            assert bundle.service.estimate().reasons == (OffsetReason.INVALIDATED,)
            parts.transport.hold.set()
            assert await asyncio.wait_for(pending, BOUND) is ClockRefreshResult.STALE
            assert bundle.repository._capture_root() is invalidated
            assert bundle.repository.clock_source().capture().snapshot.samples == ()
        finally:
            if not pending.done():
                pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)

    _run(scenario())


@pytest.mark.parametrize("operation", ["once", "round", "calibration", "direct"])
@pytest.mark.parametrize("phase", ["warmup", "measured"])
def test_inherited_real_child_cannot_borrow_parent_adapter_context(
    monkeypatch: pytest.MonkeyPatch, operation: str, phase: str
) -> None:
    parts = _parts(sessions=True, count=1)
    bundle = _bundle(parts)
    assert isinstance(parts.transport, ScriptedSessionTransport)
    original_open = parts.transport.open_session
    # The counters live in one mutable record shared with the session wrapper.
    state = {"checked": False, "calls": 0}

    def open_session(origin: str) -> HttpSession:
        session = original_open(origin)
        original_send = session.send

        async def send(request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
            state["calls"] += 1
            if state["calls"] == (1 if phase == "warmup" else 2):
                state["checked"] = True
                before = len(parts.transport.requests)
                child = asyncio.create_task(_operation(bundle, operation))
                with pytest.raises(RuntimeError):
                    await asyncio.wait_for(child, BOUND)
                assert len(parts.transport.requests) == before
            return await original_send(request, deadlines)

        monkeypatch.setattr(session, "send", send)
        return session

    monkeypatch.setattr(parts.transport, "open_session", open_session)
    assert _run(bundle.service.calibrate_adapter()).usable_for_signing
    assert state["checked"] is True
    assert len(parts.transport.requests) == 2
    assert len(parts.transport.sessions) == 1
    assert parts.transport.sessions[0].closed
    assert bundle.metered_rest.samples == 0


def test_facade_estimate_is_detached_and_corrected_time_consumes_later_extra_utc(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parts = _parts(count=1)
    bundle = _bundle(parts)
    assert _run(bundle.service.refresh_once()) is ClockRefreshResult.INSTALLED
    observed = bundle.service.estimate()
    expected_offset = observed.offset_ns
    assert expected_offset is not None
    object.__setattr__(observed, "offset_ns", 999_999_999)
    assert bundle.exchange_time.estimate().offset_ns == expected_offset
    original_utc = parts.clock.now_utc_ns
    native_now = original_utc()
    reads = 0

    def later_utc() -> int:
        nonlocal reads
        reads += 1
        return original_utc() + (7 * MS if reads == 2 else 0)

    monkeypatch.setattr(parts.clock, "now_utc_ns", later_utc)
    parts.clock.trace.clear()
    assert bundle.exchange_time.corrected_utc_ns() == native_now + 7 * MS + expected_offset
    assert reads == 2
    assert parts.clock.trace == ["M", "U", "U"]


@pytest.mark.parametrize("outer", ["once", "calibration"])
@pytest.mark.parametrize("nested", ["once", "round", "calibration", "direct"])
def test_actual_setup_marker_precedes_callback_capable_setup_and_prevents_self_deadlock(
    outer: str, nested: str
) -> None:
    parts = _parts(sessions=True, count=1)
    bundle = _bundle(parts)
    # A local PY_START monitor on the original code enters the setup boundary
    # without changing any instance, class or module binding.
    owner = native._Provider if outer == "once" else native._BinanceClockService
    code = vars(owner)["activate" if outer == "once" else "_open_session"].__code__
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index in range(6) if tools[index] is None)
    starts = [0]

    def check() -> None:
        assert asyncio.current_task() is not None
        before = len(parts.transport.requests)
        _immediate_refusal(_operation(bundle, nested))
        assert len(parts.transport.requests) == before

    def entered(actual: object, _offset: int) -> None:
        assert actual is code
        starts[0] += 1
        if starts[0] == 1:
            check()

    monitor.use_tool_id(tool, "clock-setup-marker-original-start")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        result = _run(_operation(bundle, outer))
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
    assert tuple(monitor.get_tool(index) for index in range(6)) == tools
    # Exactly one actual setup entry: every nested operation refused before it.
    assert starts[0] == 1
    if outer == "once":
        assert result is ClockRefreshResult.INSTALLED
    else:
        assert isinstance(result, OffsetEstimate)
        assert result.usable_for_signing
    assert len(parts.transport.requests) == (1 if outer == "once" else 2)


@pytest.mark.parametrize("cancel", [False, True])
def test_session_close_failure_resets_context_and_releases_lease_for_next_actual_sync_probe(
    monkeypatch: pytest.MonkeyPatch, *, cancel: bool
) -> None:
    parts = _parts(sessions=True, count=1)
    bundle = _bundle(parts)
    assert isinstance(parts.transport, ScriptedSessionTransport)
    original_open = parts.transport.open_session
    error = (
        asyncio.CancelledError("synthetic close cancellation")
        if cancel
        else RuntimeError("synthetic close failure")
    )

    def open_session(origin: str) -> HttpSession:
        session = original_open(origin)
        original_close = session.aclose

        async def close() -> None:
            await original_close()
            raise error

        monkeypatch.setattr(session, "aclose", close)
        return session

    monkeypatch.setattr(parts.transport, "open_session", open_session)

    async def scenario() -> None:
        with pytest.raises(type(error)) as caught:
            await bundle.service.calibrate_adapter()
        assert caught.value is error
        assert bundle.repository.clock_source().capture().snapshot.samples
        assert (
            await asyncio.wait_for(bundle.service.refresh_once(), BOUND)
            is ClockRefreshResult.INSTALLED
        )

    _run(scenario())
    assert len(parts.transport.requests) == 3
    assert len(parts.transport.sessions) == 1
    assert parts.transport.sessions[0].closed
    assert bundle.metered_rest.samples == 1
    assert not parts.transport.closed


@pytest.mark.parametrize("cancel", [False, True])
def test_session_close_failure_never_replaces_the_calibration_error_in_flight(
    monkeypatch: pytest.MonkeyPatch, *, cancel: bool
) -> None:
    """Mutant: re-raise every close failure; the close error then replaces the 429."""
    parts = _parts(sessions=True, count=1)
    bundle = _bundle(parts)
    service = cast("native._BinanceClockService", bundle.service)
    assert isinstance(parts.transport, ScriptedSessionTransport)
    original_open = parts.transport.open_session
    close_error = (
        asyncio.CancelledError("synthetic close cancellation")
        if cancel
        else RuntimeError("synthetic close failure")
    )
    closes: list[HttpSession] = []

    def open_session(origin: str) -> HttpSession:
        session = original_open(origin)
        original_close = session.aclose

        async def close() -> None:
            closes.append(session)
            await original_close()
            raise close_error

        monkeypatch.setattr(session, "aclose", close)
        return session

    monkeypatch.setattr(parts.transport, "open_session", open_session)
    parts.transport.on(TIME, response(fixtures.error_body(-1003), status=429))

    async def scenario() -> None:
        with pytest.raises(ExchangeReadError) as caught:
            await bundle.service.calibrate_adapter()
        assert caught.value.outcome.http_status == 429
        notes = [
            note
            for note in getattr(caught.value, "__notes__", ())
            if note.startswith("CLOCK_SESSION_CLOSE_SECONDARY:")
        ]
        assert notes == [f"CLOCK_SESSION_CLOSE_SECONDARY:{type(close_error).__name__}"]
        assert len(closes) == 1
        assert service._provider._operation.get() is None
        assert service._provider._reading.get() is False

    _run(scenario())
    assert len(parts.transport.requests) == 1
    assert len(parts.transport.sessions) == 1
    assert parts.transport.sessions[0].closed
    assert bundle.repository.clock_source().capture().snapshot.samples == ()
    assert not parts.transport.closed


def _handled_caller_error() -> None:
    raise LookupError("synthetic error the caller has already handled")


@pytest.mark.parametrize("cancel", [False, True])
def test_session_close_failure_after_success_propagates_inside_a_callers_handler(
    monkeypatch: pytest.MonkeyPatch, *, cancel: bool
) -> None:
    """Mutant: read the in-flight error with sys.exception(); the caller's handled
    LookupError then counts as in flight and this round's close failure is lost."""
    parts = _parts(sessions=True, count=1)
    bundle = _bundle(parts)
    assert isinstance(parts.transport, ScriptedSessionTransport)
    original_open = parts.transport.open_session
    error = (
        asyncio.CancelledError("synthetic close cancellation")
        if cancel
        else RuntimeError("synthetic close failure")
    )

    def open_session(origin: str) -> HttpSession:
        session = original_open(origin)
        original_close = session.aclose

        async def close() -> None:
            await original_close()
            raise error

        monkeypatch.setattr(session, "aclose", close)
        return session

    monkeypatch.setattr(parts.transport, "open_session", open_session)

    async def scenario() -> None:
        reached = False
        try:
            _handled_caller_error()
        except LookupError:
            with pytest.raises(type(error)) as caught:
                await bundle.service.calibrate_adapter()
            reached = True
            assert caught.value is error
            assert not getattr(caught.value, "__notes__", ())
        assert reached
        assert bundle.repository.clock_source().capture().snapshot.samples

    _run(scenario())
    assert len(parts.transport.sessions) == 1
    assert parts.transport.sessions[0].closed
    assert not parts.transport.closed


def test_open_session_exception_closes_no_nonexistent_session_and_next_sync_probe_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parts = _parts(sessions=True, count=1)
    bundle = _bundle(parts)
    assert isinstance(parts.transport, ScriptedSessionTransport)
    error = RuntimeError("synthetic session setup failure")

    def fail_open(_origin: str) -> HttpSession:
        raise error

    monkeypatch.setattr(parts.transport, "open_session", fail_open)

    async def scenario() -> None:
        with pytest.raises(RuntimeError) as caught:
            await bundle.service.calibrate_adapter()
        assert caught.value is error
        assert isinstance(parts.transport, ScriptedSessionTransport)
        assert not parts.transport.sessions
        assert (
            await asyncio.wait_for(bundle.service.refresh_once(), BOUND)
            is ClockRefreshResult.INSTALLED
        )

    _run(scenario())
    assert len(parts.transport.requests) == bundle.metered_rest.samples == 1
    assert not parts.transport.closed


def test_cancelled_measurement_waiter_never_owns_or_closes_the_active_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parts = _parts(sessions=True, count=1)
    bundle = _bundle(parts)
    service = cast("native._BinanceClockService", bundle.service)

    async def scenario() -> None:
        parts.transport.hold = asyncio.Event()
        parts.transport.arrived = asyncio.Event()
        parent = asyncio.create_task(bundle.service.calibrate_adapter())
        waiter: asyncio.Task[ClockRefreshResult] | None = None
        try:
            await asyncio.wait_for(parts.transport.arrived.wait(), BOUND)
            attempted = asyncio.Event()
            acquire = service._measurement.acquire

            async def watched_acquire() -> bool:
                attempted.set()
                return await acquire()

            monkeypatch.setattr(service._measurement, "acquire", watched_acquire)
            waiter = asyncio.create_task(bundle.service.refresh_once())
            await asyncio.wait_for(attempted.wait(), BOUND)
            waiter.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiter
            assert isinstance(parts.transport, ScriptedSessionTransport)
            assert len(parts.transport.sessions) == 1
            assert not parts.transport.sessions[0].closed
            parts.transport.hold.set()
            assert (await asyncio.wait_for(parent, BOUND)).usable_for_signing
            assert (
                await asyncio.wait_for(bundle.service.refresh_once(), BOUND)
                is ClockRefreshResult.INSTALLED
            )
        finally:
            for task in (parent, waiter):
                if task is not None and not task.done():
                    task.cancel()
            await asyncio.gather(
                *(task for task in (parent, waiter) if task is not None), return_exceptions=True
            )

    _run(scenario())
    assert isinstance(parts.transport, ScriptedSessionTransport)
    assert len(parts.transport.sessions) == 1
    assert parts.transport.sessions[0].closed
    assert len(parts.transport.requests) == 3
    assert not parts.transport.closed


@pytest.mark.parametrize("path", ["sync", "adapter"])
def test_actual_parse_failure_preserves_native_error_mapping_and_cleanup(path: str) -> None:
    parts = _parts(sessions=True, count=1)
    bundle = _bundle(parts)
    parts.transport.on(TIME, response(b'{"serverTime":"not-an-integer"}'))
    if path == "sync":
        with pytest.raises(TimeSourceError) as caught:
            _run(bundle.service.refresh_once())
        assert isinstance(caught.value.__cause__, MarketRestError)
        assert caught.value.__cause__.fault is MarketRestFault.UNREADABLE
        assert len(parts.transport.requests) == 1
    else:
        with pytest.raises(ExchangeReadError) as original:
            _run(bundle.service.calibrate_adapter())
        assert original.value.outcome.http_status == 200
        assert original.value.outcome.rule.startswith("parse:")
        assert len(parts.transport.requests) == 2
    assert isinstance(parts.transport, ScriptedSessionTransport)
    assert len(parts.transport.sessions) == (0 if path == "sync" else 1)
    assert all(session.closed for session in parts.transport.sessions)
    assert bundle.repository.clock_source().capture().snapshot.samples == ()
    assert bundle.metered_rest.samples == 0
    assert not parts.transport.closed


@pytest.mark.parametrize("phase", ["warmup", "measured"])
def test_cancellation_at_warmup_or_fixed_provider_await_closes_session_then_recovers(
    phase: str,
) -> None:
    parts = _parts(sessions=True, count=1)
    bundle = _bundle(parts)

    async def scenario() -> None:
        reached = asyncio.Event()
        target = 1 if phase == "warmup" else 2
        answer = parts.transport.handlers[TIME]

        def hold_next_request() -> None:
            # Gate through the scripted transport's own DATA hooks: the next request is
            # recorded, sets ``arrived`` and then waits on ``hold``. Shadowing the borrowed
            # ``send`` itself is refused by the bound supplier fence before any request.
            parts.transport.hold = asyncio.Event()
            parts.transport.arrived = reached

        def answer_then_hold(request: HttpRequest) -> HttpResponse | TransportFault:
            outcome = answer(request)
            if len(parts.transport.requests) == target - 1:
                hold_next_request()
            return outcome

        parts.transport.on(TIME, answer_then_hold)
        if target == 1:
            hold_next_request()
        pending = asyncio.create_task(bundle.service.calibrate_adapter())
        arrival = asyncio.create_task(reached.wait())
        try:
            await asyncio.wait(
                (pending, arrival), timeout=BOUND, return_when=asyncio.FIRST_COMPLETED
            )
            if pending.done():
                # Surface the actual calibration outcome instead of a bare arrival timeout.
                pending.result()
            assert arrival.done(), "the target request never reached the transport"
            assert len(parts.transport.requests) == target
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
            assert isinstance(parts.transport, ScriptedSessionTransport)
            assert parts.transport.sessions[0].closed
            assert bundle.repository.clock_source().capture().snapshot.samples == ()
            parts.transport.hold = None
            assert (
                await asyncio.wait_for(bundle.service.refresh_once(), BOUND)
                is ClockRefreshResult.INSTALLED
            )
        finally:
            for task in (pending, arrival):
                if not task.done():
                    task.cancel()
            await asyncio.gather(pending, arrival, return_exceptions=True)

    _run(scenario())
    assert bundle.metered_rest.samples == 1
    assert len(parts.transport.requests) == (2 if phase == "warmup" else 3)
    assert not parts.transport.closed


def _estimate() -> OffsetEstimate:
    return OffsetEstimate(ClockOffsetState.OK, (), -1, 500_000, 0, 0, 1, 1)


@pytest.mark.parametrize(
    "missing",
    ["attempted", "installed", "stale_candidates", "failed", "rejected", "stop", "estimate"],
)
def test_neutral_report_has_no_implicit_fields(missing: str) -> None:
    values: dict[str, Any] = {
        "attempted": 1,
        "installed": 1,
        "stale_candidates": 0,
        "failed": 0,
        "rejected": 0,
        "stop": OwnedRoundStop.COMPLETE,
        "estimate": _estimate(),
    }
    values.pop(missing)
    with pytest.raises(TypeError):
        OwnedClockRound(**values)


@pytest.mark.parametrize("bad", [True, -1, Fraction(1), "1"])
def test_neutral_report_counts_do_not_coerce_and_partition_is_exact(bad: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        OwnedClockRound(cast("int", bad), 1, 0, 0, 0, OwnedRoundStop.COMPLETE, _estimate())
    with pytest.raises(ValueError, match="partition"):
        OwnedClockRound(2, 1, 0, 0, 0, OwnedRoundStop.COMPLETE, _estimate())
    with pytest.raises(TypeError):
        OwnedClockRound(1, 1, 0, 0, 0, cast("OwnedRoundStop", "COMPLETE"), _estimate())


@pytest.mark.parametrize(
    "forgery",
    [
        "missing",
        "state",
        "reasons-list",
        "reason-string",
        "offset-bool",
        "width-negative",
        "age-float",
        "held-bool",
    ],
)
def test_neutral_report_revalidates_original_complete_estimate_before_copy(forgery: str) -> None:
    estimate = _estimate()
    if forgery == "missing":
        object.__delattr__(estimate, "sample_age_ns")
    else:
        field, value = {
            "state": ("state", "OK"),
            "reasons-list": ("reasons", [OffsetReason.RESYNC_OVERDUE]),
            "reason-string": ("reasons", ("RESYNC_OVERDUE",)),
            "offset-bool": ("offset_ns", True),
            "width-negative": ("uncertainty_ns", -1),
            "age-float": ("sample_age_ns", 0.0),
            "held-bool": ("samples_held", True),
        }[forgery]
        object.__setattr__(estimate, field, value)
    with pytest.raises((TypeError, ValueError)):
        OwnedClockRound(1, 1, 0, 0, 0, OwnedRoundStop.COMPLETE, estimate)


def test_neutral_report_and_replace_own_separate_original_estimate_graphs() -> None:
    supplied = _estimate()
    first = OwnedClockRound(1, 1, 0, 0, 0, OwnedRoundStop.COMPLETE, supplied)
    second = replace(first)
    object.__setattr__(supplied, "offset_ns", 999)
    assert first.estimate.offset_ns == second.estimate.offset_ns == -1
    object.__setattr__(first.estimate, "uncertainty_ns", 999)
    assert second.estimate.uncertainty_ns == 500_000
    with pytest.raises((AttributeError, TypeError)):
        setattr(second, "attempted", 10)  # noqa: B010 -- actually exercise the frozen DTO setter


def test_durable_clock_restores_actual_existing_store_and_measures_fresh_source(
    tmp_path: "Path",
) -> None:

    with handoff_rig(tmp_path) as current:
        clock = current.runtime.clock
        assert type(clock) is ManualClock
        transport = ScriptedTransport(clock, uplink_ns=10 * MS, downlink_ns=10 * MS)
        transport.respond_time()
        settings = BinanceReadSettings(
            futures_origin=ORIGIN,
            clock_policy=ClockOffsetPolicy(sample_count=3),
            sync_clock_on_connect=False,
        )
        before = current.durable.repository.financial_snapshot()
        bundle = restore_durable_binance_clock_bundle(
            settings=settings,
            transport=transport,
            clock=clock,
            budgets=default_budgets(settings, clock),
            store=current.runtime,
        )
        assert type(bundle.repository) is DurableRiskRepository
        assert bundle.financial.repository is bundle.repository
        assert bundle._raw_client._signer is None
        assert not hasattr(bundle, "new_signed_read_client")
        assert not hasattr(bundle, "new_adapter")
        assert bundle.financial._store.owner is current.runtime.core_writer
        # Bound method identity is owned, not re-created from the same cell.
        assert bundle._raw_client._on_clock_refused is bundle._handler
        assert bundle.service.clock_refused is bundle._handler
        assert bundle.repository.financial_snapshot() == before
        assert bundle.repository.clock_source().capture().snapshot.samples == ()
        assert transport.requests == []
        report = _run(bundle.service.refresh_round())
        assert report.installed == 3
        assert len(transport.requests) == 3
        assert len(bundle.repository.clock_source().capture().snapshot.samples) == 3
        assert bundle.repository.financial_snapshot() == before
        assert current.durable.repository.financial_snapshot() == before


def test_durable_clock_refuses_missing_publication_without_creating_genesis(
    tmp_path: "Path",
) -> None:

    parts = _parts()
    store = ExecutionStoreRuntime(parts.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        repo = RiskPublicationRepository(store.core_writer)
        assert repo.load_snapshot() is None
        with pytest.raises(ValueError, match="NATIVE_FINANCIAL_PUBLICATION_UNAVAILABLE"):
            restore_durable_binance_clock_bundle(
                settings=parts.settings,
                transport=parts.transport,
                clock=parts.clock,
                budgets=parts.budgets,
                store=store,
            )
        assert repo.load_snapshot() is None
        assert parts.transport.requests == []
    finally:
        store.close()


def test_durable_clock_refuses_foreign_store_clock_before_read_or_transport(
    tmp_path: "Path",
) -> None:

    parts = _parts()
    with handoff_rig(tmp_path) as current:
        with pytest.raises(TypeError, match="NATIVE_CLOCK_SAME_STORE_REQUIRED"):
            restore_durable_binance_clock_bundle(
                settings=parts.settings,
                transport=parts.transport,
                clock=parts.clock,
                budgets=parts.budgets,
                store=current.runtime,
            )
        assert parts.transport.requests == []


def test_durable_clock_cannot_block_event_loop_with_store_verification(tmp_path: "Path") -> None:
    parts = _parts()
    with handoff_rig(tmp_path) as current:

        async def attempt() -> None:
            with pytest.raises(ValueError, match="DURABLE_CLOCK_STARTUP_WORKER_REQUIRED"):
                restore_durable_binance_clock_bundle(
                    settings=parts.settings,
                    transport=parts.transport,
                    clock=current.runtime.clock,
                    budgets=parts.budgets,
                    store=current.runtime,
                )

        _run(attempt())
        assert parts.transport.requests == []
