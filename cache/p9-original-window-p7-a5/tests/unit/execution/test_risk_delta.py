"""P5 lane RiskDelta: bounded native financial publication (P4 R8 rules).

Row 1 holds the complete genesis graph and every later row ONE canonical step, so a
decision's row bytes and this codec's encode/decode/step-validation work do not grow with
the history, while a restart that replays every step restores exactly the same graph and
answers. Verification debt outside this lane (the P4 domain's whole-book H1 transitions and
``keep_pending``'s whole-ledger RESERVATION_LEDGER payload) is measured, never claimed bounded.
LIVE facts here are the retained synthetic fixture facts of the hand-off rig only.
"""

import asyncio
import functools
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_native_oms_outcome import (
    classified_evidence,
    native_fill_rig,
    native_sent_rig,
    partial,
)
from tests.unit.execution.test_native_tx1 import dispatch_data, publication
from tests.unit.execution.test_reservations_handoff import (
    HandoffRig,
    clock_config,
    handoff_rig,
)
from trader.risk import durable_repository, durable_state
from trader.risk.durable_state import (
    FinancialHead,
    FinancialStep,
    body_digest,
    decode_state,
    decode_step,
    encode_root,
    encode_step,
    is_step_body,
)
from trader.risk.memory_store import EvaluationRequest, InvalidCommit, LifecycleApplied, _Root
from trader.risk.prepared import EntryCommitted
from trader.risk.reservations import Revoke
from trader.store import core_database_settings
from trader.store.repos import risk_publication
from trader.store.repos.native import intent_copy
from trader.store.repos.risk_publication import PublicationRow, RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain import risk_reservations
from trader_domain.clock import ManualClock
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_intent import RiskBook, TradeIntent, parse_intent_json
from trader_domain.risk_ports import AuditWriteError, GateAnswer
from trader_domain.risk_records import canonical_json, plain_object
from trader_domain.risk_reservations import ReservationItem, empty_ledger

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


def _ledger_payloads(current: HandoffRig) -> list[int]:
    """The byte size of every RESERVATION_LEDGER audit payload ``keep_pending`` wrote."""
    owner = current.runtime.journal.owner
    return [
        int(str(row[0]))
        for row in owner.call(
            lambda writer: writer.query(
                "SELECT length(payload_json) FROM audit_log "
                "WHERE action='RESERVATION_LEDGER' ORDER BY seq"
            )
        )
    ]


@contextmanager
def _counting(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[Counter[str], list[int], Counter[str]]]:
    """Count this lane's work (``counts``) and the domain-wide H1 validation (``debt``)."""
    counts: Counter[str] = Counter()
    hashed: list[int] = []
    debt: Counter[str] = Counter()
    stepping = [0]

    def wrap(module: Any, name: str) -> None:
        original: Callable[..., Any] = getattr(module, name)

        def counted(*args: Any, **kwargs: Any) -> Any:
            counts[name] += 1
            return original(*args, **kwargs)

        monkeypatch.setattr(module, name, counted)

    def wrap_step(module: Any) -> None:
        original: Callable[..., Any] = module._prepare_book_step

        def counted(*args: Any, **kwargs: Any) -> Any:
            counts["prepare_step"] += 1
            stepping[0] += 1
            try:
                return original(*args, **kwargs)
            finally:
                stepping[0] -= 1

        monkeypatch.setattr(module, "_prepare_book_step", counted)

    for name in ("_checked_receipt", "_receipt_anchor", "_audit_record", "_encode"):
        wrap(durable_state, name)
    wrap(durable_state, "decode_state")
    wrap(risk_publication, "decode_state")
    wrap(durable_repository, "encode_root")
    # Every whole-ledger serialization this lane starts (the head's H1 digest).
    wrap(risk_publication, "ledger_data")
    # Both the owner encoder and Store prepare_step enter this actual validator.
    wrap_step(durable_state)
    native_validate = risk_reservations._validate_item

    def validate(value: ReservationItem) -> None:
        debt["_validate_item"] += 1
        if stepping[0]:
            counts["_validate_item"] += 1  # inside a step check: this lane's own work
        native_validate(value)

    monkeypatch.setattr(risk_reservations, "_validate_item", validate)
    native_digest = risk_publication._digest

    def digest(data: bytes) -> str:
        hashed.append(len(data))
        return native_digest(data)

    monkeypatch.setattr(risk_publication, "_digest", digest)
    yield counts, hashed, debt


