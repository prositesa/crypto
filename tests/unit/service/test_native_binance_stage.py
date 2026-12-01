"""Construction controls: the stage never opens a private stream or asserts readiness."""

import asyncio
from pathlib import Path

import pytest

from tests.safebox.guard.support import rig as guard_rig
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.service.test_binance_capabilities import _native_parts, _publish_data
from tests.unit.sys.venues.mv21_support import Ledger, account_of
from trader.adapters.base.sbox_verbs import StreamHub
from trader.adapters.binance.endpoints import HostKind
from trader.config.keys import RISK_GUARD_FACTS_MAX_AGE_MS
from trader.store.repos.account_seed import read_seed, write_seed
from trader.sys.service.guard_stream import NativeGuardFacts
from trader.sys.service.native_binance_stage import (
    NativeBinanceStage,
    NativeBinanceStageUnavailableError,
)
from trader.sys.service.sbox_channel import NativeReadOpener
from trader.sys.venues.registry import RegistryPhase
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import GuardFacts, decode
from trader_domain.risk_inputs import AccountState
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId
from trader_safebox.wire import Venue


@pytest.mark.parametrize(
    "state", ["missing", "empty", "connected", "other", "prior-exposure", "coin-exposure", "stale"]
)
def test_stage_uses_existing_seed_stream_and_budget_owners(  # noqa: C901, PLR0915 -- One owned construction and cleanup.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    """Guard publication is a test seam; all retained owners and the Writer are real."""
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with handoff_rig(directory) as current:
        _publish_data(monkeypatch)

        async def scenario() -> None:  # noqa: PLR0912, PLR0915 -- One retained graph and cleanup.
            async with _native_parts(tmp_path / "market", current) as (capabilities, clock):
                bundle, source, hub = capabilities._bundle, capabilities._source, capabilities._hub
                metadata = capabilities._registry
                settings = metadata.source._settings
                assert await hub._universe.read_once(ContractVenue.COIN_M)
                opener = NativeReadOpener(clock, profile_source=None, purpose="stream.attach")
                stream_hub = StreamHub(opener, clock)
                guard = NativeGuardFacts(stream_hub)
                failures: list[BaseException] = []
                if state != "missing":
                    venues = (Venue.BINANCE, Venue.BYBIT) if state == "other" else (Venue.BINANCE,)
                    actual_guard = guard_rig(*venues)
                    if state == "empty":
                        actual_guard.runtime.permissions._slots[Venue.BINANCE].connected = False
                    actual_guard.clock.now_ns = bundle.exchange_time.corrected_utc_ns()
                    publication = actual_guard.publish()
                    facts = decode(GuardFacts, publication.raw)
                    receipt = clock.monotonic_ns()
                    monkeypatch.setattr(guard, "facts_with_receipt", lambda: (facts, receipt))
                if state == "connected":
                    for invalid_scope in (
                        VenueScope(
                            book=RiskBook.LIVE,
                            venue_id=VenueId.BINANCE,
                            segment=ContractVenue.COIN_M,
                        ),
                        VenueScope(
                            book=RiskBook.PAPER,
                            venue_id=VenueId.BINANCE,
                            segment=ContractVenue.USD_M,
                        ),
                    ):
                        with pytest.raises(TypeError, match="NATIVE_BINANCE_STAGE_ORIGINAL_OWNERS"):
                            NativeBinanceStage(
                                settings,
                                current.runtime,
                                bundle,
                                source,
                                hub,
                                guard,
                                metadata,
                                scope=invalid_scope,
                                on_failure=failures.append,
                            )
                owner = NativeBinanceStage(
                    settings,
                    current.runtime,
                    bundle,
                    source,
                    hub,
                    guard,
                    metadata,
                    scope=capabilities._scope,
                    on_failure=failures.append,
                )
                try:
                    if state in {"prior-exposure", "coin-exposure"}:
                        previous_venue = (
                            VenueId.BYBIT if state == "prior-exposure" else VenueId.BINANCE
                        )
                        previous = account_of(
                            previous_venue, Ledger.fresh(previous_venue), clock.now_utc_ns()
                        )
                        assert previous.positions
                        if state == "coin-exposure":
                            document = previous.model_dump(mode="python")
                            rows = list(document["positions"])
                            rows[0]["venue"] = ContractVenue.COIN_M
                            document["positions"] = tuple(rows)
                            previous = AccountState.model_validate(document)
                        await asyncio.to_thread(
                            current.runtime.core_writer.call,
                            lambda writer: write_seed(writer, clock, RiskBook.LIVE, previous),
                        )
                    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                    if state == "other":
                        with pytest.raises(
                            NativeBinanceStageUnavailableError,
                            match="NATIVE_STAGE_OTHER_CONNECTED_VENUE_REQUIRED",
                        ):
                            await owner.prepare(deadline_ns=deadline)
                        assert owner.seed is None
                        assert owner.registry is None
                        return
                    if state in {"prior-exposure", "coin-exposure"}:
                        with pytest.raises(
                            NativeBinanceStageUnavailableError,
                            match="NATIVE_STAGE_RETAINED_EXPOSURE_UNACCOUNTED",
                        ):
                            await owner.prepare(deadline_ns=deadline)
                        assert owner.registry is None
                        assert owner.seed is not None
                        assert owner.seed.durable(previous_venue, RiskBook.LIVE) == previous
                        persisted = await asyncio.to_thread(
                            current.runtime.core_writer.call,
                            lambda writer: read_seed(writer, clock, RiskBook.LIVE, previous_venue),
                        )
                        assert persisted == previous
                        return
                    if state == "stale":
                        clock.advance_ns(settings.get(RISK_GUARD_FACTS_MAX_AGE_MS) * 1_000_000 + 1)
                        assert await owner.prepare(deadline_ns=deadline) is None
                        assert owner.status == "GUARD_UNKNOWN"
                        assert owner.seed is owner.streams is None
                        actual_guard.clock.now_ns = bundle.exchange_time.corrected_utc_ns()
                        facts = decode(GuardFacts, actual_guard.publish().raw)
                        receipt = clock.monotonic_ns()
                    registry = await owner.prepare(deadline_ns=deadline)
                    if state in {"missing", "empty"}:
                        assert registry is None
                        assert owner.seed is owner.streams is None
                        assert owner.status == (
                            "GUARD_UNKNOWN" if state == "missing" else "NO_CONNECTED_VENUE"
                        )
                        return
                    assert registry is not None
                    assert owner.status == "STAGED"
                    assert registry.phase is RegistryPhase.STAGED
                    assert registry.venues == (VenueId.BINANCE,)
                    assert (
                        registry.account_port(VenueId.BINANCE).account(
                            RiskBook.LIVE, VenueId.BINANCE
                        )
                        is None
                    )
                    assert owner.seed is not None
                    assert owner.streams is not None
                    assert owner.seed.books == frozenset({RiskBook.LIVE})
                    assert tuple(owner.streams._streams) == (capabilities._scope,)
                    assert capabilities._scope.segment is ContractVenue.USD_M
                    assert not owner.streams._started
                    governor = registry.parts(VenueId.BINANCE).governor
                    assert (
                        governor._routes[VenueId.BINANCE].weight
                        is bundle._budgets[HostKind.FUTURES]
                    )
                    assert bundle._budgets[HostKind.COIN_M] is bundle._budgets[HostKind.FUTURES]
                    clock.step_utc_ns(-1_000_000_000)
                    assert owner._connected() == frozenset({VenueId.BINANCE})
                    clock.step_utc_ns(1_000_000_000)
                    assert not failures
                finally:
                    if state in {"other", "prior-exposure", "coin-exposure"}:
                        with pytest.raises(BaseExceptionGroup):
                            await owner.close()
                    else:
                        await owner.close()
                        assert owner.release_ready
                    await opener.close()

        asyncio.run(scenario())
