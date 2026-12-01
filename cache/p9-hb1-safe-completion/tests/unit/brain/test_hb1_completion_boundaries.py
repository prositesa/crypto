"""Closed Core refusals over real owned journal/receive; all canaries are public DATA."""

from __future__ import annotations

import asyncio
import hashlib
import json
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.unit.brain import pack_builders as packs
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_hb1_result_completion import CANARIES, physical_journal
from tests.unit.brain.test_original_timing_runtime import WAIT_S, ready
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing opt-in real-file custody setup.
from trader.agent.brain.canary_history import _project as canary_facts
from trader.agent.brain.health import BrainJournalHealth
from trader_domain.brain_outputs import Abstain
from trader_domain.brain_records import AiCallRecordV4, CanaryVerdict, read_entry
from trader_domain.brain_wire import BrainReason
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.brain.test_original_timing_runtime import Rig
    from trader.agent.brain.runtime import BrainJob, CallReceipt
    from trader_domain.brain_wire import BrainCallResult


def forecast_text(job: BrainJob, canary: str) -> str:
    assert job.pack is not None
    document = packs.forecast_answer(job.pack)
    forecasts = document["forecasts"]
    assert isinstance(forecasts, list)
    first = forecasts[0]
    assert isinstance(first, dict)
    first["rationale"] = canary
    return json.dumps(document)


async def complete(
    rig: Rig,
    job: BrainJob,
    text: str,
) -> tuple[BrainCallResult, CallReceipt, AiCallRecordV4]:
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
    entry = next(e for e in rig.journal.replay() if e.record_hash == receipt.journal_hash)
    assert isinstance(entry.record, AiCallRecordV4)
    assert read_entry(entry.line()) == entry
    assert entry.record.native_result_sha256 == canonical_sha256(native.model_dump(mode="python"))
    return native, receipt, entry.record


@pytest.mark.parametrize("canary", CANARIES)
def test_json_unicode_escapes_cannot_hide_model_text_from_the_same_guard(
    tmp_path: Path,
    owned_status_files: Path,
    canary: str,
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            _compiled, job = rig.compiled()
            escaped = "".join(f"\\u{ord(char):04x}" for char in canary)
            text = forecast_text(job, canary).replace(canary, escaped)
            assert escaped in text
            native, receipt, _record = await complete(rig, job, text)
            assert receipt.result == native
            assert isinstance(receipt.parsed, Abstain)
            assert receipt.parsed.reason is BrainReason.INVALID_OUTPUT
            physical = physical_journal(tmp_path / "journal")
            assert canary.encode("utf-8") not in physical
            assert escaped.encode("ascii") not in physical
            assert rig.runtime.budget.view(P).in_flight == 0

    asyncio.run(run())


def test_core_refusal_is_malformed_health_and_never_a_good_decision(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            health = BrainJournalHealth(
                rig.journal,
                rig.clock,
                evidence_max_age_ns=NS_PER_S,
                recover_hold_ns=0,
            )
            assert health.facts().ai_available is True
            _compiled, job = rig.compiled()
            await complete(rig, job, forecast_text(job, CANARIES[-2]))
            facts = health.facts()
            assert facts.ai_available is False
            assert facts.malformed_ai_response is True
            assert rig.runtime.budget.view(P).hour == 2

    asyncio.run(run())


def test_probe_security_refusal_is_durably_rejected_without_promoting_canary(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            job = rig.connected.probe(rig.clock, 1)
            text = json.dumps({"ok": True, "echo": CANARIES[0]})
            _native, receipt, record = await complete(rig, job, text)
            assert isinstance(receipt.parsed, Abstain)
            facts = canary_facts(rig.journal.replay())
            selected = [fact for fact in facts if fact.call.record_hash == receipt.journal_hash]
            assert len(selected) == 1
            assert (
                selected[0].entry.record.model_dump(mode="python")["verdict"]
                is CanaryVerdict.REJECTED
            )
            assert selected[0].dispatch.record_hash == record.dispatch_record_hash
            assert rig.runtime.forecast_routes() == ()
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.runtime.budget.view(P).in_flight == 0
            assert CANARIES[0].encode("ascii") not in physical_journal(tmp_path / "journal")

    asyncio.run(run())


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("v", True),
        ("v", "4"),
        ("v", 4.0),
        ("check", "PARSED"),
        ("security_code", "OK"),
        ("check_message", "untrusted text"),
        ("result", {}),
        ("core_received_utc_ns", 0),
    ],
)
def test_refusal_codec_keeps_closed_version_state_fields_and_receipt_binding(
    tmp_path: Path,
    owned_status_files: Path,
    field: str,
    value: object,
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            _compiled, job = rig.compiled()
            _native, _receipt, record = await complete(rig, job, forecast_text(job, CANARIES[-2]))
            fields = {**record.model_dump(mode="python"), field: value}
            with pytest.raises(ValidationError):
                AiCallRecordV4.model_validate(fields, strict=True)

    asyncio.run(run())