def test_decision_work_and_row_bytes_do_not_grow_with_the_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every decision leaves one more retained H1 tombstone (its approval is revoked)."""
    with handoff_rig(tmp_path) as current:
        profiles: list[tuple[bool, dict[str, int], int, int]] = []
        debts: list[tuple[int, int]] = []
        with _counting(monkeypatch) as (counts, hashed, debt):
            for number in range(HISTORY):
                published = len(_rows(current))
                payloads = len(_ledger_payloads(current))
                counts.clear()
                hashed.clear()
                debt.clear()
                answer = asyncio.run(current.engine.evaluate(_intent(current, number)))
                work = dict(counts)
                rows = _rows(current)[published:]
                assert len(rows) == 1  # one decision, one bounded row
                profiles.append((answer.approval is not None, work, sum(hashed), len(rows[0][1])))
                debts.append((debt["_validate_item"], sum(_ledger_payloads(current)[payloads:])))
                _release(current, answer)
        # Nothing on the decision path re-encodes, re-decodes or re-validates the whole graph.
        for _, work, _, _ in profiles:
            assert work.get("decode_state", 0) == 0
            assert work.get("_encode", 0) == 0
            assert work.get("encode_root", 0) == 0
            assert work["_checked_receipt"] == work["_receipt_anchor"] == 2  # owner + Store, once
            assert work["prepare_step"] == 2  # owner + Store, once each
            # At most two head ledgers are digested (the parent's, then the decided one's).
            assert work.get("ledger_data", 0) <= 2
        last_kind, last_work, last_hashed, last_size = profiles[-1]
        same = [index for index, row in enumerate(profiles) if index and row[0] is last_kind]
        assert len(same) >= 2
        first_kind, first_work, first_hashed, first_size = profiles[same[0]]
        assert first_kind is last_kind
        assert last_kind is True  # every compared decision appended one H1 original
        # Equal work, including every H1 item validation inside a step check and every
        # whole-ledger digest, although each later decision sees more retained tombstones.
        assert last_work == first_work
        assert last_work["_validate_item"] > 0
        assert last_hashed <= first_hashed + DIGIT_SLACK
        assert last_size <= first_size + DIGIT_SLACK
        # VERIFICATION DEBT outside this lane, measured so it is never mistaken for a bound:
        # the P4 domain's H1 transitions still validate the whole book, and keep_pending still
        # writes the whole ledger into each RESERVATION_LEDGER payload. A delta H1 payload and
        # terminal-tombstone compaction (not built here) must turn these into bounds.
        (first_validated, first_payload), (last_validated, last_payload) = (
            debts[same[0]],
            debts[-1],
        )
        assert first_payload > 0
        assert last_validated > first_validated
        assert last_payload > first_payload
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
            ManualClock(current.world.inputs.now_utc_ns),
            journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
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


def test_tx1_dispatch_step_is_checked_once_on_each_side(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Owner: decision + dispatch steps; Store: the decision step and the dispatch step, each
    checked exactly once (the TX1 checkpoint reuses the check ``_entry_final`` made)."""
    with handoff_rig(tmp_path, requested_leverage=1) as current:
        entry = publication(current)
        with _counting(monkeypatch) as (counts, _, _):

            async def commit() -> tuple[EntryCommitted, dict[str, int]]:
                async with current.engine.prepare_entry(current.world.intents[0]) as prepared:
                    record = dispatch_data(prepared)
                    counts.clear()
                    result = entry.commit(prepared, record)
                    work = dict(counts)
                    assert isinstance(result, EntryCommitted)
                    return result, work

            result, work = asyncio.run(commit())
        assert result.dispatch is not None
        assert work["prepare_step"] == 4
        repository = current.durable.repository
        stored = RiskPublicationRepository(current.runtime.journal.owner).load()
        assert stored is not None
        assert stored.snapshot == repository.financial_snapshot()
        assert stored.sha256 == repository.financial_digest()
        assert repository.is_durable() is True
        rows = _rows(current)
        assert all(is_step_body(body.encode("ascii")) for _, body in rows[-2:])


