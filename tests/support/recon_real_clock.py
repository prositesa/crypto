"""Concrete real-clock reconciliation fixture DATA, never native permission.

Only new declarations are constructed here. Persisted rows, admitted contexts,
receipts and the actual SystemClock are never renewed or rewritten.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from pydantic import BaseModel

from tests.unit.binance_read.scripted import response
from tests.unit.execution.test_reservations_handoff import live_world
from trader.adapters.base.transport import TransportFault
from trader.marketdata.state import Receipt
from trader.store.repos.native import intent_copy
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import NS_PER_MS, SystemClock
from trader_domain.guard_wire import GuardFacts
from trader_domain.risk_intent import TimeInForce, parse_intent_json
from trader_domain.risk_records import plain_object
from trader_domain.risk_state import RiskState

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    import pytest

    from tests.unit.risk.test_engine_evaluate import World
    from trader.adapters.base.sbox_verbs import GateReadRequest
    from trader.adapters.base.transport import Deadlines, HttpRequest, HttpResponse
    from trader.config.settings import Settings
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.risk_wiring import DurableRiskPublication
    from trader.sys.service.runtime_inputs import NativeBinanceProjection
    from trader_domain.guard_wire import GateOutcome
    from trader_domain.stream_seam import StreamDeadlines, StreamSession, StreamTarget
    from trader_domain.venues import InstrumentKey

type Handler = Callable[[HttpRequest], HttpResponse | TransportFault]
_HOUR_MS = 3_600_000
_FUNDING_MS = 8 * _HOUR_MS


def _strict_input[Input: BaseModel](value: Input, **updates: object) -> Input:
    """Shallow original objects through their strict constructor; no recursion."""
    fields = {name: getattr(value, name) for name in type(value).model_fields}
    fields.update(updates)
    return type(value).model_validate(fields, strict=True)


@dataclass(frozen=True)
class SystemClockTimeData:
    """Declared exchange time sampled from the one actual fixture Clock."""

    clock: SystemClock

    async def server_time_ms(self) -> int:
        assert type(self.clock) is SystemClock
        return self.clock.now_utc_ns() // NS_PER_MS


def system_clock_receipt(clock: SystemClock) -> Receipt:
    """Original two-field public frame DATA sampled now; no Source capability."""
    assert type(clock) is SystemClock
    utc = clock.now_utc_ns()
    return Receipt(mono_ns=clock.monotonic_ns(), utc_ns=utc)


@dataclass
class SystemClockReadDataTransport:
    """Scripted business HTTP facts without virtual time or native receipts."""

    clock: SystemClock
    handlers: dict[str, Handler] = field(default_factory=dict)
    requests: list[HttpRequest] = field(default_factory=list)
    sent_at_utc_ns: list[int] = field(default_factory=list)
    deadlines_seen: list[Deadlines] = field(default_factory=list)
    closed: bool = False

    def on(self, path: str, handler: Handler | HttpResponse | TransportFault) -> None:
        if callable(handler):
            self.handlers[path] = handler
        else:
            self.handlers[path] = lambda _request: handler

    def respond_time(self) -> None:
        def answer(_request: HttpRequest) -> HttpResponse:
            return response({"serverTime": self.clock.now_utc_ns() // NS_PER_MS})

        self.handlers["/fapi/v1/time"] = answer

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        assert type(self.clock) is SystemClock
        assert not self.closed
        self.requests.append(request)
        self.sent_at_utc_ns.append(self.clock.now_utc_ns())
        self.deadlines_seen.append(deadlines)
        handler = self.handlers.get(request.path)
        if handler is None:
            raise AssertionError(f"no declared real-clock response for {request.path}")
        result = handler(request)
        if isinstance(result, TransportFault):
            raise result
        return result

    async def aclose(self) -> None:
        self.closed = True


@dataclass
class UnopenedRealClockStreams:
    """A deny-only stream DATA seam; the controlled receiver never starts Hub."""

    clock: SystemClock

    async def connect(self, target: StreamTarget, deadlines: StreamDeadlines) -> StreamSession:
        assert target is not None
        assert deadlines is not None
        raise AssertionError("the controlled Source fixture must not open a public stream")

    async def aclose(self) -> None:
        pass


def declared_world_at(  # noqa: PLR0915 -- One closed explicit declaration, no recursive restamper or permission.
    clock: SystemClock, *, state: RiskState | None = None
) -> World:
    """Fresh explicit pre-admission facts, preserving original numeric policy.

    This is a closed fixture constructor, not a past-record timestamp walker.
    The original decision/Engine/Store must still authenticate every operation.
    A supplied initial risk state is retained unchanged after slow setup.
    """
    assert type(clock) is SystemClock
    template = live_world()
    inputs, policy = template.inputs, template.policy
    assert len(template.intents) == len(inputs.accounts) == len(inputs.markets) == 1
    assert not inputs.reservations
    assert not inputs.outcomes
    assert inputs.settlement is None
    assert inputs.basis is None
    assert inputs.settlement_history is None
    assert len(inputs.coin_mappings) == len(inputs.instruments)
    account = inputs.accounts[0]
    assert not account.positions
    assert not account.working_entries
    market = inputs.markets[0]
    assert market.sessions is None
    assert market.sessions_as_of_utc_ns is None
    assert market.integrity is None
    assert market.mark is not None
    assert market.liquidity.volume is not None
    assert market.liquidity.top is not None
    assert market.liquidity.depth is not None
    assert market.series is not None
    assert policy.ceiling is not None
    assert policy.guard is not None
    assert type(policy.guard) is GuardFacts
    assert policy.guard_leverage is not None
    assert not policy.guard.human_resumes
    assert not policy.guard.registered_authorities
    assert policy.guard.release_suspect is None
    for venue in policy.guard.venues.values():
        assert venue.drawdown_rest_until_ns is None
        assert venue.steps.last_up_ns is None
        assert not venue.positions
        assert not venue.canary.active
        assert venue.canary.evidence_venue is None
        assert venue.canary.risk_cap_fraction is None

    now = clock.now_utc_ns()
    now_ms = now // NS_PER_MS
    last_h1 = (now_ms // _HOUR_MS - 1) * _HOUR_MS
    mark = _strict_input(
        market.mark,
        as_of_utc_ns=now,
        next_funding_ms=(now_ms // _FUNDING_MS + 1) * _FUNDING_MS,
    )
    liquidity = _strict_input(
        market.liquidity,
        volume=_strict_input(market.liquidity.volume, as_of_utc_ns=now),
        top=_strict_input(market.liquidity.top, as_of_utc_ns=now),
        depth=_strict_input(market.liquidity.depth, as_of_utc_ns=now),
    )
    series = _strict_input(
        market.series,
        as_of_utc_ns=now,
        last_open_ms=last_h1,
        first_open_ms=last_h1 - (market.series.bar_count - 1) * _HOUR_MS,
    )
    assert inputs.live_authorization is not None
    declared_inputs = _strict_input(
        inputs,
        now_utc_ns=now,
        accounts=(_strict_input(account, as_of_utc_ns=now),),
        operating=_strict_input(inputs.operating, as_of_utc_ns=now),
        venue_operating=tuple(
            _strict_input(row, as_of_utc_ns=now) for row in inputs.venue_operating
        ),
        venue_activations=tuple(
            _strict_input(row, as_of_utc_ns=now) for row in inputs.venue_activations
        ),
        venue_authorizations=tuple(
            _strict_input(row, recon_clean_utc_ns=now - 1_000_000_000, issued_utc_ns=now)
            for row in inputs.venue_authorizations
        ),
        live_authorization=_strict_input(inputs.live_authorization, confirmed_utc_ns=now),
        global_quality=_strict_input(inputs.global_quality, as_of_utc_ns=now),
        instruments=tuple(_strict_input(row, as_of_utc_ns=now) for row in inputs.instruments),
        brackets=tuple(_strict_input(row, as_of_utc_ns=now) for row in inputs.brackets),
        fees=tuple(_strict_input(row, as_of_utc_ns=now) for row in inputs.fees),
        coin_mappings=tuple(_strict_input(row, as_of_ms=now_ms) for row in inputs.coin_mappings),
        markets=(
            _strict_input(
                market,
                mark=mark,
                last_price_as_of_utc_ns=now,
                quality=_strict_input(market.quality, as_of_utc_ns=now),
                liquidity=liquidity,
                series=series,
            ),
        ),
    )
    guard = replace(
        policy.guard,
        as_of_ns=now,
        venues={
            key: replace(value, permission_read_at_ns=now)
            for key, value in policy.guard.venues.items()
        },
    )
    declared_policy = replace(
        policy,
        ceiling=replace(policy.ceiling, as_of_ns=now),
        guard=guard,
        guard_leverage=_strict_input(
            policy.guard_leverage,
            as_of_utc_ns=now,
            bracket_sha256=canonical_sha256(declared_inputs.brackets[0].model_dump()),
        ),
        funding=tuple(_strict_input(row, as_of_utc_ns=now) for row in policy.funding),
    )
    original = template.intents[0]
    assert original.authority_valid_until_utc_ns is None
    intent_document = plain_object(intent_copy(original))
    intent_document["created_utc_ns"] = now
    intent_document["leverage_request"] = 1
    intent_document["time_in_force"] = TimeInForce.IOC.value
    intent_document["entry_price"] = str(market.liquidity.top.best_ask)
    intent = parse_intent_json(canonical_bytes(intent_document))
    initial = state
    if initial is None:
        initial = RiskState.start(
            book=template.state.book,
            scope=template.state.scope,
            equity=template.state.ledger.equity,
            durable=template.state.durable,
            now_ns=now,
        )
    return replace(
        template, intents=(intent,), inputs=declared_inputs, policy=declared_policy, state=initial
    )


@asynccontextmanager
async def system_clock_projection_data(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    store: ExecutionStoreRuntime,
    financial: DurableRiskPublication,
    key: InstrumentKey,
) -> AsyncIterator[tuple[NativeBinanceProjection, list[tuple[str, dict[str, str], int]]]]:
    """Valid-only declared peer DATA over the actual real-clock read/owner graph.

    Original profile, opener, request codec, read parser, observation and cleanup
    execute. This supplies no peer, Root, financial or signing permission.
    """
    from tests.unit.adapters.binance.test_recon_reads import (  # noqa: PLC0415
        LISTING,
        _position_facts_body,
        sent,
    )
    from tests.unit.execution import test_venue_models as venue_data  # noqa: PLC0415
    from trader.adapters.base.sbox_verbs import SboxGateReader, read_request_body  # noqa: PLC0415
    from trader.adapters.binance.recon_reads import BinanceReconReads  # noqa: PLC0415
    from trader.sys.service.runtime_inputs import NativeBinanceProjection  # noqa: PLC0415
    from trader.sys.service.sbox_channel import (  # noqa: PLC0415
        NativeImageChannelProfile,
        NativeReadOpener,
    )

    clock = store.clock
    assert type(clock) is SystemClock
    profile = NativeImageChannelProfile(settings, clock)
    opener = NativeReadOpener(clock, profile_source=profile, purpose="gate.read")
    gate = SboxGateReader(opener, clock)
    scope = venue_data.scope(key.segment)
    reader = BinanceReconReads(scope, reader=gate, clock=clock, listing=LISTING)
    projection = NativeBinanceProjection(
        settings, store, financial, book=scope.book, reads={scope.segment: reader}
    )
    requests: list[tuple[str, dict[str, str], int]] = []

    async def exchange(request: GateReadRequest, body: bytes, deadline_ns: int) -> GateOutcome:
        assert body == read_request_body(request)
        assert clock.monotonic_ns() < deadline_ns
        requests.append((request.read_id, dict(request.params), deadline_ns))
        if request.read_id == "BN-UM-R-POSITION-RISK":
            row = _position_facts_body(key.symbol)
            row.update(positionAmt="0", entryPrice="0", unRealizedProfit="0", notional="0")
            return sent(request.request_id, [row])
        assert request.read_id == "BN-UM-R-USER-TRADES"
        return sent(request.request_id, [])

    monkeypatch.setattr(gate, "_exchange", exchange)
    try:
        yield projection, requests
    finally:
        projection.close()
        await opener.close()
        await profile.close()
    assert opener.release_ready
    assert profile.release_ready
