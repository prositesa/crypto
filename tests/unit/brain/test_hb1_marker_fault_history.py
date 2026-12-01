"""Public format/streak controls through actual Runtime; no VaultKey or credential IO."""

from __future__ import annotations

import asyncio
import hashlib
import json
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.test_hb1_completion_boundaries import forecast_text
from tests.unit.brain.test_hb1_result_completion import physical_journal
from tests.unit.brain.test_original_timing_runtime import WAIT_S, ready
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing opt-in real-file custody setup.
from trader_domain.brain_outputs import Abstain
from trader_domain.brain_records import AiCallRecordV4, ProviderBookState
from trader_domain.brain_wire import BrainReason, CallOutcome

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.brain.test_original_timing_runtime import Rig

# Public non-key: the dot envelope has a43-character mixed base64url-shaped
# body and a literal fake check suffix. No key generation/checksum API is used.
DOT_MARKER = "tvk1." + "Ab_-" * 10 + "xyz.public"


@pytest.mark.parametrize("marker", ["tvk1:not-a-key", DOT_MARKER])
def test_actual_vaultkey_dot_envelope_is_refused_in_model_text(
    tmp_path: Path,
    owned_status_files: Path,
    marker: str,
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            _compiled, job = rig.compiled()
            text = forecast_text(job, marker)
            native = rig.connected.answer(
                rig.clock,
                job,
                output_json=text,
                output_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            )
            future = rig.runtime.submit(job)
            await asyncio.wait_for(rig.channel.sent.get(), WAIT_S)
            receipt = rig.runtime.receive(rig.connected.session, native)
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            assert marker.encode("ascii") not in physical_journal(tmp_path / "journal")
            assert isinstance(receipt.parsed, Abstain)
            assert receipt.parsed.reason is BrainReason.INVALID_OUTPUT
            assert rig.runtime.budget.view(native.provider_id).in_flight == 0

    asyncio.run(run())


async def probe_result(rig: Rig, index: int, *, fault: bool, secret: bool = False) -> None:
    job = rig.connected.probe(rig.clock, index)
    fields: dict[str, object] = {}
    if fault:
        fields = {
            "outcome": CallOutcome.ABSTAIN,
            "reason": BrainReason.CLI_ERROR,
            "output_json": None,
            "output_sha256": None,
        }
    elif secret:
        text = json.dumps({"ok": True, "echo": "brain-canary@example.invalid"})
        fields = {"output_json": text, "output_sha256": hashlib.sha256(text.encode()).hexdigest()}
    native = rig.connected.answer(rig.clock, job, **fields)
    future = rig.runtime.submit(job)
    await asyncio.wait_for(rig.channel.sent.get(), WAIT_S)
    receipt = rig.runtime.receive(rig.connected.session, native)
    assert receipt is await asyncio.wait_for(future, WAIT_S)
    assert receipt is not None
    row = next(e.record for e in rig.journal.replay() if e.record_hash == receipt.journal_hash)
    assert isinstance(row, AiCallRecordV4) is secret


@pytest.mark.parametrize("breaker", ["native_ok", "core_security_refusal"])
def test_native_ok_core_refusal_breaks_the_consecutive_cli_fault_streak(
    tmp_path: Path,
    owned_status_files: Path,
    breaker: str,
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            await probe_result(rig, 1, fault=True)
            await probe_result(rig, 2, fault=True)
            await probe_result(rig, 3, fault=False, secret=breaker == "core_security_refusal")
            await probe_result(rig, 4, fault=True)
            state = rig.runtime.book.state_record(
                rig.connected.session.provider_id, rig.connected.account
            )
            assert state is not None
            assert state.state is not ProviderBookState.ERROR
            assert state.until_utc_ns is None
            view = rig.runtime.budget.view(rig.connected.session.provider_id)
            assert view.hour == 5
            assert view.in_flight == 0

    asyncio.run(run())
