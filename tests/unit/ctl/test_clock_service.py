"""Native Binance clock bootstrap, fixed source and resource ownership.

Scripted transports perform the real request/parse/probe/CAS pipeline. Real tasks
exercise task-local ownership; no actual network, source authentication, old
runtime-hook closure, current ENTRY or durable restoration is claimed.
"""

import asyncio
from collections.abc import Coroutine, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from fractions import Fraction
from typing import Any, cast

import pytest

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.scripted import ScriptedTransport, query_of, response
from tests.unit.binance_read.scripted_session import ScriptedSessionTransport
from tests.unit.risk.test_memory_store import _case, _projection if False else _case
from trader.adapters.base.transport import HttpRequest, HttpResponse, Secret
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import ReadCredentials, default_budgets
from trader.adapters.binance.endpoints import ACCOUNT_CONFIG, HostKind
from trader.admin.ctl import clock_service as native
from trader.admin.ctl.clock_service import BinanceClockBundle, build_binance_clock_bundle
from trader.risk.memory_store import Committed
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


def _script(parts: Parts, outcomes: list[str], bundle: BinanceClockBundle | None = None) -> list[str]:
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
def test_complete_native_construction_reads_nothing_and_creates_no_resources(*, factory: bool) -> None:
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
        bundle.__init__(**_args(parts))
    assert parts.transport.requests == []
    assert not parts.transport.closed


@pytest.mark.parametrize("missing", ["settings", "transport", "clock", "budgets", "states", "ledgers"])
def test_every_factory_dependency_is_required(missing: str) -> None:
    parts = _parts()
    values = _args(parts)
    values.pop(missing)
    with pytest.raises(TypeError):
        build_binance_clock_bundle(**values)
    assert not parts.transport.requests


@pytest.mark.parametrize("donation", ["repository", "controller", "estimator", "metered_rest", "source"])
def test_no_external_owner_history_or_meter_can_be_donated(donation: str) -> None:
    parts = _parts()
    values = {**_args(parts), donation: object()}
    with pytest.raises(TypeError):
        build_binance_clock_bundle(**values)
    assert not parts.transport.requests


@pytest.mark.parametrize(
    "forgery", ["settings-missing", "settings-paired", "settings-extra", "settings-bool",
                "origin-normalized", "policy-missing", "policy-paired", "policy-fraction"]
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
def test_physical_success_is_metered_once_even_when_candidate_does_not_install(outcome: str) -> None:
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
def test_calibration_preserves_optional_warmup_and_never_adds_quality_rtt(*, sessions: bool) -> None:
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
        (["failure", "reject", "failure", "reject", "failure"], 8, (5, 0, 0, 3, 2), OwnedRoundStop.FAILURE_LIMIT),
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
    assert (report.attempted, report.installed, report.stale_candidates, report.failed, report.rejected) == expected
    assert report.stop is stop
    assert seen == outcomes
    assert not hasattr(report, "accepted")
    assert report.attempted == report.installed + report.stale_candidates + report.failed + report.rejected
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
            return response(fixtures.error_body(-1003), status=429) if mode == "rate" else response(b"warmup-error", status=503)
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
    _run(signed.get(ACCOUNT_CONFIG))
    assert key.calls
    assert query_of(parts.transport.requests[-1])["timestamp"] == str(bundle.exchange_time.signing_timestamp_ms())
    parts.transport.on(ACCOUNT_CONFIG.path, response(fixtures.error_body(-1021), status=400))
    with pytest.raises(ExchangeReadError):
        _run(signed.get(ACCOUNT_CONFIG))
    assert bundle.repository.clock_source().capture().snapshot.invalidated
    assert bundle.market._client._signer is None
