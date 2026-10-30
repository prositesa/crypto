"""P5 lane RiskDelta: bounded native financial publication (P4 R8 rules).

Row 1 holds the complete genesis graph and every later row ONE canonical step, so a
decision's row bytes and its encode/decode/validation work do not grow with the history,
while a restart that replays every step restores exactly the same graph and answers.
LIVE facts here are the retained synthetic fixture facts of the hand-off rig only.
"""

import asyncio
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from tests.unit.execution.test_reservations_handoff import (
    HandoffRig,
    clock_config,
    handoff_rig,
)
from trader.risk import durable_repository, durable_state
from trader.risk.durable_state import (
    FinancialHead,
    body_digest,
    decode_state,
    encode_step,
    is_step_body,
)
from trader.risk.memory_store import EvaluationRequest, InvalidCommit, LifecycleApplied
from trader.risk.reservations import Revoke
from trader.store import core_database_settings
from trader.store.repos import risk_publication
from trader.store.repos.native import intent_copy
from trader.store.repos.risk_publication import PublicationRow, RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.clock import ManualClock
from trader_domain.risk_intent import RiskBook, TradeIntent, parse_intent_json
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import canonical_json, plain_object
from trader_domain.risk_reservations import empty_ledger

HISTORY = 6
# Decimal counters in a step (revisions, trigger references) may gain a digit; nothing else.
DIGIT_SLACK = 64


def _intent(current: HandoffRig, number: int) -> TradeIntent:
    document = plain_object(intent_copy(current.world.intents[0]))
    document["trigger_ref"] = f"bounded-history-{number}"
    return parse_intent_json(canonical_json(document))


def _rows(current: HandoffRig) -> list[tuple[int, str]]:
    owner = current.runtime.journal.owner
    return [
        (int(str(row[0])), str(row[1]))
        for row in owner.call(
            lambda writer: writer.query(
                "SELECT seq,snapshot_json FROM risk_publication ORDER BY seq"
            )
        )
    ]


def _release(current: HandoffRig, answer: GateAnswer) -> None:
    """Revoke an approval so the next intent is decided afresh (a retained tombstone)."""
    if answer.approval is None:
        return
    repository = current.durable.repository
    snapshot = repository.read(RiskBook.LIVE)
    assert snapshot is not None
    original = next(
        item.spec.original
        for item in snapshot.ledger.items
        if item.spec.original.reservation_id == answer.approval.reservation_id
    )
    result = repository.apply_lifecycle(
        RiskBook.LIVE,
        snapshot.stamp,
        Revoke(original.reservation_id, original.valid_until_utc_ns - 1),
    )
    assert isinstance(result, LifecycleApplied)


@contextmanager
def _counting(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[Counter[str], list[int]]]:
    counts: Counter[str] = Counter()
    hashed: list[int] = []

    def wrap(module: Any, name: str) -> None:
        original: Callable[..., Any] = getattr(module, name)

        def counted(*args: Any, **kwargs: Any) -> Any:
            counts[name] += 1
            return original(*args, **kwargs)

        monkeypatch.setattr(module, name, counted)

    for name in ("_checked_receipt", "_receipt_anchor", "_audit_record", "_encode"):
        wrap(durable_state, name)
    wrap(durable_state, "decode_state")
    wrap(risk_publication, "decode_state")
    wrap(durable_repository, "encode_root")
    native_digest = risk_publication._digest

    def digest(data: bytes) -> str:
        hashed.append(len(data))
        return native_digest(data)

    monkeypatch.setattr(risk_publication, "_digest", digest)
    yield counts, hashed


