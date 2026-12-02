"""Actual clock/identity/cycle-factory ports with declared synthetic unit DATA.

The real publisher and Core producer share one clock/source; test identities,
transport and directory profile prove no native boot/mount/authentication,
execution, completion, retirement or financial authority. No model is called.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain import test_original_timing_runtime as timing
from tests.unit.brain.test_budget import P
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing explicit synthetic directory-custody profile.
from trader.agent.brain.cycle import BrainCycleEngine, CyclePolicy
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.prompts import compile_forecast_call
from trader.agent.brain.runtime import CoreInvocationProducer, RuntimeRefusedError
from trader.sys.service.brain_account_context import ContextIdentity
from trader_domain.clock import NS_PER_MS, ClockBracketRead, ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_records import ExchangeTimingV1, OriginalDeadlineV1


class BracketClock(ManualClock):
    """Declared test clock: all bracket readings come from this same clock."""

    def read_bracket(self) -> ClockBracketRead:
        before = self.monotonic_ns()
        utc = self.now_utc_ns()
        after = self.monotonic_ns()
        return ClockBracketRead(
            monotonic_before_ns=before, host_utc_ns=utc, monotonic_after_ns=after
        )


def cycle(rig: timing.Rig) -> tuple[BrainCycleEngine, CyclePolicy]:
    pack = packs.evidence_pack()
    policy = CyclePolicy(
        enabled=True,
        symbols=tuple(sorted(pack.symbol_names())),
        cycle_offset_s=30,
        forecast_deadline_s=600,
        horizons_s=(3600, 14400),
        max_repair=1,
    )
    engine = BrainCycleEngine(
        rig.runtime,
        rig.clock,
        build_pack=lambda _cut, _symbols: PackBuild(pack, ()),
        exchange_ms=lambda: rig.clock.now_utc_ns() // NS_PER_MS,
        policy=lambda: policy,
        prepare=compile_forecast_call,
    )
    return engine, policy


def test_actual_original_factory_and_same_publisher_capture_one_measured_window(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        clock = BracketClock(old.AT_NS + 123, 100 * NS_PER_MS)
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=clock
        ) as rig:
            producer = rig.runtime._invocations
            assert producer is not None
            engine, policy = cycle(rig)
            original: list[OriginalDeadlineV1] = []
            before = rig.journal.replay()
            budget = rig.runtime.budget.view(P)
            rig.observations.offset_ns = NS_PER_MS + 77

            def factory() -> OriginalDeadlineV1:
                result = engine._original_deadline(packs.AS_OF_MS, policy)
                original.append(result)
                return result

            def observe_current() -> ExchangeTimingV1:
                # A genuinely later selected sample is allowed, not SHA-equal to origin.
                clock.advance_ns(NS_PER_MS)
                return rig.runtime.observe_timing()

            try:
                deadline, window = producer.capture_original_call_window(
                    factory, observe=observe_current
                )
                assert len(original) == 1
                assert deadline is original[0]
                origin = deadline.origin.observation
                assert origin is not None
                assert origin.host_utc_ns % NS_PER_MS == 123
                assert window.issued_mono_ns == origin.monotonic_ns
                assert window.expires_mono_ns == (
                    origin.monotonic_ns + deadline.deadline_utc_ns - origin.host_utc_ns
                )
                assert window.boot_id == status_data._IdentityData().measure().boot_id
                assert window.time_namespace == "kernel-global"
                current = rig.runtime.observe_timing().observation
                assert current is not None
                assert current.selected_sample != origin.selected_sample
                call = producer.capture_work_call_window(window)
                assert call.issued_mono_ns >= window.issued_mono_ns
                assert call.expires_mono_ns <= window.expires_mono_ns
                assert rig.journal.replay() == before
                assert rig.runtime.budget.view(P) == budget
                assert rig.channel.sent.empty()
            finally:
                await engine.close()

    asyncio.run(run())


@pytest.mark.parametrize("missing", ["bracket", "publisher"])
def test_missing_original_clock_owner_holds_before_invoking_factory(
    tmp_path: Path, owned_status_files: Path, missing: str
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS) if missing == "bracket" else BracketClock(old.AT_NS)
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=clock
        ) as rig:
            producer = (
                rig.runtime._invocations
                if missing == "bracket"
                else CoreInvocationProducer(rig.journal, clock)
            )
            assert producer is not None
            engine, policy = cycle(rig)
            calls = 0
            before = rig.journal.replay()

            def factory() -> OriginalDeadlineV1:
                nonlocal calls
                calls += 1
                return engine._original_deadline(packs.AS_OF_MS, policy)

            try:
                with pytest.raises(RuntimeRefusedError) as refused:
                    producer.capture_original_call_window(
                        factory, observe=rig.runtime.observe_timing
                    )
                expected = (
                    "ACCOUNT_CONTEXT_UNAVAILABLE"
                    if missing == "bracket"
                    else "ORIGINAL_CLOCK_OWNER_REQUIRED"
                )
                assert refused.value.args == (expected,)
                assert calls == 0
                assert rig.journal.replay() == before
                assert rig.channel.sent.empty()
            finally:
                await engine.close()

    asyncio.run(run())


@pytest.mark.parametrize("changed", ["boot", "namespace"])
def test_original_window_rejects_identity_change_between_actual_brackets(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, changed: str
) -> None:
    async def run() -> None:
        clock = BracketClock(old.AT_NS)
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=clock
        ) as rig:
            producer = rig.runtime._invocations
            assert producer is not None
            engine, policy = cycle(rig)
            before = rig.journal.replay()
            identity = status_data._IdentityData().measure()
            replacement = ContextIdentity(
                "11234567-0123-4567-89ab-0123456789ab" if changed == "boot" else identity.boot_id,
                "time:[7]" if changed == "namespace" else identity.time_namespace,
            )
            try:
                with monkeypatch.context() as source:

                    def factory() -> OriginalDeadlineV1:
                        original = engine._original_deadline(packs.AS_OF_MS, policy)
                        # Fault the declared ContextIdentityReader port, not a persisted record.
                        source.setattr(
                            status_data._IdentityData, "measure", lambda _self: replacement
                        )
                        return original

                    with pytest.raises(RuntimeRefusedError) as refused:
                        producer.capture_original_call_window(
                            factory, observe=rig.runtime.observe_timing
                        )
                    assert refused.value.args == ("ACCOUNT_CONTEXT_UNAVAILABLE",)
                assert rig.journal.replay() == before
                assert rig.channel.sent.empty()
            finally:
                await engine.close()

    asyncio.run(run())


@pytest.mark.parametrize("unavailable", ["stale_origin", "offset", "expired"])
def test_original_window_never_mints_from_stale_unknown_or_consumed_factory(
    tmp_path: Path, owned_status_files: Path, unavailable: str
) -> None:
    async def run() -> None:
        clock = BracketClock(old.AT_NS)
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=clock
        ) as rig:
            producer = rig.runtime._invocations
            assert producer is not None
            engine, policy = cycle(rig)
            before = rig.journal.replay()
            old_origin = engine._original_deadline(packs.AS_OF_MS, policy)
            if unavailable == "stale_origin":
                clock.advance_ns(NS_PER_MS)

            def factory() -> OriginalDeadlineV1:
                if unavailable == "stale_origin":
                    return old_origin  # Actual earlier factory result, not a rewritten record.
                return engine._original_deadline(packs.AS_OF_MS, policy)

            def observe_current() -> ExchangeTimingV1:
                if unavailable == "offset":
                    rig.observations.unavailable = True
                elif unavailable == "expired":
                    origin = old_origin.origin.observation
                    assert origin is not None
                    clock.advance_ns(old_origin.deadline_utc_ns - origin.host_utc_ns)
                return rig.runtime.observe_timing()

            try:
                with pytest.raises(RuntimeRefusedError) as refused:
                    producer.capture_original_call_window(factory, observe=observe_current)
                assert refused.value.args == ("ACCOUNT_CONTEXT_UNAVAILABLE",)
                assert rig.journal.replay() == before
                assert rig.channel.sent.empty()
            finally:
                rig.observations.unavailable = False
                await engine.close()

    asyncio.run(run())
