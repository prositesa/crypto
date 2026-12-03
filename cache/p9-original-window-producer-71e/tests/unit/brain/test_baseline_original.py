"""Actual cycle composition over declared market/clock DATA, never native authority.

This control imports no proposed baseline class. It can measure the original
full P9 cycle before the feature is installed without a collection failure.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Final

from tests.unit.brain.score_builders import T0, alternating_closes, hours
from tests.unit.config.support import valid_bootstrap
from tests.unit.domain.market_support import book_top, make_record, mark_tick
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild, PackBuilder, PackPolicy
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime
from trader.config.secret_scan import looks_like_secret
from trader.config.settings import build_settings
from trader.sys.service.brain_admin import SettingsFile, snapshot
from trader.sys.service.brain_cycle import cycle_policy, production_cycle
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_records import AiDispatchRecord, AiDispatchRecordV2, CycleStartedRecord
from trader_domain.brain_specs import SPECS
from trader_domain.brain_targets import HOUR_MS
from trader_domain.candles import Candle, Timeframe
from trader_domain.clock import (
    NS_PER_MS,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ManualClock,
    OffsetEstimate,
    OffsetSample,
)
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.contract_family import ContractFamily, SessionGroup
from trader_domain.market_models import SymbolSnapshot
from trader_domain.market_quality import DataState, SymbolVerdict
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path

CUT: Final = T0 + 200 * HOUR_MS
COUNTS: Final = (24, 32, 48, 30, 30)


class OriginalMarketData:
    """Closed hourly inputs for the real PackBuilder, explicitly unit DATA."""

    def snapshot(self, _symbol: str) -> SymbolSnapshot:
        return SymbolSnapshot(
            record=make_record(),
            top=book_top(event_ms=CUT - 1, tx_ms=CUT - 1),
            top_received_mono_ns=0,
            mark=mark_tick(event_ms=CUT - 1),
            mark_received_mono_ns=0,
        )

    def verdict(self, _symbol: str) -> SymbolVerdict:
        return SymbolVerdict(
            symbol="BTCUSDT",
            family=ContractFamily.CRYPTO_PERPETUAL,
            session_group=SessionGroup.NONE,
            state=DataState.FRESH,
            own_state=DataState.FRESH,
            excluded=False,
            provisional=False,
            inputs=(),
            reasons=(),
            gate_open=True,
            ntc_codes=(),
            as_of_mono_ns=0,
        )

    def closed_candles(
        self, _symbol: str, timeframe: Timeframe, count: int, _until_exch_ms: int
    ) -> tuple[Candle, ...]:
        if timeframe is not Timeframe.H1 or count == 0:
            return ()
        return tuple(hours(alternating_closes(200), end_ms=CUT))[-count:]


class OriginalUnitExchangeTime:
    """Declared unit clock DATA over actual ManualClock; no server sample claim."""

    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock

    def observe(self) -> OwnedExchangeObservation:
        utc, mono = self.clock.now_utc_ns(), self.clock.monotonic_ns()
        snapshot = ClockOffsetSnapshot(
            policy=ClockOffsetPolicy(),
            samples=(OffsetSample(0, 0, 0, utc, mono, utc // NS_PER_MS),),
            invalidated=False,
        )
        return OwnedExchangeObservation(
            VenueId.BINANCE, snapshot.project(host_utc_ns=utc, monotonic_ns=mono)
        )

    def estimate(self) -> OffsetEstimate:
        return self.observe().point.estimate

    def corrected_utc_ns(self) -> int:
        return self.observe().point.host_utc_ns

    def signing_timestamp_ms(self) -> int:
        raise RuntimeError("unit observation supplies no signing authority")


def test_actual_disabled_cycle_keeps_a_durable_quota_free_cohort(tmp_path: Path) -> None:
    async def run() -> None:
        clock = ManualClock(CUT * NS_PER_MS)
        journal_dir, settings_dir, pack_dir = (
            tmp_path / name for name in ("journal", "settings", "packs")
        )
        for directory in (journal_dir, settings_dir, pack_dir):
            directory.mkdir(mode=0o700)
        base = build_settings(valid_bootstrap())
        policy, models = snapshot(base)
        with (
            BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal,
            PackStore(pack_dir) as packs,
        ):
            runtime = BrainRuntime(
                journal,
                clock,
                policy,
                SPECS,
                models,
                prompt_guard=looks_like_secret,
                charter_hash=None,
            )
            files = SettingsFile(settings_dir, journal, base)
            try:
                builder = PackBuilder(OriginalMarketData(), PackPolicy(COUNTS))
                builds: list[tuple[int, tuple[str, ...]]] = []

                def build(cut: int, symbols: tuple[str, ...]) -> PackBuild:
                    builds.append((cut, symbols))
                    result = builder.build(cut, symbols)
                    assert result.pack is not None
                    packs.put(result.pack)
                    return result

                engine = production_cycle(
                    runtime, files, build, OriginalUnitExchangeTime(clock), packs
                )
                before = journal.replay()
                try:
                    assert cycle_policy(files).enabled is False
                    assert (await engine.run_boundary(CUT)).state == "DISABLED"
                    added = journal.replay()[len(before) :]
                    assert not any(
                        isinstance(
                            e.record, (AiDispatchRecord, AiDispatchRecordV2, CycleStartedRecord)
                        )
                        for e in added
                    )
                    assert builds
                    assert any(e.record.kind.value == "BASELINE_COHORT" for e in added)
                finally:
                    await engine.close()
                    await runtime.close()
            finally:
                files.close()

    asyncio.run(run())
