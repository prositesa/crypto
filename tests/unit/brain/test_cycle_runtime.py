"""Privileged B8 composition over actual private settings and pack storage.

The exchange facade below is a unit owner substitute only; no native clock,
portal identity, provider authentication, SI6 charter or IMAGE claim follows.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.unit.brain import pack_builders as packs
from tests.unit.brain.test_admin import owners, request
from trader.agent.brain.cycle import CycleRefusedError
from trader.agent.brain.pack import PackBuild
from trader.sys.service.brain_cycle import cycle_policy, production_cycle
from trader.sys.service.brain_packs import PackStore
from trader_domain import brain_adminwire as aw
from trader_domain.brain_records import AiDispatchRecord, BaselineCohortRecord, CycleSkippedRecord

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.clock import OffsetEstimate


class UnitExchangeTime:
    def __init__(self) -> None:
        self.ns = packs.AS_OF_MS * 1_000_000
        self.unavailable = False
        self.reads = 0

    def corrected_utc_ns(self) -> int:
        self.reads += 1
        if self.unavailable:
            raise CycleRefusedError("UNIT_CLOCK_UNAVAILABLE")
        return self.ns

    def estimate(self) -> OffsetEstimate:
        raise RuntimeError("unit facade has no measured estimate")

    def signing_timestamp_ms(self) -> int:
        raise RuntimeError("unit facade has no signing authority")


def test_actual_settings_and_pack_store_composition_refuses_missing_si6_before_ai_dispatch(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        with owners(tmp_path) as (_base, _clock, journal, runtime, files, controller):
            directory = tmp_path / "packs"
            directory.mkdir(mode=0o700)
            store = PackStore(directory)
            try:
                pack = packs.evidence_pack()
                store.put(pack)
                # Independent read through the actual canonical hash-bound owner.
                assert store.get(pack.content_sha256()) == pack
                builds = []

                def build(cut: int, symbols: tuple[str, ...]) -> PackBuild:
                    builds.append((cut, symbols))
                    return PackBuild(pack, ())

                exchange = UnitExchangeTime()
                engine = production_cycle(runtime, files, build, exchange, store)
                controller.bind_cycle_wake(engine.wake)
                result = controller.handle(
                    request(
                        files,
                        changes=(
                            aw.SettingChangeV2(key="ai.early.enabled", value=True),
                            aw.SettingChangeV2(
                                key="ai.early.symbols", value=("BTCUSDT", "ETHUSDT")
                            ),
                        ),
                    )
                )
                assert type(result) is aw.AdminStateV2
                assert cycle_policy(files).enabled is True
                assert cycle_policy(files).symbols == ("BTCUSDT", "ETHUSDT")
                before = journal.replay()
                assert (await engine.run_boundary(packs.AS_OF_MS)).state == "CAPABILITY_UNAVAILABLE"
                assert builds == [(pack.as_of_exch_ms, ("BTCUSDT", "ETHUSDT"))]
                cohorts = tuple(
                    e.record
                    for e in journal.replay()[len(before) :]
                    if isinstance(e.record, BaselineCohortRecord)
                )
                assert len(cohorts) == 1
                assert cohorts[0].pack_sha256 == pack.content_sha256()
                assert type(journal.replay()[-1].record) is CycleSkippedRecord
                assert not any(
                    type(e.record) is AiDispatchRecord for e in journal.replay()[len(before) :]
                )
                await engine.close()
                await runtime.close()
            finally:
                store.close()

    asyncio.run(run())


def test_heap_waits_on_owner_clock_failure_and_wakes_from_configuration_without_host_fallback(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        with owners(tmp_path) as (_base, _clock, journal, runtime, files, _controller):
            exchange = UnitExchangeTime()
            exchange.unavailable = True
            directory = tmp_path / "packs"
            directory.mkdir(mode=0o700)
            store = PackStore(directory)
            engine = production_cycle(
                runtime, files, lambda _cut, _symbols: PackBuild(None, ()), exchange, store
            )
            before = journal.replay()
            await engine.start()
            # Scheduling yields only; it does not advance any supplied clock.
            await asyncio.sleep(0)
            assert engine.last_refusal == "EXCHANGE_CLOCK_UNAVAILABLE"
            assert exchange.reads == 1
            assert journal.replay() == before
            exchange.unavailable = False
            engine.wake()
            await asyncio.sleep(0)
            assert exchange.reads >= 2
            assert journal.replay() == before  # not at boundary+offset, never catch up calls.
            await engine.close()
            await runtime.close()
            store.close()

    asyncio.run(run())


def test_actual_human_settings_supply_pool_minimum_without_changing_budget(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, _clock, journal, runtime, files, controller):
        directory = tmp_path / "packs"
        directory.mkdir(mode=0o700)
        with PackStore(directory) as store:
            engine = production_cycle(
                runtime,
                files,
                lambda _cut, _symbols: PackBuild(None, ()),
                UnitExchangeTime(),
                store,
            )
            assert engine.pool is not None
            assert engine.pool.minimum_ok() == 1
            budget = runtime.budget
            result = controller.handle(
                request(files, changes=(aw.SettingChangeV2(key="ensemble.pool.min_ok", value=2),))
            )
            assert type(result) is aw.AdminStateV2
            assert engine.pool.minimum_ok() == 2
            assert runtime.budget is budget
            before = journal.replay()
            result = controller.handle(
                request(
                    files, changes=(aw.SettingChangeV2(key="ensemble.pool.min_ok", value=True),)
                )
            )
            assert type(result) is aw.AdminRefusedV2
            assert journal.replay() == before
