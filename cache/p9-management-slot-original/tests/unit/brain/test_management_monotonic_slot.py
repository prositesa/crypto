"""One already charged native management cap keeps its slot across a UTC step.

The actual owned STATUS/Core/export/journal rig uses declared unit DATA, not
provider access, native clock qualification or financial authority. This makes
no second request and grants no quota/admission proof from horizon validity.
"""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING

from tests.unit.brain.test_management_horizon import BOOT, DOMAIN, horizon_for, with_horizon
from tests.unit.brain.test_management_monotonic_authority import (
    original_lineage,
    physical_frame,
    retire_unfinished,
)
from tests.unit.brain.test_management_runtime import (
    CALL_WINDOW_NS,
    management_job,
    management_runtime,
)
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Actual owned-file unit DATA fixture.
)
from trader_domain.brain_records import AiDispatchRecord, AiDispatchRecordV2
from trader_domain.clock import DEFAULT_DRIFT_BOUND_PPM, PPM_DIVISOR, WALL_CLOCK_ALLOWANCE_NS

if TYPE_CHECKING:
    from pathlib import Path


def test_original_management_slot_stays_charged_until_actual_monotonic_cap(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            horizon = horizon_for(job, rig.clock, cap_ns=CALL_WINDOW_NS)
            job = with_horizon(job, horizon)
            future = rig.runtime.submit_management_review_job(job)
            try:
                frame = await physical_frame(rig, future)
                _, debit, _ = original_lineage(rig, job, frame, horizon)
                original_debits = tuple(
                    e
                    for e in rig.journal.replay()
                    if isinstance(e.record, AiDispatchRecord | AiDispatchRecordV2)
                )
                assert tuple(
                    e
                    for e in original_debits
                    if isinstance(e.record, AiDispatchRecordV2)
                    and e.record.request_id == job.request.request_id
                ) == (debit,)
                (export,) = tuple(
                    (rig.context_root / "calls").glob(f"{frame.context.call_id}.*.json")
                )
                original_export = export.read_bytes()
                document = json.loads(original_export)
                advance = (
                    horizon.deadline_mono_ns - rig.clock.monotonic_ns() - WALL_CLOCK_ALLOWANCE_NS
                )
                assert advance > 0
                rig.clock.advance_ns(advance)
                remaining = horizon.deadline_mono_ns - rig.clock.monotonic_ns()
                assert remaining == WALL_CLOCK_ALLOWANCE_NS
                before = rig.runtime.budget.view(job.provider_id)
                assert before.hour == 2
                assert before.in_flight == 1
                step = job.request.deadline_utc_ns - rig.clock.now_utc_ns() + 1
                elapsed = rig.clock.monotonic_ns() - horizon.issued_mono_ns
                allowance = (
                    WALL_CLOCK_ALLOWANCE_NS + elapsed * DEFAULT_DRIFT_BOUND_PPM // PPM_DIVISOR
                )
                assert step == remaining + 1
                assert step <= allowance
                original_mono = rig.clock.monotonic_ns()
                rig.clock.step_utc_ns(step)
                assert rig.clock.monotonic_ns() == original_mono
                assert rig.clock.now_utc_ns() == job.request.deadline_utc_ns + 1
                assert export.read_bytes() == original_export
                assert document["boot_id"] == horizon.boot_id == BOOT
                assert document["time_namespace"] == horizon.time_namespace == DOMAIN
                assert document["expires_mono_ns"] == horizon.deadline_mono_ns
                assert document["issued_mono_ns"] <= original_mono < document["expires_mono_ns"]
                assert (
                    horizon.remaining_ns(
                        monotonic_ns=original_mono, boot_id=BOOT, time_namespace=DOMAIN
                    )
                    == remaining
                )
                after = rig.runtime.budget.view(job.provider_id)
                assert after.hour == before.hour
                assert (
                    tuple(
                        e
                        for e in rig.journal.replay()
                        if isinstance(e.record, AiDispatchRecord | AiDispatchRecordV2)
                    )
                    == original_debits
                )
                assert rig.channel.sent.empty()
                assert not future.done()
                assert after.in_flight == 1, (
                    "UTC deadline released an original monotonic-live management slot"
                )
                rig.clock.advance_ns(remaining)
                assert (
                    horizon.remaining_ns(
                        monotonic_ns=rig.clock.monotonic_ns(), boot_id=BOOT, time_namespace=DOMAIN
                    )
                    is None
                )
                assert rig.runtime.budget.view(job.provider_id).in_flight == 0
            finally:
                await retire_unfinished(rig, job, future)

    asyncio.run(run())
