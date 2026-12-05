"""Partial actual read packets cannot become a complete native startup observation.

The connection peer is declared model DATA. The original SafeBox read codec,
Binance parser, Recon pass, native source and Store run unchanged; this fixture
establishes neither configured keys nor installed IMAGE/LIVE authority.
"""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack, closing
from typing import TYPE_CHECKING

import pytest

from tests.contract.venue.fixtures import world
from tests.safebox.gate.fakes import BOOT_B, FakeClock
from tests.unit.adapters.binance.test_recon_reads import LISTING, sent
from tests.unit.recon.test_primary_recovery import OneWayGate
from tests.unit.recon.test_recon_fakebinance import Corrected
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_lost_primary_native import AccountFrame
from tests.unit.store.test_order_machine import machine_rig
from trader.adapters.base.sbox_verbs import GateReadRequest, SboxGateReader
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.config import keys
from trader.recon.recon import Recon, ReconKeys
from trader.sys.service.recon_runtime import NativeLocalStateSource, NativeReconHeldError
from trader.sys.service.sbox_channel import NativeImageChannelProfile, NativeReadOpener
from trader.sys.venues.registry import RetainedAccountReader
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_safebox.gate.journal import Journal

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.guard_wire import GateOutcome


@pytest.mark.parametrize("fault", ["failed", "partial"])
def test_native_startup_keeps_failed_or_partial_original_fill_packet_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """One USD-M reader's incomplete original return is never an empty FULL account."""
    settings = settings_at(tmp_path / "settings")
    venue, venue_clock = world()
    gate_directory = tmp_path / "gate"
    gate_directory.mkdir(mode=0o700)
    core_directory = tmp_path / "core"
    core_directory.mkdir(mode=0o700)
    with (
        machine_rig(core_directory) as current,
        closing(Journal(gate_directory, boot_id=BOOT_B, clock=FakeClock())) as journal,
    ):
        clock = current.risk.runtime.clock
        assert type(clock) is ManualClock
        venue_clock.step_utc_ns(clock.now_utc_ns() - venue_clock.now_utc_ns())

        class FaultAtOriginalFillRead(OneWayGate):
            def __init__(self) -> None:
                super().__init__(venue)
                self.failed_reads = 0
                self.seen: list[tuple[GateReadRequest, int]] = []

            async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
                self.seen.append((request, deadline_ns))
                assert clock.monotonic_ns() < deadline_ns
                if request.read_id.endswith("USER-TRADES"):
                    self.failed_reads += 1
                    if fault == "failed":
                        return sent(request.request_id, {}, status=503)
                    # One full documented request page leaves later rows unknown.
                    # The original parser, not a donated ClassifiedOutcome,
                    # decides that these 70 rows cannot prove completeness.
                    assert request.params["limit"] == "70"
                    return sent(request.request_id, [{"orderId": row} for row in range(1, 71)])
                return await super().read(request, deadline_ns=deadline_ns)

        exchange = FaultAtOriginalFillRead()

        async def open_model(opener: NativeReadOpener, *, deadline_ns: int) -> AccountFrame:
            assert opener._purpose == "gate.read"
            return AccountFrame(exchange, journal, opener._purpose, deadline_ns)

        monkeypatch.setattr(NativeReadOpener, "open", open_model)
        financial_before = current.risk.durable.repository.financial_snapshot()

        async def scenario() -> None:
            async with AsyncExitStack() as owned:
                profile = NativeImageChannelProfile(settings, clock)
                owned.push_async_callback(profile.close)
                opener = NativeReadOpener(clock, profile_source=profile, purpose="gate.read")
                owned.push_async_callback(opener.close)
                gate = SboxGateReader(opener, clock)
                reader = BinanceReconReads(
                    current.record.scope, reader=gate, clock=clock, listing=LISTING
                )
                policy = ReconKeys.from_settings(
                    settings,
                    settle_window_ms=settings.get(keys.EXEC_SETTLE_WINDOW_MS),
                    indeterminate_recheck_ms=settings.get(keys.EXEC_INDETERMINATE_RECHECK_MS),
                    reduce_only_attempts=settings.get(keys.EXEC_RETRY_REDUCE_ONLY_ATTEMPTS),
                )
                account = RetainedAccountReader(
                    venue=current.record.scope.venue_id,
                    clock=clock,
                    max_age_ms=policy.account_max_age_ms,
                )
                source = NativeLocalStateSource(
                    current.risk.runtime,
                    current.risk.durable,
                    current.machine,
                    book=current.record.scope.book,
                    venue_id=current.record.scope.venue_id,
                )
                recon = Recon(
                    book=current.record.scope.book,
                    venue_id=current.record.scope.venue_id,
                    reads={ContractVenue.USD_M: reader},
                    clock=clock,
                    corrected=Corrected(clock),
                    local=source,
                    keys=policy,
                    boot_id=current.machine.boot_id,
                    account=account,
                    async_local=source,
                )
                source.bind_recon(recon, account, settings=settings)
                await source.start(settings)
                owned.push_async_callback(source.quiesce)
                graph = source._read_graph
                assert graph == ((ContractVenue.USD_M, reader),)
                with pytest.raises(
                    NativeReconHeldError, match="RECON_COMPLETE_NATIVE_FILLS_REQUIRED"
                ):
                    await recon.full("STARTUP_PARTIAL_READ", boot=True, execute=False)
                assert exchange.failed_reads == 1
                assert exchange.seen
                assert all(request.segment == "USD_M" for request, _deadline in exchange.seen)
                assert source._read_graph is graph
                assert recon._pass_task is None
                assert recon.passes == []
                assert source._adopting is None
                assert source._jobs is not None
                assert not source._jobs.uncollected
                assert current.risk.durable.repository.financial_snapshot() == financial_before
            assert source._owned_jobs is not None
            assert source._owned_jobs.physical_reaped

        asyncio.run(scenario())
        assert current.risk.durable.repository.financial_snapshot() == financial_before
