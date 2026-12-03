"""Public synthetic HB1 DATA through real receive/fsync; no native authority or real keys."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain.test_budget import P, policy
from tests.unit.brain.test_original_timing_runtime import WAIT_S, ready
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing opt-in real-file custody setup.
from trader.agent.brain.budget import CallBudget
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_records import CheckStatus, RecordKind
from trader_domain.brain_wire import BrainReason

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.runtime import CallReceipt
    from trader_domain.clock import ManualClock

# These are public test strings, never values loaded from a provider or vault.
CANARIES = (
    "tvk1:not-a-key",
    "Ab9Z" * 16,
    "-----BEGIN PRIVATE KEY-----",
    "A+/=" * 16,
    hashlib.sha256(b"public synthetic HB1 hex canary").hexdigest(),
    "brain-canary@example.invalid",
    "oauth_code=synthetic-public-code",
)


def physical_journal(directory: Path) -> bytes:
    """Read only files created in this test's own new journal directory."""
    paths = tuple(sorted(directory.glob("brain-*.jsonl")))
    assert paths
    return b"".join(path.read_bytes() for path in paths)


def safe_completion(journal: BrainJournal, receipt: CallReceipt, output_sha256: str | None) -> str:
    """Check the native closed record and its authenticated output-digest provenance."""
    entry = next(entry for entry in journal.replay() if entry.record_hash == receipt.journal_hash)
    fields = entry.record.model_dump(mode="python")
    assert entry.record.kind is RecordKind.AI_CALL
    assert fields["v"] == 4
    assert fields["check"] is CheckStatus.ABSTAIN
    assert fields["check_reason"] is BrainReason.INVALID_OUTPUT
    assert "result" not in fields
    assert fields["output_sha256"] == output_sha256
    return entry.record_hash


@pytest.mark.parametrize("canary", CANARIES)
@pytest.mark.parametrize("placement", ["valid_rationale", "invalid_enum"])
def test_secret_bearing_authenticated_output_has_one_safe_durable_core_completion(
    tmp_path: Path,
    owned_status_files: Path,
    caplog: pytest.LogCaptureFixture,
    canary: str,
    placement: str,
) -> None:
    caplog.set_level(logging.DEBUG)
    clock: ManualClock | None = None

    async def run() -> None:
        nonlocal clock
        async with ready(tmp_path, owned_status_files) as rig:
            clock = rig.clock
            _compiled, job = rig.compiled()
            assert job.pack is not None
            document = packs.forecast_answer(job.pack)
            forecasts = document["forecasts"]
            assert isinstance(forecasts, list)
            first = forecasts[0]
            assert isinstance(first, dict)
            first["rationale" if placement == "valid_rationale" else "regime_view"] = canary
            text = json.dumps(document)
            native = rig.connected.answer(
                rig.clock,
                job,
                output_json=text,
                output_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            )
            original_native_bytes = native.model_dump_json().encode("utf-8")
            future = rig.runtime.submit(job)
            await asyncio.wait_for(rig.channel.sent.get(), WAIT_S)
            receipt = rig.runtime.receive(rig.connected.session, native)
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None

            # Check the actual fsynced sink before examining semantic disposition.
            assert canary.encode("utf-8") not in physical_journal(tmp_path / "journal")
            assert canary not in caplog.text
            assert native.model_dump_json().encode("utf-8") == original_native_bytes
            assert receipt.result == native  # The authenticated input was never rewritten.
            assert isinstance(receipt.parsed, Abstain)
            assert receipt.parsed.reason is BrainReason.INVALID_OUTPUT
            assert canary not in receipt.parsed.message
            completion_hash = safe_completion(rig.journal, receipt, native.output_sha256)
            assert rig.runtime.budget.view(P).hour == 2  # Canary plus this one original debit.
            assert rig.runtime.budget.view(P).in_flight == 0
            assert rig.runtime.receive(rig.connected.session, native) is None
            calls = [
                entry
                for entry in rig.journal.replay()
                if entry.record.kind is RecordKind.AI_CALL
                and entry.record.model_dump(mode="python").get("request_id")
                == job.request.request_id
            ]
            assert len(calls) == 1
            assert calls[0].record_hash == completion_hash
            assert rig.runtime.budget.view(P).hour == 2
            assert canary.encode("utf-8") not in physical_journal(tmp_path / "journal")

    asyncio.run(run())
    assert clock is not None
    with BrainJournal.open(
        tmp_path / "journal", clock, state_digest=provider_state_digest
    ) as reopened:
        view = CallBudget(reopened, clock, policy()).view(P)
        assert view.hour == 2
        assert view.in_flight == 0
        assert canary.encode("utf-8") not in physical_journal(tmp_path / "journal")


def test_benign_authenticated_output_keeps_original_bytes_and_provenance(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            _compiled, job = rig.compiled()
            assert job.pack is not None
            text = json.dumps(packs.forecast_answer(job.pack))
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
            assert isinstance(receipt.parsed, Parsed)
            entry = next(e for e in rig.journal.replay() if e.record_hash == receipt.journal_hash)
            fields = entry.record.model_dump(mode="python")
            assert fields["v"] == 3
            assert fields["result"] == native.model_dump(mode="python")
            assert job.pack.content_sha256().encode("ascii") in physical_journal(
                tmp_path / "journal"
            )
            assert rig.runtime.budget.view(P).in_flight == 0

    asyncio.run(run())