class _Held(Exception):  # noqa: N818 - a test control signal, not an error
    """Stops the owner's publication after it built its step: nothing reaches the Store."""


def _held_step(
    current: HandoffRig, monkeypatch: pytest.MonkeyPatch, intent: TradeIntent
) -> tuple[_Root, _Root, str]:
    """The owner's honest (before, after, parent) for one approved decision, unpublished."""
    held: list[tuple[_Root, _Root, str]] = []

    def hold(before: _Root, after: _Root, parent: str) -> bytes:
        held.append((before, after, parent))
        raise _Held

    with monkeypatch.context() as patched:
        patched.setattr(durable_repository, "encode_step", hold)
        answer = asyncio.run(current.engine.evaluate(intent))
    assert answer.approval is None  # its publication never committed
    assert len(held) == 1
    return held[0]


def _forgeries(step: FinancialStep, before: _Root) -> dict[str, tuple[FinancialStep, str]]:
    """Step faults no decoder can see; each must be refused by the step check itself."""
    originals = before.books[RiskBook.LIVE].ledger.items
    assert len(originals) == 1  # one retained tombstone of an earlier decision
    assert [index for index, _ in step.ledger_items] == [1]  # the decision's appended original
    appended = step.ledger_items[0][1]
    assert len(step.receipts) == 1
    key, stored = step.receipts[0]
    assert stored.cash is not None
    assert stored.context is not None
    assert stored.ledger_after is None  # the receipt names the step's own checked ledger
    earlier = next(iter(before.receipts))  # a request an earlier step already decided

    def receipt(**changes: Any) -> FinancialStep:
        return replace(step, receipts=((key, replace(stored, **changes)),))

    return {
        "revision": (
            replace(step, revision=step.revision + 1),
            "financial step revision is not its parent's successor",
        ),
        "head": (replace(step, head="0" * 64), "financial step audit head changed"),
        "original": (
            replace(step, ledger_items=((0, appended), (1, appended))),
            "financial H1 original changed",
        ),
        "gap": (replace(step, ledger_items=((2, appended),)), "financial H1 step left a gap"),
        "identity": (
            replace(step, ledger_items=((1, originals[0]),)),
            "financial H1 reservation identity repeated",
        ),
        "unapproved": (
            replace(step, receipts=()),
            "financial H1 originals lost their actual decision receipts",
        ),
        "repeated": (
            replace(step, receipts=((earlier, stored),)),
            "financial request repeated",
        ),
        "outside": (
            receipt(records=(before.head, *stored.records[1:])),
            "financial receipt is outside its audit chain",
        ),
        "request": (
            receipt(request_content=stored.request_content + b"changed"),
            "financial request identity changed",
        ),
        "context": (receipt(context=None), "financial executable context missing"),
        "cash": (
            receipt(cash=replace(stored.cash, held_native=Fraction(-1))),
            "invalid original Fraction fields",
        ),
    }


def _refusal(call: Callable[[], object]) -> str:
    try:
        call()
    except InvalidCommit as refused:
        return str(refused)
    return "ACCEPTED"


