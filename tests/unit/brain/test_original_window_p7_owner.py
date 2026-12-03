"""P7 actual publisher/Core/cycle ports with declared synthetic clock/identity DATA.

Only the real existing journal/runtime/producer/factory implementations run.
The input clock/venue/identity source is a unit substitute, not kernel/Root/auth,
publication, execution, completion, retirement, native or financial authority.
No status/session/model/provider call or protected context file is needed.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import owner
from trader.agent.brain.cycle import BrainCycleEngine, CyclePolicy
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.prompts import compile_forecast_call
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, CoreInvocationProducer, RuntimeRefusedError
from trader.sys.service.brain_account_context import AccountContextPublisher, ContextIdentity
from trader_domain.brain_invocation import CALL_EXPORT_MAX_LIFETIME_NS
from trader_domain.clock import (
    NS_PER_MS,
    ClockBracketRead,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ManualClock,
    OffsetSample,
)
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader_domain.brain_records import ExchangeTimingV1, OriginalDeadlineV1


_BOOT = "01234567-0123-4567-89ab-0123456789ab"


class BracketClock(ManualClock):
    def read_bracket(self) -> ClockBracketRead:
        before, utc, after = self.monotonic_ns(), self.now_utc_ns(), self.monotonic_ns()
        return ClockBracketRead(
            monotonic_before_ns=before, host_utc_ns=utc, monotonic_after_ns=after
        )


@dataclass
class IdentitySource:
    boot: str = _BOOT
    namespace: str = "kernel-global"

    def measure(self) -> ContextIdentity:
        return ContextIdentity(self.boot, self.namespace)


@dataclass
class Observations:
    clock: ManualClock
    unavailable: bool = False

    def observe(self) -> OwnedExchangeObservation:
        # Same declared mono-before-UTC observation order as the production owner.
        mono, host = self.clock.monotonic_ns(), self.clock.now_utc_ns()
        sample = OffsetSample(0, 0, 0, host, mono, host // NS_PER_MS)
        snapshot = ClockOffsetSnapshot(
            policy=ClockOffsetPolicy(),
            samples=() if self.unavailable else (sample,),
            invalidated=self.unavailable,
        )
        return OwnedExchangeObservation(
            VenueId.BINANCE, snapshot.project(host_utc_ns=host, monotonic_ns=mono)
        )


@dataclass
class World:
    clock: ManualClock
    runtime: BrainRuntime
    producer: CoreInvocationProducer
    identity: IdentitySource
    observations: Observations
    cycle: BrainCycleEngine
    policy: CyclePolicy

    def original(self) -> OriginalDeadlineV1:
        return self.cycle._original_deadline(packs.AS_OF_MS, self.policy)


@asynccontextmanager
async def actual_owner(tmp_path: Path, clock: ManualClock) -> AsyncIterator[World]:
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        runtime = owner(journal, clock)
        identity = IdentitySource()
        publisher = AccountContextPublisher(journal, clock, identity)
        producer = CoreInvocationProducer(journal, clock, publisher=publisher)
        runtime.bind_invocations(producer)
        observations = Observations(clock)
        runtime.bind_timing_observer(observations.observe)
        pack = packs.evidence_pack()
        policy = CyclePolicy(
            enabled=True,
            symbols=pack.symbol_names(),
            cycle_offset_s=30,
            forecast_deadline_s=600,
            horizons_s=(3600, 14400),
            max_repair=1,
        )
        cycle = BrainCycleEngine(
            runtime,
            clock,
            build_pack=lambda _cut, _symbols: PackBuild(pack, ()),
            exchange_ms=lambda: clock.now_utc_ns() // NS_PER_MS,
            policy=lambda: policy,
            prepare=compile_forecast_call,
        )
        try:
            yield World(clock, runtime, producer, identity, observations, cycle, policy)
        finally:
            try:
                await cycle.close()
            finally:
                await runtime.close()


def test_p7_same_owner_captures_actual_original_without_publication_or_debit(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with actual_owner(tmp_path, BracketClock(old.AT_NS + 123, NS_PER_MS)) as world:
            calls: list[OriginalDeadlineV1] = []
            before = world.runtime.journal.replay()
            budget = world.runtime.budget.view(P)

            def factory() -> OriginalDeadlineV1:
                original = world.original()
                calls.append(original)
                return original

            def fresh() -> ExchangeTimingV1:
                world.clock.advance_ns(NS_PER_MS)
                return world.runtime.observe_timing()

            original, window = world.producer.capture_original_call_window(factory, observe=fresh)
            assert len(calls) == 1
            assert original is calls[0]
            point = original.origin.observation
            assert point is not None
            assert point.host_utc_ns % NS_PER_MS == 123
            assert window.issued_mono_ns == point.monotonic_ns
            assert window.expires_mono_ns == (
                point.monotonic_ns + original.deadline_utc_ns - point.host_utc_ns
            )
            assert window.boot_id == world.identity.boot
            assert window.time_namespace == world.identity.namespace
            current = world.runtime.observe_timing().observation
            assert current is not None
            assert current.selected_sample != point.selected_sample
            assert world.runtime._invocations is world.producer
            assert world.runtime.journal.replay() == before
            assert world.runtime.budget.view(P) == budget

    asyncio.run(run())


@pytest.mark.parametrize("missing", ["bracket", "publisher"])
def test_p7_missing_original_owner_refuses_before_factory(tmp_path: Path, missing: str) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS) if missing == "bracket" else BracketClock(old.AT_NS)
        async with actual_owner(tmp_path, clock) as world:
            producer = (
                world.producer
                if missing == "bracket"
                else CoreInvocationProducer(world.runtime.journal, clock)
            )
            calls = 0
            before = world.runtime.journal.replay()

            def factory() -> OriginalDeadlineV1:
                nonlocal calls
                calls += 1
                return world.original()

            with pytest.raises(RuntimeRefusedError) as refused:
                producer.capture_original_call_window(factory, observe=world.runtime.observe_timing)
            assert refused.value.args == (
                "ACCOUNT_CONTEXT_UNAVAILABLE"
                if missing == "bracket"
                else "ORIGINAL_CLOCK_OWNER_REQUIRED",
            )
            assert calls == 0
            assert world.runtime.journal.replay() == before

    asyncio.run(run())


@pytest.mark.parametrize("changed", ["boot", "namespace"])
def test_p7_original_window_rejects_changed_current_identity(tmp_path: Path, changed: str) -> None:
    async def run() -> None:
        async with actual_owner(tmp_path, BracketClock(old.AT_NS)) as world:
            before = world.runtime.journal.replay()

            def factory() -> OriginalDeadlineV1:
                original = world.original()
                if changed == "boot":
                    world.identity.boot = "11234567-0123-4567-89ab-0123456789ab"
                else:
                    world.identity.namespace = "time:[7]"
                return original

            with pytest.raises(RuntimeRefusedError) as refused:
                world.producer.capture_original_call_window(
                    factory, observe=world.runtime.observe_timing
                )
            assert refused.value.args == ("ACCOUNT_CONTEXT_UNAVAILABLE",)
            assert world.runtime.journal.replay() == before

    asyncio.run(run())


@pytest.mark.parametrize("unknown", ["prior_capture", "offset", "elapsed"])
def test_p7_prior_baseline_origin_unknown_source_and_consumed_cap_cannot_mint(
    tmp_path: Path, unknown: str
) -> None:
    async def run() -> None:
        async with actual_owner(tmp_path, BracketClock(old.AT_NS)) as world:
            # A real point captured BEFORE the pair is not repaired/resampled afterward.
            prior = world.original()
            if unknown == "prior_capture":
                world.clock.advance_ns(NS_PER_MS)
            before = world.runtime.journal.replay()

            def factory() -> OriginalDeadlineV1:
                return prior if unknown == "prior_capture" else world.original()

            def fresh() -> ExchangeTimingV1:
                if unknown == "offset":
                    world.observations.unavailable = True
                elif unknown == "elapsed":
                    point = prior.origin.observation
                    assert point is not None
                    world.clock.advance_ns(prior.deadline_utc_ns - point.host_utc_ns)
                return world.runtime.observe_timing()

            with pytest.raises(RuntimeRefusedError) as refused:
                world.producer.capture_original_call_window(factory, observe=fresh)
            assert refused.value.args == ("ACCOUNT_CONTEXT_UNAVAILABLE",)
            assert world.runtime.journal.replay() == before

    asyncio.run(run())


@pytest.mark.parametrize("bound", ["parent", "call_ttl"])
def test_p7_per_call_reuses_original_parent_and_existing_ttl(tmp_path: Path, bound: str) -> None:
    async def run() -> None:
        # Existing declared policy is offset30 + deadline600, not a new timeout.
        start = old.AT_NS if bound == "parent" else (packs.AS_OF_MS + 30 * 1000) * NS_PER_MS
        async with actual_owner(tmp_path, BracketClock(start)) as world:
            original, parent = world.producer.capture_original_call_window(
                world.original, observe=world.runtime.observe_timing
            )
            before = world.runtime.journal.replay()
            now = world.clock.monotonic_ns()
            child = world.producer.capture_work_call_window(parent)
            assert child.issued_mono_ns == now
            assert child.expires_mono_ns == min(
                parent.expires_mono_ns, now + CALL_EXPORT_MAX_LIFETIME_NS
            )
            if bound == "parent":
                assert child.expires_mono_ns == parent.expires_mono_ns
            else:
                assert child.expires_mono_ns < parent.expires_mono_ns
            assert (child.boot_id, child.time_namespace) == (parent.boot_id, parent.time_namespace)
            point = original.origin.observation
            assert point is not None
            assert parent.expires_mono_ns == (
                point.monotonic_ns + original.deadline_utc_ns - point.host_utc_ns
            )
            assert world.runtime.journal.replay() == before

    asyncio.run(run())


@pytest.mark.parametrize("lost", ["boot", "namespace", "elapsed", "publisher"])
def test_p7_child_call_refuses_lost_domain_or_consumed_original_cap(
    tmp_path: Path, lost: str
) -> None:
    async def run() -> None:
        async with actual_owner(tmp_path, BracketClock(old.AT_NS)) as world:
            _original, parent = world.producer.capture_original_call_window(
                world.original, observe=world.runtime.observe_timing
            )
            producer = world.producer
            if lost == "boot":
                world.identity.boot = "11234567-0123-4567-89ab-0123456789ab"
            elif lost == "namespace":
                world.identity.namespace = "time:[7]"
            elif lost == "elapsed":
                world.clock.advance_ns(parent.expires_mono_ns - world.clock.monotonic_ns())
            else:
                producer = CoreInvocationProducer(world.runtime.journal, world.clock)
            before = world.runtime.journal.replay()
            with pytest.raises(RuntimeRefusedError) as refused:
                producer.capture_work_call_window(parent)
            assert refused.value.args == (
                "WORK_CLOCK_OWNER_REQUIRED"
                if lost == "publisher"
                else "ACCOUNT_CONTEXT_UNAVAILABLE",
            )
            assert world.runtime.journal.replay() == before

    asyncio.run(run())


def test_p7_pair_preserves_real_factory_failure_identity_without_blanket_hold(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with actual_owner(tmp_path, BracketClock(old.AT_NS)) as world:
            original_error = OSError("synthetic baseline source failed")
            before = world.runtime.journal.replay()

            def failed_factory() -> OriginalDeadlineV1:
                raise original_error

            with pytest.raises(OSError, match="synthetic baseline source failed") as caught:
                world.producer.capture_original_call_window(
                    failed_factory, observe=world.runtime.observe_timing
                )
            assert caught.value is original_error
            assert world.runtime.journal.replay() == before

    asyncio.run(run())
