"""Original public construction/custody; no settled/predicted native positive yet.

The production wiring creates actual SystemClock, HTTPX2, native controller and
Source objects. It sends nothing until started. These controls establish the
closed owner/issuance boundaries, not a healthy financial or funding result.
"""

import asyncio
import copy
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as exchange_peer
from tests.unit.marketdata.support import run_async
from trader.adapters.base.transport.httpx2_transport import Httpx2Transport
from trader.adapters.binance.client import ReadClient
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring, production_market_config
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.risk.market_source import _compact_fences
from trader.sys.service.paper_funding import (
    NativePaperFunding,
    NativePaperFundingCut,
    PaperFundingUnavailableError,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import InstrumentKey

BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
ETH = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")


@asynccontextmanager
async def actual_public_owner(
    key: InstrumentKey = BTC,
) -> AsyncIterator[tuple[BinanceMarketSource, NativePaperFunding]]:
    clock = SystemClock()
    wiring = BinanceMarketWiring.production()
    async with wiring.runtime(clock) as runtime:
        source = runtime.hub._store._source_operations._sink
        assert type(source) is BinanceMarketSource
        owner = NativePaperFunding(source, (key,))
        try:
            yield source, owner
        finally:
            owner.close()


def test_original_public_owner_binds_once_across_close_and_reinitialization() -> None:
    async def scenario() -> None:
        async with actual_public_owner() as (source, owner):
            owner.require_source(source, (BTC,))
            transport = source._bundle._transport
            assert type(transport) is Httpx2Transport
            assert transport._in_flight == 0
            with pytest.raises(
                PaperFundingUnavailableError, match="PAPER_FUNDING_OWNED_CLOCK_UNAVAILABLE"
            ):
                owner.capture(max_age_ns=NS_PER_S)
            owner.close()
            async with actual_public_owner(ETH) as (foreign, other):
                other.require_source(foreign, (ETH,))
                with pytest.raises(
                    PaperFundingUnavailableError,
                    match="PAPER_FUNDING_ORIGINAL_CONSTRUCTION_REQUIRED",
                ):
                    NativePaperFunding.__init__(owner, foreign, (ETH,))
                with pytest.raises(
                    PaperFundingUnavailableError, match="PAPER_FUNDING_ORIGINAL_OWNER_REQUIRED"
                ):
                    owner.require_source(source, (BTC,))
                other.require_source(foreign, (ETH,))

    run_async(scenario())


@pytest.mark.parametrize("kind", ["copy", "unconstructed"])
def test_equal_shell_cannot_borrow_actual_owner_registry(kind: str) -> None:
    async def scenario() -> None:
        async with actual_public_owner() as (source, owner):
            shell = copy.copy(owner) if kind == "copy" else object.__new__(NativePaperFunding)
            with pytest.raises(
                PaperFundingUnavailableError, match="PAPER_FUNDING_ORIGINAL_OWNER_REQUIRED"
            ):
                shell.require_source(source, (BTC,))
            owner.require_source(source, (BTC,))

    run_async(scenario())


def test_original_instance_still_requires_the_consumers_exact_source_and_key_census() -> None:
    async def scenario() -> None:
        async with (
            actual_public_owner() as (source, owner),
            actual_public_owner() as (foreign, _other),
        ):
            for offered_source, keys in ((foreign, (BTC,)), (source, (ETH,))):
                with pytest.raises(
                    PaperFundingUnavailableError, match="PAPER_FUNDING_EXPECTED_SOURCE_REQUIRED"
                ):
                    owner.require_source(offered_source, keys)
            owner.require_source(source, (BTC,))

    run_async(scenario())


@pytest.mark.parametrize("target", ["read", "transport", "source"])
def test_defining_original_method_replacement_refuses_before_an_unavailable_clock(
    monkeypatch: pytest.MonkeyPatch,
    target: str,
) -> None:
    async def scenario() -> None:
        async with actual_public_owner() as (_source, owner):
            kind, name = {
                "read": (ReadClient, "get_observed"),
                "transport": (Httpx2Transport, "_collect"),
                "source": (BinanceMarketSource, "_hub_required"),
            }[target]
            with monkeypatch.context() as patch:
                patch.setattr(kind, name, lambda *_args, **_kwargs: None)
                error = (
                    "PAPER_FUNDING_ORIGINAL_SOURCE_CHANGED"
                    if target == "source"
                    else "PAPER_FUNDING_ORIGINAL_METHOD_CHANGED"
                )
                with pytest.raises(PaperFundingUnavailableError, match=error):
                    owner.capture(max_age_ns=NS_PER_S)

    run_async(scenario())


def test_public_data_cut_has_no_original_issuance_even_with_an_actual_owner() -> None:
    async def scenario() -> None:
        async with actual_public_owner() as (_source, owner):
            offered = NativePaperFundingCut(0, 0, ())
            with pytest.raises(
                PaperFundingUnavailableError, match="PAPER_FUNDING_ORIGINAL_CUT_REQUIRED"
            ):
                owner.validate(offered, max_age_ns=NS_PER_S)

    run_async(scenario())


@pytest.mark.parametrize("age", [True, 0, -1, 1.0])
def test_unknown_or_non_native_freshness_is_never_a_default(age: Any) -> None:
    async def scenario() -> None:
        async with actual_public_owner() as (_source, owner):
            with pytest.raises(
                PaperFundingUnavailableError, match="PAPER_FUNDING_APPROVED_AGE_REQUIRED"
            ):
                owner.capture(max_age_ns=age)

    run_async(scenario())


def test_actual_wire_pair_and_unrelated_updates(  # noqa: PLR0915 -- Full original wire lifecycle.
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- Complete actual wire lifecycle.
        """Actual HTTPX2/WS/Clock/Source; only the loopback exchange sends fixtures."""
        with loopback_rig() as rig, exchange_peer.LoopbackStreams() as streams:
            exchange_peer.serve_rest(rig)
            clock = rig.clock
            assert type(clock) is SystemClock
            anchor = clock.now_utc_ns() // NS_PER_MS - 60_000
            # A supplied synthetic peer period, never a program default.
            interval = exchange_peer.HOUR_MS
            next_ms = anchor + interval
            rows = [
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
            ]
            rig.futures.respond("/fapi/v1/fundingRate", rows)
            original_frame = exchange_peer.synthetic_frame
            emitting_mark = [True]

            def period_frame(name: str, now_ms: int, counter: int) -> str | None:
                raw = original_frame(name, now_ms, counter)
                if raw is None or name != "!markPrice@arr@1s":
                    return raw
                if not emitting_mark[0]:
                    return None
                document = json.loads(raw)
                for mark in document["data"]:
                    mark["T"] = next_ms
                    mark["r"] = "0.00010000"
                return json.dumps(document)

            # This seam belongs to the fake exchange, not a program operation or Clock.
            with monkeypatch.context() as patch:
                patch.setattr(exchange_peer, "synthetic_frame", period_frame)
                wiring = BinanceMarketWiring(
                    production_market_config(),
                    rig.settings(),
                    stream_origins=streams.origins,
                    allow_plaintext_loopback=True,
                )
                async with wiring.runtime(clock) as runtime:
                    source = runtime.hub._store._source_operations._sink
                    assert type(source) is BinanceMarketSource
                    owner = NativePaperFunding(source, (BTC,))
                    try:
                        # Install actual owned samples before market publications
                        # compete with the original whole-root probe CAS.
                        calibrated = await source._bundle.service.calibrate_adapter()
                        assert calibrated.usable_for_signing
                        await runtime.hub.start()
                        runtime.hub.watch((BTC.symbol,))
                        deadline = clock.monotonic_ns() + int(exchange_peer.JOIN_S * NS_PER_S)
                        last: PaperFundingUnavailableError | None = None
                        while clock.monotonic_ns() < deadline:
                            try:
                                await owner.refresh(
                                    BTC, deadline_ns=deadline, max_age_ns=3 * NS_PER_S
                                )
                            except PaperFundingUnavailableError as failure:
                                last = failure
                                await asyncio.sleep(0.02)
                            else:
                                break
                        else:
                            before_root = source._controller._capture()
                            held = source._bundle.repository.clock_source().capture()
                            bracket = clock.read_bracket()
                            projected = held.snapshot.project_bracket(
                                host_utc_ns=bracket.host_utc_ns,
                                monotonic_before_ns=bracket.monotonic_before_ns,
                                monotonic_after_ns=bracket.monotonic_after_ns,
                            )
                            again = source._bundle.repository.clock_source().capture()
                            market = before_root.market
                            instrument = (
                                None if market is None else market.observations.instruments.get(BTC)
                            )
                            diagnostics = {
                                "sample_count": len(held.snapshot.samples),
                                "invalidated": held.snapshot.invalidated,
                                "source": held.source.value,
                                "whole_root_stable": source._controller._capture() is before_root,
                                "selection_stable": projected.selection_stable,
                                "membership_stable": projected.usable_membership_stable,
                                "state_reasons_stable": projected.state_reasons_stable,
                                "before_usable": projected.before.estimate.usable_for_signing,
                                "after_usable": projected.after.estimate.usable_for_signing,
                                "before_offset": projected.before.estimate.offset_ns,
                                "after_offset": projected.after.estimate.offset_ns,
                                "reasons": [r.value for r in projected.after.estimate.reasons],
                                "views_equal": held == again,
                                "snapshots_equal": held.snapshot == again.snapshot,
                                "policies_equal": held.snapshot.policy == again.snapshot.policy,
                                "clock_sync": asdict(runtime.hub._clock_sync.counters),
                                "time_requests": len(rig.futures.requests_for("/fapi/v1/time")),
                                "wanted_mark_connection": None
                                if instrument is None
                                else instrument.mark_connection,
                                "published_connections": {}
                                if market is None
                                else {
                                    name: {
                                        "generation": row.generation,
                                        "phase": row.facts.phase.value,
                                    }
                                    for name, row in market.observations.connections.items()
                                },
                                "supervisor_connections": {
                                    name: facts.phase.value
                                    for name, facts in runtime.hub._supervisor.link_facts().items()
                                },
                                "connection_fences": []
                                if market is None
                                else [
                                    {
                                        "key": key,
                                        "closed": point.closed,
                                        "kind": None if point.cause is None else point.cause.value,
                                        "sequence": point.sequence,
                                    }
                                    for (family, key), point in _compact_fences(
                                        market.fences
                                    ).states.items()
                                    if family.value == "CONNECTION"
                                ],
                            }
                            raise AssertionError(
                                f"original funding pair never became available: {last}; "
                                f"diagnostics={json.dumps(diagnostics, sort_keys=True)}"
                            )
                        emitting_mark[0] = False
                        await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
                        cut = owner.capture(max_age_ns=3 * NS_PER_S)
                        (forecast,) = cut.forecasts
                        assert (
                            forecast.predicted_rate.as_tuple() == Decimal("0.00010000").as_tuple()
                        )
                        assert forecast.last_rate.as_tuple() == Decimal("-0.0002500").as_tuple()
                        assert forecast.utc_ns == cut.utc_ns
                        requests = rig.futures.requests_for("/fapi/v1/fundingRate")
                        assert len(requests) == 1
                        assert requests[0].query == {"symbol": "BTCUSDT", "limit": "2"}
                        assert not requests[0].has_api_key_header
                        before = runtime.hub.view.symbol(BTC.symbol)
                        assert before is not None
                        await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
                        after = runtime.hub.view.symbol(BTC.symbol)
                        assert after is not None
                        assert after.top != before.top
                        assert after.mark == before.mark
                        assert after.mark_received_mono_ns == before.mark_received_mono_ns
                        owner.validate(cut, max_age_ns=3 * NS_PER_S)
                        with pytest.raises(
                            PaperFundingUnavailableError,
                            match="PAPER_FUNDING_ORIGINAL_CUT_REQUIRED",
                        ):
                            owner.validate(copy.copy(cut), max_age_ns=3 * NS_PER_S)
                    finally:
                        owner.close()

    run_async(scenario())


@pytest.mark.parametrize("target", ["read", "transport"])
def test_replaced_descriptor_is_refused_before_its_getter_runs(
    monkeypatch: pytest.MonkeyPatch,
    target: str,
) -> None:
    async def scenario() -> None:
        async with actual_public_owner() as (_source, owner):
            kind, name = {
                "read": (ReadClient, "get_observed"),
                "transport": (Httpx2Transport, "_collect"),
            }[target]
            callbacks: list[object] = []

            def donated(instance: object) -> None:
                callbacks.append(instance)

            with monkeypatch.context() as patch:
                patch.setattr(kind, name, property(donated))
                with pytest.raises(
                    PaperFundingUnavailableError, match="PAPER_FUNDING_ORIGINAL_METHOD_CHANGED"
                ):
                    owner.capture(max_age_ns=NS_PER_S)
                assert callbacks == []

    run_async(scenario())


@pytest.mark.parametrize("attribute", ["_bundle", "_hub"])
@pytest.mark.parametrize("phase", ["constructor", "current"])
def test_actual_source_field_property_refuses_before_its_getter(
    monkeypatch: pytest.MonkeyPatch, attribute: str, phase: str
) -> None:
    async def scenario() -> None:
        async with actual_public_owner() as (source, owner):
            original_value = getattr(source, attribute)
            transport = source._bundle._transport
            assert type(transport) is Httpx2Transport
            assert transport._in_flight == 0
            calls = 0
            candidate: NativePaperFunding | None = None
            refusal: str | None = None

            def donated(actual: object) -> object:
                nonlocal calls
                assert actual is source
                calls += 1
                return original_value

            try:
                with monkeypatch.context() as patch:
                    # These are genuine original instance fields. A new class
                    # descriptor must not run before the original-source fence.
                    patch.setattr(BinanceMarketSource, attribute, property(donated), raising=False)
                    try:
                        if phase == "constructor":
                            candidate = NativePaperFunding(source, (BTC,))
                        else:
                            owner.capture(max_age_ns=NS_PER_S)
                    except PaperFundingUnavailableError as error:
                        refusal = str(error)
            finally:
                # The class property is restored before actual owner/HTTP
                # cleanup. Preserve a constructed original candidate, if any.
                if candidate is not None:
                    candidate.close()

            diagnostic = {
                "attribute": attribute,
                "phase": phase,
                "donated_calls": calls,
                "candidate_constructed": candidate is not None,
                "refusal": refusal,
            }
            assert calls == 0, "FUNDING-SOURCE-FIELD-DIAGNOSTIC " + json.dumps(
                diagnostic, sort_keys=True
            )
            assert refusal == "PAPER_FUNDING_ORIGINAL_SOURCE_CHANGED"
            owner.require_source(source, (BTC,))
            with pytest.raises(
                PaperFundingUnavailableError,
                match=r"^PAPER_FUNDING_OWNED_CLOCK_UNAVAILABLE$",
            ):
                # Healthy restoration is only the original unstarted-clock
                # refusal. It never substitutes for the source-census oracle.
                owner.capture(max_age_ns=NS_PER_S)
            assert transport._in_flight == 0

    run_async(scenario())
