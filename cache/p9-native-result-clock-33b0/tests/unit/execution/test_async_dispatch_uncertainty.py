"""Actual Store TX2 with an async barrier and clock-metadata DATA, no send authority.

The original observation spy verifies actual durable SENT before a synthetic byte.
ManualClock and the controlled claim are not a native Clock epoch or financial owner.
"""

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_dispatch import BOUNDS, ContextRig, context_rig
from tests.unit.execution.test_dispatch_runtime import (
    ObservedWrites,
    command,
    native_row,
    ready,
    stored,
)
from trader.execution.dispatch import DispatchObservation, DispatchStage, dispatch, send_window
from trader_domain.exec_journal import DispatchRecord
from trader_domain.outcomes import ClassifiedWriteOutcome, OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from trader_domain.venue_ports import VenueWrites

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
DEADLINE_NS = 1_000_000_000


class CurrentUncertainty:
    def __init__(self) -> None:
        self.value: object = 0
        self.samples: list[object] = []

    def uncertainty_ns(self) -> int | None:
        self.samples.append(self.value)
        return cast("int | None", self.value)


class HeldClaim:
    """Deliberate async DATA wait followed by the ORIGINAL real journal CAS."""

    def __init__(self, current: ContextRig) -> None:
        self.current = current
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.calls: list[tuple[DispatchRecord, int]] = []

    async def claim_sent_async(self, record: DispatchRecord, *, deadline_ns: int) -> bool:
        assert record is not self.current.record
        assert record.body() == self.current.record.body()
        self.calls.append((record, deadline_ns))
        self.entered.set()
        await self.release.wait()
        return self.current.journal.claim_sent(record)


async def held_handoff(
    current: ContextRig,
    ports: ObservedWrites,
    claim: HeldClaim,
    uncertainty: CurrentUncertainty | None,
) -> DispatchObservation:
    return await dispatch(
        current.journal,
        cast("VenueWrites", ports),
        WriteOperation.ORDER_NEW,
        native_row(current),
        command(current),
        current.record,
        current.clock,
        boot_id=current.record.tx2_boot_id,
        deadline_ns=DEADLINE_NS,
        bounds=BOUNDS,
        claim_owner=claim,
        uncertainty=uncertainty,
    )


@pytest.mark.parametrize("bad", [None, True, -1, 0.0, "0", 500_000_001])
def test_bad_current_uncertainty_after_actual_async_claim_holds_sent_without_post(
    tmp_path: Path, bad: object
) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        ports, claim, uncertainty = (
            ObservedWrites(current),
            HeldClaim(current),
            CurrentUncertainty(),
        )

        async def scenario() -> None:
            task = asyncio.create_task(held_handoff(current, ports, claim, uncertainty))
            try:
                await asyncio.wait_for(claim.entered.wait(), WAIT_S)
                assert stored(current).state == "CREATED"
                assert uncertainty.samples == []
                assert ports.calls == []
                uncertainty.value = bad
                claim.release.set()
                result = await task
                assert result.stage is DispatchStage.CLAIMED_NOT_SENT
                assert result.result is not None
                assert result.result.outcome.outcome_class is OutcomeClass.NOT_SENT
                assert result.result.outcome.rule == "dispatch:claimed_clock_uncertainty"
                assert isinstance(result.result.outcome, ClassifiedWriteOutcome)
                assert result.result.outcome.reason_code is RiskCode.CLOCK_SKEW
                assert stored(current).state == "SENT"
                assert current.journal.record(current.record.key) == current.record
                assert uncertainty.samples == [bad]
                assert ports.calls == []
                assert len(claim.calls) == 1
                assert claim.calls[0][1] == send_window(current.record, BOUNDS)[0]
                assert current.clock.monotonic_ns() < DEADLINE_NS
            finally:
                claim.release.set()
                await asyncio.gather(task, return_exceptions=True)

        asyncio.run(scenario())


@pytest.mark.parametrize("value", [0, 499_999_999, 500_000_000])
def test_valid_current_uncertainty_including_exact_bound_preserves_one_original_write(
    tmp_path: Path, value: int
) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        ports, claim, uncertainty = (
            ObservedWrites(current),
            HeldClaim(current),
            CurrentUncertainty(),
        )

        async def scenario() -> None:
            task = asyncio.create_task(held_handoff(current, ports, claim, uncertainty))
            try:
                await asyncio.wait_for(claim.entered.wait(), WAIT_S)
                uncertainty.value = value
                claim.release.set()
                result = await task
                assert result.stage is DispatchStage.OBSERVED
                assert stored(current).state == "SENT"
                assert len(ports.calls) == len(claim.calls) == 1
                assert uncertainty.samples == [value]
                assert current.journal.record(current.record.key) == current.record
            finally:
                claim.release.set()
                await asyncio.gather(task, return_exceptions=True)

        asyncio.run(scenario())


def test_missing_optional_uncertainty_keeps_actual_async_claim_legacy_handoff(
    tmp_path: Path,
) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        ports, claim = ObservedWrites(current), HeldClaim(current)

        async def scenario() -> None:
            task = asyncio.create_task(held_handoff(current, ports, claim, None))
            try:
                await asyncio.wait_for(claim.entered.wait(), WAIT_S)
                claim.release.set()
                result = await task
                assert result.stage is DispatchStage.OBSERVED
                assert len(ports.calls) == len(claim.calls) == 1
                assert stored(current).state == "SENT"
            finally:
                claim.release.set()
                await asyncio.gather(task, return_exceptions=True)

        asyncio.run(scenario())


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    riskcode_clock_skew: str = RiskCode.CLOCK_SKEW
    assert riskcode_clock_skew == "NTC.CLOCK_SKEW"
