"""Actual native synchronous commit replay custody; no ENTRY/default readiness grant."""

from __future__ import annotations

import asyncio
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import copy_context
from dataclasses import dataclass, field, replace
from threading import get_ident
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.test_snapshot_replay_scope import observe
from tests.unit.store.test_order_machine import native_machine_risk
from trader.risk import replay_scope as scope
from trader.risk.engine import _Unit
from trader.risk.memory_store import (
    Committed,
    EvaluationRequest,
    InvalidCommit,
    PreparedDecision,
    Stale,
)
from trader_domain.risk_replay import DecisionContextV2, DecisionContextV3
from trader_domain.risk_replay import _decode_replayed_context as full_decode

if TYPE_CHECKING:
    from collections.abc import Iterator
    from contextvars import Context
    from pathlib import Path
    from types import CodeType

    from tests.unit.execution.test_reservations_handoff import HandoffRig
    from tests.unit.risk.test_snapshot_replay_scope import Seen

    type Key = tuple[bytes, str, str, bytes]


def _prepared(current: HandoffRig) -> PreparedDecision:
    # Fixture setup (which probes with asyncio.run) has ALREADY completed synchronously.
    step = asyncio.run(current.engine._decide(current.world.intents[0]))
    assert isinstance(step, _Unit)
    assert step.answer.approval is not None
    return step.unit


def _physical(current: HandoffRig) -> tuple[bytes | None, str | None, bytes]:
    repository = current.durable.repository
    return (
        repository._store.load_snapshot(),
        repository._store.head(),
        repository.financial_snapshot(),
    )


@dataclass
class _Calls:
    requests: int = 0
    full_scoped: int = 0
    full_direct: int = 0
    depth: int = 0
    frames: list[scope._Frame] = field(default_factory=list)