def test_store_step_check_refuses_every_forged_step_with_its_exact_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Store's only hot-path validation is the step check: publish and replay alike."""
    with handoff_rig(tmp_path) as current:
        _release(current, asyncio.run(current.engine.evaluate(_intent(current, 0))))
        before, after, parent = _held_step(current, monkeypatch, _intent(current, 1))
        body = encode_step(before, after, parent)
        step = decode_step(body)
        store = RiskPublicationRepository(current.runtime.journal.owner)
        assert store.head_digest() == parent
        complete = encode_root(before)
        expected: dict[str, tuple[str, str]] = {}
        actual: dict[str, tuple[str, str]] = {}
        for fault, (forged_step, reason) in _forgeries(step, before).items():
            forged = durable_state._encode_step(forged_step)
            assert decode_step(forged) == forged_step  # decode-valid: only the check refuses
            head = FinancialHead(decode_state(complete), parent)
            row = PublicationRow(
                head.revision + 2, forged, body_digest(forged), parent, forged_step.head, 1, 0
            )
            expected[fault] = (reason, reason)
            actual[fault] = (
                _refusal(functools.partial(store.publish, parent, forged)),
                _refusal(functools.partial(RiskPublicationRepository._advance, head, row)),
            )
        assert actual == expected
        assert store.head_digest() == parent  # nothing forged was written
        # The honest step on the same parent is accepted: only the forgeries were refused.
        store.publish(parent, body)
        assert store.head_digest() == body_digest(body)
        assert store.load() is not None


def _diverge(current: HandoffRig) -> str:
    """Publish one valid pure step on the Store head through a second repository."""
    repository = current.durable.repository
    root, parent = repository._root, repository.financial_digest()
    book = root.books[RiskBook.LIVE]
    step = FinancialStep(
        1, parent, book.revision + 1, root.head, None, book.ledger.revision, (), (), ()
    )
    body = durable_state._encode_step(step)
    store = RiskPublicationRepository(current.runtime.journal.owner)
    store.publish(parent, body)
    digest = body_digest(body)
    assert store.head_digest() == digest != parent
    return digest


def test_owner_durability_refuses_a_store_head_it_did_not_publish(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        repository = current.durable.repository
        assert repository.is_durable() is True
        assert current.durable.is_durable() is True
        _diverge(current)
        with pytest.raises(AuditWriteError, match=r"^actual FULL financial Store is not current$"):
            repository.is_durable()
        with pytest.raises(AuditWriteError, match=r"^actual FULL financial Store is not current$"):
            current.durable.is_durable()


def test_native_fill_refuses_a_store_head_the_owner_did_not_publish(tmp_path: Path) -> None:
    with native_fill_rig(tmp_path) as current:
        evidence = partial(current)
        prepared = current.fill.oms.prepare_fill(
            current.fill.dispatch.key, current.fill.order, evidence
        )
        repository = current.risk.durable.repository
        before = repository.financial_snapshot()
        diverged = _diverge(current.risk)
        with pytest.raises(
            AuditWriteError, match=r"^native OMS actual financial Store is not current$"
        ):
            repository.commit_fill(prepared, current.publisher._outcome)
        assert repository.financial_snapshot() == before
        store = RiskPublicationRepository(current.fill.journal.owner)
        assert store.head_digest() == diverged


def test_native_order_outcome_refuses_a_store_head_the_owner_did_not_publish(
    tmp_path: Path,
) -> None:
    with native_sent_rig(tmp_path) as current:
        evidence = classified_evidence(current, OutcomeClass.INDETERMINATE)
        prepared = current.fill.oms.prepare_order_outcome(
            current.fill.dispatch.key, current.fill.order, evidence
        )
        repository = current.risk.durable.repository
        before = repository.financial_snapshot()
        diverged = _diverge(current.risk)
        with pytest.raises(
            AuditWriteError, match=r"^native OMS order outcome financial Store is not current$"
        ):
            repository.commit_order_outcome(prepared, current.publisher._order_outcome)
        assert repository.financial_snapshot() == before
        store = RiskPublicationRepository(current.fill.journal.owner)
        assert store.head_digest() == diverged