def test_decision_work_and_row_bytes_do_not_grow_with_the_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with handoff_rig(tmp_path) as current:
        profiles: list[tuple[bool, dict[str, int], int, int]] = []
        with _counting(monkeypatch) as (counts, hashed):
            for number in range(HISTORY):
                published = len(_rows(current))
                counts.clear()
                hashed.clear()
                answer = asyncio.run(current.engine.evaluate(_intent(current, number)))
                work = dict(counts)
                rows = _rows(current)[published:]
                assert len(rows) == 1  # one decision, one bounded row
                profiles.append((answer.approval is not None, work, sum(hashed), len(rows[0][1])))
                _release(current, answer)
        # Nothing on the decision path re-encodes, re-decodes or re-validates the whole graph.
        for _, work, _, _ in profiles:
            assert work.get("decode_state", 0) == 0
            assert work.get("_encode", 0) == 0
            assert work.get("encode_root", 0) == 0
            assert work["_checked_receipt"] == work["_receipt_anchor"] == 2  # owner + Store, once
        last_kind, last_work, last_hashed, last_size = profiles[-1]
        same = [row for row in profiles[1:] if row[0] is last_kind]
        assert len(same) >= 2
        first_kind, first_work, first_hashed, first_size = same[0]
        assert first_kind is last_kind
        assert last_work == first_work
        assert last_hashed <= first_hashed + DIGIT_SLACK
        assert last_size <= first_size + DIGIT_SLACK
        # The complete graph DID grow with every decision; only the stored step did not.
        stored = RiskPublicationRepository(current.runtime.journal.owner).load()
        assert stored is not None
        assert len(stored.snapshot) > (HISTORY - 1) * first_size
        rows = _rows(current)
        assert not is_step_body(rows[0][1].encode("ascii"))
        assert all(is_step_body(body.encode("ascii")) for _, body in rows[1:])


def test_restart_replays_every_step_into_the_same_graph_digest_and_answers(
    tmp_path: Path,
) -> None:
    with handoff_rig(tmp_path) as current:
        intents = [_intent(current, number) for number in range(3)]
        for intent in intents:
            _release(current, asyncio.run(current.engine.evaluate(intent)))
        repository = current.durable.repository
        data = repository.financial_snapshot()
        digest = repository.financial_digest()
        receipts = [repository.lookup(EvaluationRequest(intent)) for intent in intents]
        assert all(receipt is not None for receipt in receipts)
        stored = RiskPublicationRepository(current.runtime.journal.owner).load()
        assert stored is not None
        assert stored.snapshot == data
        assert stored.sha256 == digest
        current.runtime.close()
        later = ExecutionStoreRuntime(
            ManualClock(current.world.inputs.now_utc_ns), journal_timeout_ms=500
        )
        try:
            later.open_writer(
                core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
            )
            restored = DurableRiskPublication(
                later.journal.owner,
                states=(current.world.state,),
                ledgers=(empty_ledger(RiskBook.LIVE),),
                clock_config=clock_config(current.world),
            )
            assert restored.repository.financial_snapshot() == data
            assert restored.repository.financial_digest() == digest
            snapshot = restored.repository.read(RiskBook.LIVE)
            assert snapshot is not None
            assert snapshot.states == decode_state(data).books[0].states
            for intent, receipt in zip(intents, receipts, strict=True):
                assert restored.repository.lookup(EvaluationRequest(intent)) == receipt
            assert restored.is_durable() is True
        finally:
            later.close()


def test_complete_rows_written_before_bounded_steps_still_read_back(tmp_path: Path) -> None:
    """KR1-style legacy bytes: a complete-graph successor row restores exactly that graph."""
    with handoff_rig(tmp_path) as current:
        repository = current.durable.repository
        genesis = repository.financial_snapshot()
        head = FinancialHead(decode_state(genesis), body_digest(genesis))
        asyncio.run(current.engine.evaluate(current.world.intents[0]))
        complete = repository.financial_snapshot()
        state = decode_state(complete)
        row = PublicationRow(
            state.books[0].revision + 1,
            complete,
            body_digest(complete),
            head.digest,
            state.head,
            1,
            0,
        )
        restored = RiskPublicationRepository._advance(head, row)
        assert restored.snapshot() == complete
        assert restored.digest == row.sha256


def test_a_step_cannot_express_a_changed_history(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        repository = current.durable.repository
        before = repository._root
        digest = repository.financial_digest()
        asyncio.run(current.engine.evaluate(current.world.intents[0]))
        after = repository._root
        assert after.records[: len(before.records)] == before.records
        body = encode_step(before, after, digest)
        assert is_step_body(body)
        assert body_digest(body) == repository.financial_digest()
        changed = replace(after, records=(b"{}", *after.records[1:]))
        with pytest.raises(InvalidCommit, match="cannot express a changed history"):
            encode_step(before, changed, digest)
        with pytest.raises(InvalidCommit, match="parent digest required"):
            encode_step(before, after, "not-a-digest")