@contextmanager
def _count_actual_decoders() -> Iterator[_Calls]:
    """Count ORIGINAL synchronous functions, never replace a validator or a native port."""
    calls = _Calls()
    owner_thread = get_ident()
    scoped_code, full_code = scope._decode_replayed_context.__code__, full_decode.__code__

    def started(code: CodeType, _offset: int) -> None:
        if get_ident() != owner_thread:
            return
        if code is scoped_code:
            frame = scope._CURRENT.get()
            if frame is None or not frame.active:
                return
            calls.depth += 1
            calls.requests += 1
            if not any(frame is prior for prior in calls.frames):
                calls.frames.append(frame)
        elif code is full_code:
            if calls.depth:
                calls.full_scoped += 1
            else:
                calls.full_direct += 1

    def returned(code: CodeType, _offset: int, _value: object) -> None:
        if code is scoped_code and get_ident() == owner_thread and calls.depth:
            calls.depth -= 1

    available = [i for i in range(6) if sys.monitoring.get_tool(i) is None]
    assert available
    tool = available[0]
    sys.monitoring.use_tool_id(tool, "native-commit-original-decode-count")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, returned)
        sys.monitoring.set_local_events(
            tool, scoped_code, sys.monitoring.events.PY_START | sys.monitoring.events.PY_RETURN
        )
        sys.monitoring.set_local_events(tool, full_code, sys.monitoring.events.PY_START)
        yield calls
    finally:
        sys.monitoring.set_local_events(tool, scoped_code, 0)
        sys.monitoring.set_local_events(tool, full_code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.free_tool_id(tool)


def _closed(frame: scope._Frame) -> None:
    assert not frame.active
    assert frame.entry is None


def _decode_key(key: Key) -> tuple[DecisionContextV2 | DecisionContextV3, object]:
    return scope._decode_replayed_context(
        key[0],
        expected_context_hash=key[1],
        expected_release_sha256=key[2],
        expected_record_bytes=key[3],
    )


def test_actual_native_commit_decodes_once_inside_its_own_frame_and_keeps_physical_cash(
    tmp_path: Path,
) -> None:
    with native_machine_risk(
        tmp_path, requested_leverage=1, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as current:
        repository = current.durable.repository
        before = _physical(current)
        assert scope._CURRENT.get() is None
        intent = current.world.intents[0]
        with _count_actual_decoders() as calls:
            answer = asyncio.run(current.engine.evaluate(intent))
        assert answer.approval is not None
        receipt = repository.lookup(EvaluationRequest(intent))
        assert receipt is not None
        assert receipt.answer == answer
        assert receipt.cash is not None
        assert receipt.cash.requirement.native_amount > 0
        assert calls.requests > 1
        assert calls.full_scoped == 1
        assert calls.full_direct == 2  # Both independent reservation Stage B checks remain.
        assert calls.depth == 0
        assert len(calls.frames) == 1
        assert not calls.frames[0].active
        assert calls.frames[0].entry is None
        assert scope._CURRENT.get() is None
        after = _physical(current)
        assert after != before
        assert after[0] == after[2]
        assert after[1] == repository.financial_digest()
        binding = receipt.context
        assert binding is not None
        key = (
            binding.context_bytes,
            binding.context_hash,
            binding.release_sha256,
            receipt.records[-1].to_json().encode("ascii"),
        )
        with _count_actual_decoders() as outside:
            _decode_key(key)
            _decode_key(key)
        assert outside.requests == outside.full_scoped == 0
        assert outside.full_direct == 2
        assert not outside.frames
        assert _physical(current) == after


def test_actual_native_commit_does_not_borrow_an_outer_snapshot_frame(tmp_path: Path) -> None:
    with native_machine_risk(
        tmp_path, requested_leverage=1, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as current:
        unit = _prepared(current)
        binding = unit.context
        assert binding is not None
        key = (
            binding.context_bytes,
            binding.context_hash,
            binding.release_sha256,
            unit.records[-1].to_json().encode("ascii"),
        )
        with scope._snapshot_replay_scope():
            _decode_key(key)
            outer = scope._CURRENT.get()
            assert outer is not None
            assert outer.entry is not None
            with _count_actual_decoders() as calls:
                result = current.durable.repository.commit(unit)
            assert isinstance(result, Committed)
            assert calls.full_scoped == 1
            assert len(calls.frames) == 1
            assert calls.frames[0] is not outer
            assert calls.frames[0].entry is None
            assert not calls.frames[0].active
            assert scope._CURRENT.get() is outer
            assert outer.active
            assert outer.entry is not None
        assert scope._CURRENT.get() is None
        _closed(outer)
        physical = _physical(current)
        assert physical[0] == physical[2]
        assert physical[1] == current.durable.repository.financial_digest()


@dataclass
class _Borrow:
    code: CodeType
    owner_thread: int
    seen: Seen
    changed: bool = False
    contexts: list[Context] = field(default_factory=list)
    keys: list[Key] = field(default_factory=list)
    frames: list[scope._Frame] = field(default_factory=list)

    def returned(self, code: CodeType, _offset: int, value: object) -> None:
        if code is not self.code or get_ident() != self.owner_thread or self.changed:
            return
        frame = scope._CURRENT.get()
        if frame is None or frame.entry is None:
            return
        self.changed = True
        assert type(value) is tuple
        assert len(value) == 2
        context = value[0]
        assert isinstance(context, DecisionContextV2 | DecisionContextV3)
        pristine = frame.entry[1][0]
        assert context is not pristine
        assert context.payload.decision.inputs is not pristine.payload.decision.inputs
        inputs = context.payload.decision.inputs
        old = inputs.now_utc_ns
        try:
            object.__setattr__(inputs, "now_utc_ns", old + 1)
            assert pristine.payload.decision.inputs.now_utc_ns == old
        finally:
            object.__setattr__(inputs, "now_utc_ns", old)
        key = frame.entry[0]
        copied = copy_context()
        before_foreign = self.seen.calls
        assert before_foreign == 1
        copied.run(_decode_key, key)
        assert self.seen.calls == before_foreign + 1
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(copied.run, _decode_key, key).result(
                timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000
            )
        assert self.seen.calls == before_foreign + 2
        self.contexts.append(copied)
        self.keys.append(key)
        self.frames.append(frame)


@contextmanager
def _borrowed_returns(seen: Seen) -> Iterator[_Borrow]:
    borrowed = _Borrow(scope._decode_replayed_context.__code__, get_ident(), seen)
    available = [i for i in range(6) if sys.monitoring.get_tool(i) is None]
    assert available
    tool = available[0]
    sys.monitoring.use_tool_id(tool, "native-commit-detached-return-control")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, borrowed.returned)
        sys.monitoring.set_local_events(tool, borrowed.code, sys.monitoring.events.PY_RETURN)
        yield borrowed
    finally:
        sys.monitoring.set_local_events(tool, borrowed.code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.free_tool_id(tool)


def test_actual_native_commit_detaches_returns_and_rejects_foreign_context_and_thread_reuse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with native_machine_risk(
        tmp_path, requested_leverage=1, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as current:
        unit = _prepared(current)
        seen = observe(monkeypatch)  # Existing observer calls the ORIGINAL decoder.
        with _borrowed_returns(seen) as borrowed:
            result = current.durable.repository.commit(unit)
        assert isinstance(result, Committed)
        assert borrowed.changed
        assert len(borrowed.frames) == len(borrowed.contexts) == len(borrowed.keys) == 1
        assert seen.calls >= 3  # Separate real Writer validation is deliberately not borrowed.
        assert not borrowed.frames[0].active
        assert borrowed.frames[0].entry is None
        assert scope._CURRENT.get() is None
        after_commit = seen.calls
        borrowed.contexts[0].run(_decode_key, borrowed.keys[0])
        assert seen.calls == after_commit + 1  # A retired Context cannot reuse its former frame.
        physical = _physical(current)
        assert physical[0] == physical[2]
        assert physical[1] == current.durable.repository.financial_digest()


def _different_digest(value: str) -> str:
    return ("0" if value[0] != "0" else "1") + value[1:]


@pytest.mark.parametrize(
    ("damage", "expected"),
    [
        ("context-bytes", "invalid full context association or local binding"),
        ("context-hash", "invalid full context association or local binding"),
        ("source-release", "invalid full context association or local binding"),
        ("record-anchor", "context association names another final record"),
        ("ledger-declaration", "proposed ledger differs from the exact reserve-only transition"),
    ],
)
def test_actual_native_commit_still_refuses_changed_context_source_and_declarations(
    tmp_path: Path, damage: str, expected: str
) -> None:
    with native_machine_risk(
        tmp_path, requested_leverage=1, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as current:
        unit = _prepared(current)
        binding = unit.context
        assert binding is not None
        if damage == "context-bytes":
            bad = replace(
                unit, context=replace(binding, context_bytes=binding.context_bytes + b" ")
            )
        elif damage == "context-hash":
            bad = replace(
                unit, context=replace(binding, context_hash=_different_digest(binding.context_hash))
            )
        elif damage == "source-release":
            bad = replace(
                unit,
                context=replace(binding, release_sha256=_different_digest(binding.release_sha256)),
            )
        elif damage == "record-anchor":
            bad = replace(
                unit, context=replace(binding, record_hash=_different_digest(binding.record_hash))
            )
        else:
            bad = replace(
                unit,
                proposed_ledger=replace(
                    unit.proposed_ledger, revision=unit.proposed_ledger.revision + 1
                ),
            )
        before = _physical(current)
        with pytest.raises(InvalidCommit, match=f"^{expected}$"):
            current.durable.repository.commit(bad)
        assert scope._CURRENT.get() is None
        assert _physical(current) == before
        result = current.durable.repository.commit(unit)
        assert isinstance(result, Committed)
        assert not result.duplicate
        physical = _physical(current)
        assert physical[0] == physical[2]
        assert physical[1] == current.durable.repository.financial_digest()


def test_actual_native_commit_still_checks_current_root_and_clears_an_empty_frame(
    tmp_path: Path,
) -> None:
    with native_machine_risk(
        tmp_path, requested_leverage=1, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as current:
        unit = _prepared(current)
        bad = replace(unit, expected=replace(unit.expected, revision=unit.expected.revision + 1))
        before = _physical(current)
        result = current.durable.repository.commit(bad)
        assert isinstance(result, Stale)
        assert scope._CURRENT.get() is None
        assert _physical(current) == before
        accepted = current.durable.repository.commit(unit)
        assert isinstance(accepted, Committed)
        physical = _physical(current)
        assert physical[0] == physical[2]
        assert physical[1] == current.durable.repository.financial_digest()


if TYPE_CHECKING:
    from trader.risk.durable_state import FinancialHead, FinancialStep
    from trader.store.connection import WriterConnection


@dataclass
class _WriterReplayCalls:
    caller: _Calls = field(default_factory=_Calls)
    writer: _Calls = field(default_factory=_Calls)
    returned_without_frame: list[bool] = field(default_factory=list)
    foreign_thread: bool = False


@contextmanager
def _count_writer_prepare_decoders(writer_thread: int) -> Iterator[_WriterReplayCalls]:  # noqa: C901, PLR0915 -- One bounded original-Code observer retires all thread and tool state together.
    """Observe only original functions on the actual caller and original Writer threads."""
    from trader.risk.durable_state import FinancialHead  # noqa: PLC0415

    seen = _WriterReplayCalls()
    caller_thread = get_ident()
    assert writer_thread != caller_thread
    scoped_code, full_code = scope._decode_replayed_context.__code__, full_decode.__code__
    prepare_code = FinancialHead.prepare.__code__

    def current() -> _Calls | None:
        if get_ident() == caller_thread:
            return seen.caller
        if get_ident() == writer_thread:
            return seen.writer
        seen.foreign_thread = True
        return None

    def started(code: CodeType, _offset: int) -> None:
        calls = current()
        if calls is None:
            return
        if code is scoped_code:
            calls.depth += 1
            calls.requests += 1
            frame = scope._CURRENT.get()
            if frame is not None:
                assert frame.thread == get_ident()
                assert frame.active
                if not any(frame is prior for prior in calls.frames):
                    calls.frames.append(frame)
        elif code is full_code:
            if calls.depth:
                calls.full_scoped += 1
            else:
                calls.full_direct += 1

    def finished(code: CodeType) -> None:
        calls = current()
        if calls is not None and code is scoped_code:
            assert calls.depth > 0
            calls.depth -= 1
        if code is prepare_code and get_ident() == writer_thread:
            seen.returned_without_frame.append(scope._CURRENT.get() is None)

    def returned(code: CodeType, _offset: int, _value: object) -> None:
        finished(code)

    def unwound(code: CodeType, _offset: int, _error: BaseException) -> None:
        if code is not scoped_code and code is not full_code and code is not prepare_code:
            return
        finished(code)

    available = [i for i in range(6) if sys.monitoring.get_tool(i) is None]
    assert available
    tool = available[0]
    sys.monitoring.use_tool_id(tool, "original-writer-synchronous-replay-control")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, returned)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_UNWIND, unwound)
        sys.monitoring.set_events(tool, sys.monitoring.events.PY_UNWIND)
        for code in (scoped_code, full_code, prepare_code):
            events = sys.monitoring.events.PY_RETURN
            if code is not prepare_code:
                events |= sys.monitoring.events.PY_START
            sys.monitoring.set_local_events(tool, code, events)
        yield seen
    finally:
        sys.monitoring.set_events(tool, 0)
        for code in (scoped_code, full_code, prepare_code):
            sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_UNWIND, None)
        sys.monitoring.free_tool_id(tool)


def _actual_writer_thread(current: HandoffRig) -> int:
    owner = current.runtime.core_writer

    def identity(writer: WriterConnection) -> int:
        assert writer is owner._writer
        assert scope._CURRENT.get() is None
        return get_ident()

    return owner.call(identity, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def _stored_original_parent_step(current: HandoffRig) -> tuple[FinancialHead, FinancialStep]:
    """Original verified physical history supplies validation DATA, never a publication grant."""
    from trader.risk.durable_state import decode_step  # noqa: PLC0415
    from trader.store.repos.risk_publication import RiskPublicationRepository  # noqa: PLC0415

    source = current.durable.repository._store._source
    assert type(source) is RiskPublicationRepository
    owner = current.runtime.core_writer
    assert source.owner is owner

    def original(writer: WriterConnection) -> tuple[FinancialHead, FinancialStep]:
        assert writer is owner._writer
        with writer.transaction():
            verified = source._verified(writer)
            assert verified is not None
            rows = writer.query(
                "SELECT seq,snapshot_json,snapshot_sha256,previous_snapshot_sha256,"
                "risk_head,audit_seq,ts_utc_ns FROM risk_publication ORDER BY seq"
            )
            assert len(rows) >= 2
            parent: FinancialHead | None = None
            previous: str | None = None
            for index, values in enumerate(rows[:-1], start=1):
                row = source._row(values, index, previous)
                parent = source._advance(parent, row)
                previous = row.sha256
            assert parent is not None
            last = source._row(rows[-1], len(rows), previous)
            assert last.sha256 == verified.row.sha256
            assert parent.digest == last.previous_sha256
            step = decode_step(last.body)
            assert step.parent == parent.digest
            return parent, step

    return owner.call(original, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def _physical_writer_rows(current: HandoffRig) -> tuple[object, ...]:
    owner = current.runtime.core_writer

    def rows(writer: WriterConnection) -> tuple[object, ...]:
        assert writer is owner._writer
        return (
            tuple(writer.query("SELECT * FROM risk_publication ORDER BY seq")),
            tuple(writer.query("SELECT * FROM audit_log ORDER BY seq")),
            tuple(writer.query("SELECT * FROM event_outbox ORDER BY seq")),
            tuple(writer.query("SELECT total_changes()")),
        )

    return owner.call(rows, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_actual_writer_prepare_decodes_once_and_keeps_both_independent_caller_checks(
    tmp_path: Path,
) -> None:
    with native_machine_risk(
        tmp_path, requested_leverage=1, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as current:
        writer_thread = _actual_writer_thread(current)
        before = _physical(current)
        with _count_writer_prepare_decoders(writer_thread) as calls:
            answer = asyncio.run(current.engine.evaluate(current.world.intents[0]))
        assert answer.approval is not None
        assert not calls.foreign_thread
        assert calls.caller.full_scoped == 1
        assert calls.caller.full_direct == 2
        assert calls.caller.requests > 1
        assert calls.writer.requests == 3
        assert calls.writer.full_scoped == 1
        assert calls.writer.full_direct == 0
        assert calls.caller.depth == calls.writer.depth == 0
        assert len(calls.caller.frames) == len(calls.writer.frames) == 1
        assert calls.caller.frames[0] is not calls.writer.frames[0]
        for frame in (*calls.caller.frames, *calls.writer.frames):
            _closed(frame)
        assert calls.returned_without_frame == [True]
        assert scope._CURRENT.get() is None
        assert _actual_writer_thread(current) == writer_thread
        receipt = current.durable.repository.lookup(EvaluationRequest(current.world.intents[0]))
        assert receipt is not None
        assert receipt.answer == answer
        assert receipt.cash is not None
        assert receipt.cash.requirement.native_amount > 0
        assert current.durable.repository.is_durable()
        after = _physical(current)
        assert after != before
        assert after[0] == after[2]
        assert after[1] == current.durable.repository.financial_digest()


def test_actual_writer_second_prepare_uses_a_new_frame_and_changes_no_physical_rows(
    tmp_path: Path,
) -> None:
    with native_machine_risk(
        tmp_path, requested_leverage=1, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as current:
        answer = asyncio.run(current.engine.evaluate(current.world.intents[0]))
        assert answer.approval is not None
        parent, step = _stored_original_parent_step(current)
        before, rows = _physical(current), _physical_writer_rows(current)
        owner = current.runtime.core_writer
        writer_thread = _actual_writer_thread(current)

        def prepare(writer: WriterConnection) -> object:
            assert writer is owner._writer
            assert scope._CURRENT.get() is None
            prepared = parent.prepare(step)
            assert scope._CURRENT.get() is None
            return prepared

        with _count_writer_prepare_decoders(writer_thread) as calls:
            first = owner.call(prepare, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
            second = owner.call(prepare, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert first == second
        assert first is not second
        assert not calls.foreign_thread
        assert calls.writer.requests == 6
        assert calls.writer.full_scoped == 2
        assert calls.writer.full_direct == 0
        assert calls.writer.depth == 0
        assert len(calls.writer.frames) == 2
        assert calls.writer.frames[0] is not calls.writer.frames[1]
        for frame in calls.writer.frames:
            _closed(frame)
        assert calls.returned_without_frame == [True, True]
        assert calls.caller.requests == calls.caller.full_scoped == calls.caller.full_direct == 0
        assert _physical(current) == before
        assert _physical_writer_rows(current) == rows


@pytest.mark.parametrize(
    ("damage", "expected"),
    [
        ("parent", "financial step parent is not this head"),
        ("audit-head", "financial step audit head changed"),
    ],
)
def test_actual_writer_prepare_original_refusals_clear_the_frame_without_effects(
    tmp_path: Path, damage: str, expected: str
) -> None:
    with native_machine_risk(
        tmp_path, requested_leverage=1, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as current:
        answer = asyncio.run(current.engine.evaluate(current.world.intents[0]))
        assert answer.approval is not None
        parent, step = _stored_original_parent_step(current)
        bad = (
            replace(step, parent=_different_digest(step.parent))
            if damage == "parent"
            else replace(step, head=_different_digest(step.head))
        )
        before, rows = _physical(current), _physical_writer_rows(current)
        owner = current.runtime.core_writer
        writer_thread = _actual_writer_thread(current)

        def refuse(writer: WriterConnection) -> None:
            assert writer is owner._writer
            assert scope._CURRENT.get() is None
            with pytest.raises(InvalidCommit, match=f"^{expected}$"):
                parent.prepare(bad)
            assert scope._CURRENT.get() is None

        with _count_writer_prepare_decoders(writer_thread) as calls:
            owner.call(refuse, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert calls.returned_without_frame == [True]
        assert not calls.foreign_thread
        assert calls.writer.requests == calls.writer.full_scoped == calls.writer.full_direct == 0
        assert calls.writer.depth == 0
        assert _physical(current) == before
        assert _physical_writer_rows(current) == rows
        # A later independent valid prepare still performs its original full validation.
        with _count_writer_prepare_decoders(writer_thread) as retry:
            owner.call(
                lambda _writer: parent.prepare(step), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            )
        assert retry.writer.requests == 3
        assert retry.writer.full_scoped == 1
        assert len(retry.writer.frames) == 1
        _closed(retry.writer.frames[0])
        assert retry.returned_without_frame == [True]
        assert _physical(current) == before
        assert _physical_writer_rows(current) == rows
