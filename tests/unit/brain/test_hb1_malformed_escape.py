"""Public synthetic escaped output through actual Runtime/native/hash/fsync paths.

The unchanged owned STATUS/account fixture earns its canary and creates the
ordinary forecast debit and invocation. Only the original START/pack are declared
unit DATA. These replies prove neither native custody nor trading authority;
no protected file, credential or live provider is read.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_management_runtime import (
    CALL_WINDOW_NS,
    WAIT_S,
    ManagementRig,
    management_runtime,
)
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing opt-in actual file-custody fixture.
from trader.agent.brain.runtime import BrainJob, CallReceipt
from trader_domain.brain_invocation import InvocationIntent, InvocationKind
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_records import (
    AiCallRecord,
    AiCallRecordV4,
    AiDispatchRecord,
    AiInvocationRecordV3,
    CheckStatus,
    JournalEntry,
    RecordKind,
)
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainInvocationV2,
    BrainReason,
    request_sha256,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256

if TYPE_CHECKING:
    from pathlib import Path

# The seven existing HB1 public test families, plus the P6-reported minimum
# sk-prefix boundary. These are literals/generated test DATA, never real keys.
PUBLIC_CANARIES = (
    "tvk1:not-a-key",
    "Ab9Z" * 16,
    "-----BEGIN PRIVATE KEY-----",
    "A+/=" * 16,
    hashlib.sha256(b"public synthetic HB1 hex canary").hexdigest(),
    "brain-canary@example.invalid",
    "oauth_code=synthetic-public-code",
    "sk-" + "a" * 20,
)
MALFORMED_SHAPES = ("unterminated_string", "missing_closing_object")


def escaped_document(value: str, shape: str) -> str:
    """Escape every ASCII character without changing the external answer bytes."""
    escaped = "".join(f"\\u{ord(char):04x}" for char in value)
    prefix = '{"provider_note":"' + escaped
    if shape == "unterminated_string":
        return prefix
    if shape == "missing_closing_object":
        return prefix + '"'
    assert shape == "complete"
    return prefix + '"}'


@dataclass(frozen=True)
class Received:
    completed: JournalEntry
    debit: JournalEntry
    native: BrainCallResult
    receipt: CallReceipt


async def receive_forecast(rig: ManagementRig, text: str) -> Received:
    """Create the actual ordinary call, never a supplied debit/completion row."""
    pack = packs.evidence_pack()
    request = BrainCallRequest.model_validate(
        {
            **packs.call_request(pack).model_dump(mode="python"),
            "account_id": rig.connected.account,
            "deadline_utc_ns": rig.clock.now_utc_ns() + CALL_WINDOW_NS,
        },
        strict=True,
    )
    started = rig.journal.append(old.sample_records()[RecordKind.CYCLE_STARTED])
    job = BrainJob(
        P,
        request,
        None,
        None,
        0,
        0,
        pack,
        None,
        InvocationIntent(InvocationKind.FORECASTER, probe_only=False),
    )
    future = rig.runtime.submit(job)
    frame = await rig.frame()
    assert isinstance(frame, BrainInvocationV2)
    assert frame.request == request
    debits = [
        entry
        for entry in rig.journal.replay()
        if isinstance(entry.record, AiDispatchRecord)
        and entry.record.request_id == request.request_id
    ]
    assert len(debits) == 1
    debit = debits[0]
    assert isinstance(debit.record, AiDispatchRecord)
    invocation = next(
        entry
        for entry in rig.journal.replay()
        if isinstance(entry.record, AiInvocationRecordV3)
        and entry.record.request_id == request.request_id
    )
    assert isinstance(invocation.record, AiInvocationRecordV3)
    assert frame.context == invocation.record.context
    assert frame.context.scope_record_hash == started.record_hash
    assert frame.context.dispatch_record_hash == debit.record_hash
    assert frame.context.request_sha256 == request_sha256(request)
    assert frame.context.expected_charter_sha256 == debit.record.charter_sha256
    assert frame.context.start_nonce == rig.connected.session.hello.start_nonce
    native = rig.answer(job, text)
    assert native.output_sha256 == hashlib.sha256(text.encode("utf-8")).hexdigest()
    receipt = rig.runtime.receive(rig.connected.session, native)
    assert receipt is await asyncio.wait_for(future, WAIT_S)
    assert receipt is not None
    assert receipt.result == native
    completions = [
        entry
        for entry in rig.journal.replay()
        if entry.record.kind is RecordKind.AI_CALL
        and getattr(entry.record, "request_id", None) == request.request_id
    ]
    assert len(completions) == 1
    assert completions[0].record_hash == receipt.journal_hash
    assert rig.runtime.budget.view(P).hour == 2
    assert rig.runtime.budget.view(P).in_flight == 0
    assert rig.channel.sent.empty()
    return Received(completions[0], debit, native, receipt)


def assert_safe_completion(given: Received, directory: Path, text: str) -> None:
    row = given.completed.record
    assert isinstance(row, AiCallRecordV4), (
        "escaped secret reached the ordinary durable AI_CALL answer/diagnostic path"
    )
    assert row.dispatch == given.debit.record
    assert row.dispatch_record_hash == given.debit.record_hash
    assert row.output_sha256 == given.native.output_sha256
    assert row.native_result_sha256 == canonical_sha256(given.native.model_dump(mode="python"))
    assert row.check is CheckStatus.ABSTAIN
    assert row.check_reason is BrainReason.INVALID_OUTPUT
    assert isinstance(given.receipt.parsed, Abstain)
    assert given.receipt.parsed.message == "SECRET_IN_OUTPUT"
    assert "result" not in row.body()
    assert "check_message" not in row.body()
    paths = tuple(sorted(directory.glob("brain-*.jsonl")))
    assert paths
    physical = b"".join(path.read_bytes() for path in paths)
    assert canonical_bytes(text) not in physical


@pytest.mark.parametrize("canary", PUBLIC_CANARIES)
@pytest.mark.parametrize("shape", MALFORMED_SHAPES)
def test_malformed_escaped_secret_has_only_a_safe_original_completion(
    tmp_path: Path, owned_status_files: Path, canary: str, shape: str
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            text = escaped_document(canary, shape)
            received = await receive_forecast(rig, text)
            assert_safe_completion(received, tmp_path / "journal", text)

    asyncio.run(run())


@pytest.mark.parametrize("canary", PUBLIC_CANARIES)
def test_complete_escaped_secret_keeps_the_existing_strict_decode_refusal(
    tmp_path: Path, owned_status_files: Path, canary: str
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            text = escaped_document(canary, "complete")
            received = await receive_forecast(rig, text)
            assert_safe_completion(received, tmp_path / "journal", text)

    asyncio.run(run())


@pytest.mark.parametrize("shape", MALFORMED_SHAPES)
def test_benign_malformed_output_retains_its_actual_semantic_diagnostic(
    tmp_path: Path, owned_status_files: Path, shape: str
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            text = escaped_document("ordinary short field", shape)
            received = await receive_forecast(rig, text)
            assert isinstance(received.completed.record, AiCallRecord)
            assert received.completed.record.result.output_json == text
            assert received.completed.record.check is CheckStatus.ABSTAIN
            assert isinstance(received.receipt.parsed, Abstain)
            assert received.receipt.parsed.reason is BrainReason.INVALID_OUTPUT
            assert received.receipt.parsed.message != "SECRET_IN_OUTPUT"

    asyncio.run(run())


def test_clean_forecast_keeps_actual_native_hash_provenance_and_parsed_result(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            text = json.dumps(packs.forecast_answer(packs.evidence_pack()))
            received = await receive_forecast(rig, text)
            assert isinstance(received.completed.record, AiCallRecord)
            assert isinstance(received.receipt.parsed, Parsed)
            assert received.completed.record.result == received.native
            assert received.completed.record.check is CheckStatus.PARSED

    asyncio.run(run())


@pytest.mark.parametrize("shape", MALFORMED_SHAPES)
def test_malformed_double_escaped_literal_is_not_decoded_again(
    tmp_path: Path, owned_status_files: Path, shape: str
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            text = escaped_document(PUBLIC_CANARIES[-1], shape).replace("\\", "\\\\")
            received = await receive_forecast(rig, text)
            assert isinstance(received.completed.record, AiCallRecord)
            assert received.completed.record.result.output_json == text
            assert isinstance(received.receipt.parsed, Abstain)
            assert received.receipt.parsed.reason is BrainReason.INVALID_OUTPUT
            assert received.receipt.parsed.message != "SECRET_IN_OUTPUT"

    asyncio.run(run())


@pytest.mark.parametrize("sibling", [r"\uZZZZ", r"\u12", r"\q", r"\uD800"])
def test_bad_escape_sibling_does_not_hide_valid_escaped_secret_data(
    tmp_path: Path, owned_status_files: Path, sibling: str
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            text = escaped_document(PUBLIC_CANARIES[-1], "unterminated_string") + sibling
            received = await receive_forecast(rig, text)
            assert_safe_completion(received, tmp_path / "journal", text)

    asyncio.run(run())


@pytest.mark.parametrize(
    "escaped",
    [
        r"\u0074vk1\u003anot-a-key",
        "Bearer" + r"\t" + "abcdefgh12345678",
        ("A+" + r"\/" + "=") * 16,
        "Bearer" + r"\r\n" + "abcdefgh12345678",
    ],
)
def test_adjacent_unicode_and_simple_escape_units_expose_the_same_marker(
    tmp_path: Path, owned_status_files: Path, escaped: str
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            text = '{"provider_note":"' + escaped
            received = await receive_forecast(rig, text)
            assert_safe_completion(received, tmp_path / "journal", text)

    asyncio.run(run())
