"""E4/E11 closed native LIVE financial-state codec, without runtime source authority.

The complete financial graph is retained. Clock/market producer identities and
virtual-book capabilities are never encoded; restart needs fresh native sources.
No record, approval, H1 or cash arithmetic is implemented a second time here.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import ClassVar, Literal

from pydantic import ConfigDict, TypeAdapter

from trader.risk.memory_store import (
    AnchoredDecision,
    AuditItem,
    DecisionReceipt,
    InvalidCommit,
    RequestKey,
    _Book,
    _CashHold,
    _ledger,
    _model,
    _receipt,
    _request,
    _Root,
    _stamp,
)
from trader.risk.reservations import reservation_spec_from_context
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_records import (
    GENESIS_HASH,
    RiskCheckRecord,
    RiskEventRecord,
    RiskStateRecord,
    canonical_json,
    verify_chain,
)
from trader_domain.risk_replay import decode_decision_context
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.risk_state import RiskState


def durable_state(value: RiskState) -> RiskState:
    checked = _model(RiskState, value)
    if not checked.durable:
        raise InvalidCommit("native durable state must retain its durable identity")
    return checked


@dataclass(frozen=True, slots=True)
class FinancialBook:
    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(extra="forbid", strict=True)
    book: RiskBook
    revision: int
    states: tuple[RiskState, ...]
    ledger: ReservationLedger
    cash_holds: tuple[_CashHold, ...]


@dataclass(frozen=True, slots=True)
class NativeFinancialState:
    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(extra="forbid", strict=True)
    version: Literal[1]
    head: str
    books: tuple[FinancialBook, ...]
    receipts: tuple[tuple[RequestKey, DecisionReceipt], ...]
    contexts: tuple[tuple[str, AnchoredDecision], ...]
    records: tuple[bytes, ...]


def audit_records(state: NativeFinancialState) -> tuple[AuditItem, ...]:
    records: list[AuditItem] = []
    for data in state.records:
        value = loads_strict(data)
        if type(value) is not dict:
            raise InvalidCommit("financial audit record is not an object")
        kind = value.get("record_kind")
        if kind == "RISK_CHECK":
            record: AuditItem = RiskCheckRecord.from_json(data)
        elif kind == "RISK_STATE":
            record = RiskStateRecord.from_json(data)
        elif kind == "RISK_EVENT":
            record = RiskEventRecord.from_json(data)
        else:
            raise InvalidCommit("financial audit record kind refused")
        if record.to_json().encode("ascii") != data:
            raise InvalidCommit("financial audit bytes changed")
        records.append(record)
    result = tuple(records)
    verify_chain(result)
    if state.head != (result[-1].record_hash if result else GENESIS_HASH):
        raise InvalidCommit("financial audit head changed")
    return result


def _receipt_anchor(receipt: DecisionReceipt) -> AnchoredDecision | None:
    binding = receipt.context
    answer = receipt.answer
    if binding is None:
        if answer.verdict.effect is IntentEffect.RISK_INCREASING and (
            answer.approval is not None or answer.protection_approval is not None
        ):
            raise InvalidCommit("financial executable context missing")
        return None
    final = receipt.records[-1]
    context = decode_decision_context(
        binding.context_bytes, expected_context_hash=binding.context_hash
    )
    replayed = context.replay(
        expected_context_hash=binding.context_hash,
        expected_release_sha256=binding.release_sha256,
        expected_record_bytes=final.to_json().encode("ascii"),
    )
    if binding.record_hash != final.record_hash or canonical_json(
        replayed.answer
    ) != canonical_json(answer):
        raise InvalidCommit("financial context answer changed")
    if answer.approval is not None:
        spec = reservation_spec_from_context(
            binding.context_bytes,
            expected_context_hash=binding.context_hash,
            expected_release_sha256=binding.release_sha256,
            expected_record_bytes=final.to_json().encode("ascii"),
        )
        installed = [
            item.spec
            for item in receipt.ledger_after.items
            if item.spec.original.reservation_id == answer.approval.reservation_id
        ]
        if installed != [spec]:
            raise InvalidCommit("financial receipt lost its actual reservation")
    return AnchoredDecision(
        binding.context_hash,
        binding.release_sha256,
        binding.context_bytes,
        final.to_json().encode("ascii"),
    )


def _checked_receipt(
    key: RequestKey,
    raw: DecisionReceipt,
    book: FinancialBook,
    by_hash: Mapping[str, AuditItem],
) -> DecisionReceipt:
    receipt = _receipt(raw, state_copy=durable_state)
    _, actual_key, content = _request(receipt.request)
    if key != actual_key or content != raw.request_content:
        raise InvalidCommit("financial request identity changed")
    if receipt.before.book is not book.book or receipt.after.book is not book.book:
        raise InvalidCommit("financial receipt book changed")
    if not receipt.records:
        raise InvalidCommit("financial receipt records missing")
    if receipt.before.audit_head != receipt.records[0].prev_hash or (
        receipt.after.audit_head != receipt.records[-1].record_hash
    ):
        raise InvalidCommit("financial receipt audit coordinates changed")
    verify_chain(receipt.records, start=receipt.before.audit_head)
    if any(by_hash.get(row.record_hash) != row for row in receipt.records):
        raise InvalidCommit("financial receipt is outside its audit chain")
    if receipt.answer.approval is not None:
        receipt.answer.approval.verify()
    if receipt.answer.protection_approval is not None:
        receipt.answer.protection_approval.verify()
    return receipt


def _check_cash(book: FinancialBook, receipts: Mapping[RequestKey, DecisionReceipt]) -> None:
    expected_holds = tuple(
        _CashHold(receipt.records[-1].record_hash, receipt.cash.requirement, receipt.after, key)
        for key, receipt in receipts.items()
        if receipt.cash is not None
    )
    if book.cash_holds != expected_holds:
        raise InvalidCommit("financial cash hold index changed")
    for hold in book.cash_holds:
        requirement = replace(hold.requirement)  # Original constructor replays all financial facts.
        after = _stamp(hold.after)
        held_receipt = receipts.get(hold.key)
        if (
            held_receipt is None
            or held_receipt.cash is None
            or (
                hold.record_hash != held_receipt.records[-1].record_hash
                or after != held_receipt.after
                or requirement != held_receipt.cash.requirement
            )
        ):
            raise InvalidCommit("financial cash hold lost its native receipt")


def _checked_book(state: NativeFinancialState) -> FinancialBook:
    if len(state.books) != 1 or state.books[0].book is not RiskBook.LIVE:
        raise InvalidCommit("durable financial owner requires exactly its LIVE book")
    book = state.books[0]
    if type(book.revision) is not int or book.revision < 0 or book.ledger.book is not book.book:
        raise InvalidCommit("financial book identity changed")
    _ledger(book.ledger)
    slots = set()
    for item in book.states:
        checked = durable_state(item)
        identity = (checked.book, checked.scope)
        if checked.book is not book.book or identity in slots:
            raise InvalidCommit("financial state slots changed")
        slots.add(identity)
    if not slots:
        raise InvalidCommit("financial state slots missing")
    return book


def _check_reservations(
    book: FinancialBook, receipts: Mapping[RequestKey, DecisionReceipt]
) -> None:
    originals = {}
    for receipt in receipts.values():
        approval = receipt.answer.approval
        if approval is None:
            continue
        matching = [
            item.spec
            for item in receipt.ledger_after.items
            if item.spec.original.reservation_id == approval.reservation_id
        ]
        if len(matching) != 1 or approval.reservation_id in originals:
            raise InvalidCommit("financial reservation receipt identity changed")
        originals[approval.reservation_id] = matching[0]
    actual = {item.spec.original.reservation_id: item.spec for item in book.ledger.items}
    if len(actual) != len(book.ledger.items) or actual != originals:
        raise InvalidCommit("financial H1 originals lost their actual decision receipts")


def _validate(state: NativeFinancialState) -> None:
    if (
        type(state) is not NativeFinancialState
        or type(state.version) is not int
        or state.version != 1
    ):
        raise InvalidCommit("financial schema refused")
    book = _checked_book(state)
    records = audit_records(state)
    by_hash = {record.record_hash: record for record in records}
    if len(by_hash) != len(records):
        raise InvalidCommit("financial audit record repeated")
    anchors: dict[str, AnchoredDecision] = {}
    receipts: dict[RequestKey, DecisionReceipt] = {}
    for key, raw in state.receipts:
        if key in receipts:
            raise InvalidCommit("financial request repeated")
        receipt = _checked_receipt(key, raw, book, by_hash)
        anchor = _receipt_anchor(receipt)
        if anchor is not None:
            anchors[receipt.records[-1].record_hash] = anchor
        receipts[key] = receipt
    if len(dict(state.contexts)) != len(state.contexts) or dict(state.contexts) != anchors:
        raise InvalidCommit("financial context index changed")
    _check_cash(book, receipts)
    _check_reservations(book, receipts)


def _encode(state: NativeFinancialState) -> bytes:
    adapter = TypeAdapter(NativeFinancialState)
    return canonical_bytes(loads_strict(adapter.dump_json(state)))


def decode_state(data: bytes) -> NativeFinancialState:
    if type(data) is not bytes or canonical_bytes(loads_strict(data)) != data:
        raise InvalidCommit("financial snapshot bytes are not canonical")
    state = TypeAdapter(NativeFinancialState).validate_json(data, strict=True)
    _validate(state)
    if _encode(state) != data:
        raise InvalidCommit("financial snapshot normalized or ignored input")
    return state


def encode_root(root: _Root) -> bytes:
    if set(root.books) != {RiskBook.LIVE} or root.books[RiskBook.LIVE].virtual is not None:
        raise InvalidCommit(
            "durable financial publication is LIVE only; virtual owners stay ephemeral"
        )
    book = root.books[RiskBook.LIVE]
    state = NativeFinancialState(
        1,
        root.head,
        (FinancialBook(RiskBook.LIVE, book.revision, book.states, book.ledger, book.cash_holds),),
        tuple(root.receipts.items()),
        tuple(root.contexts.items()),
        root.records,
    )
    data = _encode(state)
    decode_state(data)
    return data


def restore_root(initial: _Root, data: bytes) -> _Root:
    state = decode_state(data)
    if set(initial.books) != {RiskBook.LIVE} or initial.books[RiskBook.LIVE].virtual is not None:
        raise InvalidCommit("durable restoration cannot replace another native book owner")
    book = state.books[0]
    configured = {(row.book, row.scope) for row in initial.books[RiskBook.LIVE].states}
    if configured != {(row.book, row.scope) for row in book.states}:
        raise InvalidCommit("restored financial scopes differ from explicit native configuration")
    return _Root(
        state.head,
        MappingProxyType(
            {RiskBook.LIVE: _Book(book.revision, book.states, book.ledger, book.cash_holds, None)}
        ),
        MappingProxyType(dict(state.receipts)),
        MappingProxyType(dict(state.contexts)),
        state.records,
        initial.clock,
        None,
    )
