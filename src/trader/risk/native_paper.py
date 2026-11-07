"""Explicit PAPER root codec over original risk/receipt/H1/cash algorithms.

A decoded value is DATA, never an installed owner or an approval. The original
LIVE codec entrypoints and the uninstalled Memory publication refusals remain
unchanged. Actual publication must still own the original paper.db FULL unit.
"""

from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, ClassVar, Literal

from pydantic import ConfigDict, TypeAdapter

from trader.risk.durable_state import (
    FinancialBook,
    FinancialHead,
    FinancialStep,
    NativeFinancialState,
    PreparedStep,
    _book_base,
    _check_cash,
    _check_reservations,
    _checked_receipt,
    _digest_text,
    _encode_book_step,
    _prepare_book_step,
    _receipt_anchor,
    audit_records,
    body_digest,
    decode_step,
    durable_state,
)
from trader.risk.memory_store import (
    AnchoredDecision,
    DecisionReceipt,
    InvalidCommit,
    RequestKey,
    _Book,
    _ledger,
    _Root,
)
from trader.risk.replay_scope import _snapshot_replay_scope
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from trader_domain.risk_reservations import ReservationLedger


@dataclass(frozen=True, slots=True)
class PaperRiskRoot:
    """Closed PAPER schema, deliberately distinct from the LIVE codec."""

    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(extra="forbid", strict=True)
    format: Literal["trader.paper-risk-root.v1"]
    financial: NativeFinancialState


def _paper_book(state: NativeFinancialState) -> FinancialBook:
    version: object = state.version
    if (
        type(state) is not NativeFinancialState
        or type(version) is not int
        or version != 1
        or len(state.books) != 1
        or state.books[0].book is not RiskBook.PAPER
    ):
        raise InvalidCommit("native PAPER requires exactly its original PAPER root")
    book = state.books[0]
    if type(book.revision) is not int or book.revision < 0 or book.ledger.book is not book.book:
        raise InvalidCommit("native PAPER root coordinates changed")
    _ledger(book.ledger)
    slots = set()
    for value in book.states:
        checked = durable_state(value)
        identity = (checked.book, checked.scope)
        if checked.book is not RiskBook.PAPER or identity in slots:
            raise InvalidCommit("native PAPER state slots changed")
        slots.add(identity)
    if not slots:
        raise InvalidCommit("native PAPER state slots missing")
    return book


def _validate_paper(value: PaperRiskRoot) -> None:
    if type(value) is not PaperRiskRoot or value.format != "trader.paper-risk-root.v1":
        raise InvalidCommit("native PAPER root schema changed")
    state = value.financial
    book = _paper_book(state)
    records = audit_records(state)
    by_hash = {record.record_hash: record for record in records}
    if len(by_hash) != len(records):
        raise InvalidCommit("native PAPER audit record repeated")
    receipts: dict[RequestKey, DecisionReceipt] = {}
    anchors: dict[str, AnchoredDecision] = {}
    for key, raw in state.receipts:
        if key in receipts:
            raise InvalidCommit("native PAPER request repeated")
        receipt = _checked_receipt(key, raw, book, by_hash)
        anchor = _receipt_anchor(receipt)
        if anchor is not None:
            anchors[receipt.records[-1].record_hash] = anchor
        receipts[key] = receipt
    if len(dict(state.contexts)) != len(state.contexts) or dict(state.contexts) != anchors:
        raise InvalidCommit("native PAPER context index changed")
    _check_cash(book, receipts)
    _check_reservations(book, receipts)


def _root_bytes(value: PaperRiskRoot) -> bytes:
    return canonical_bytes(
        loads_strict(TypeAdapter(PaperRiskRoot).dump_json(value, warnings="error"))
    )


def decode_paper_root(data: bytes) -> PaperRiskRoot:
    """Replay originals without installing a runtime source or renewing its time."""
    with _snapshot_replay_scope():
        if type(data) is not bytes or canonical_bytes(loads_strict(data)) != data:
            raise InvalidCommit("native PAPER root bytes are not canonical")
        value = TypeAdapter(PaperRiskRoot).validate_json(data, strict=True)
        _validate_paper(value)
        if _root_bytes(value) != data:
            raise InvalidCommit("native PAPER root normalized input")
        return value


def encode_paper_root(root: _Root) -> bytes:
    if set(root.books) != {RiskBook.PAPER} or root.books[RiskBook.PAPER].virtual is not None:
        raise InvalidCommit("native PAPER codec cannot accept Memory virtual or LIVE roots")
    book = root.books[RiskBook.PAPER]
    value = PaperRiskRoot(
        "trader.paper-risk-root.v1",
        NativeFinancialState(
            1,
            root.head,
            (
                FinancialBook(
                    RiskBook.PAPER, book.revision, book.states, book.ledger, book.cash_holds
                ),
            ),
            tuple(root.receipts.items()),
            tuple(root.contexts.items()),
            root.records,
        ),
    )
    data = _root_bytes(value)
    decode_paper_root(data)
    return data


def restore_paper_root(initial: _Root, data: bytes) -> _Root:
    value = decode_paper_root(data)
    if set(initial.books) != {RiskBook.PAPER} or initial.books[RiskBook.PAPER].virtual is not None:
        raise InvalidCommit("native PAPER restore cannot replace another runtime book owner")
    book = value.financial.books[0]
    configured = {(row.book, row.scope) for row in initial.books[RiskBook.PAPER].states}
    if configured != {(row.book, row.scope) for row in book.states}:
        raise InvalidCommit("native PAPER restored scopes differ from native configuration")
    state = value.financial
    return _Root(
        state.head,
        MappingProxyType(
            {RiskBook.PAPER: _Book(book.revision, book.states, book.ledger, book.cash_holds, None)}
        ),
        MappingProxyType(dict(state.receipts)),
        MappingProxyType(dict(state.contexts)),
        state.records,
        initial.clock,
        None,
    )


@dataclass(frozen=True, slots=True)
class PaperRiskStep:
    """Distinct PAPER envelope around the original bounded step DATA codec."""

    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(extra="forbid", strict=True)
    format: Literal["trader.paper-risk-step.v1"]
    step_json: str


def _paper_root_book(root: _Root) -> _Book:
    if set(root.books) != {RiskBook.PAPER} or root.books[RiskBook.PAPER].virtual is not None:
        raise InvalidCommit("native PAPER step requires its actual PAPER-only graph")
    book = root.books[RiskBook.PAPER]
    if book.ledger.book is not RiskBook.PAPER or any(
        state.book is not RiskBook.PAPER for state in book.states
    ):
        raise InvalidCommit("native PAPER step book association changed")
    return book


def decode_paper_step(data: bytes) -> FinancialStep:
    if type(data) is not bytes or canonical_bytes(loads_strict(data)) != data:
        raise InvalidCommit("native PAPER step bytes are not canonical")
    value = TypeAdapter(PaperRiskStep).validate_json(data, strict=True)
    if value.format != "trader.paper-risk-step.v1":
        raise InvalidCommit("native PAPER step envelope changed")
    encoded = canonical_bytes(loads_strict(TypeAdapter(PaperRiskStep).dump_json(value)))
    if encoded != data:
        raise InvalidCommit("native PAPER step normalized input")
    return decode_step(value.step_json.encode("ascii"))


def encode_paper_step(before: _Root, after: _Root, parent: str) -> bytes:
    if not _digest_text(parent):
        raise InvalidCommit("native PAPER step parent digest required")
    old, new = _paper_root_book(before), _paper_root_book(after)
    inner = _encode_book_step(before, after, parent, old, new)
    value = PaperRiskStep("trader.paper-risk-step.v1", inner.decode("ascii"))
    data = canonical_bytes(loads_strict(TypeAdapter(PaperRiskStep).dump_json(value)))
    decode_paper_step(data)
    return data


def replay_paper_step(before: _Root, data: bytes, parent: str) -> _Root:
    """Replay only the actual step delta; preserve original source lifetimes/time."""
    old = _paper_root_book(before)
    step = decode_paper_step(data)
    if not _digest_text(parent) or step.parent != parent:
        raise InvalidCommit("native PAPER step parent changed")
    with _snapshot_replay_scope():
        prepared = _prepare_book_step(_book_base(before, old), step)
    receipts, contexts = dict(before.receipts), dict(before.contexts)
    receipts.update(prepared.receipts)
    contexts.update(prepared.contexts)
    book = _Book(
        prepared.revision,
        prepared.states,
        prepared.ledger,
        (*old.cash_holds, *prepared.cash_holds),
        None,
    )
    return _Root(
        prepared.head,
        MappingProxyType({RiskBook.PAPER: book}),
        MappingProxyType(receipts),
        MappingProxyType(contexts),
        (*before.records, *prepared.records),
        before.clock,
        before.market,
    )


class PaperRiskGraph:
    """The one original bounded graph held by the actual native journal replayer.

    This class contains verified DATA, not a financial owner, approval or writer.
    Complete snapshots are restricted to restart/inspection; step checks are bounded.
    """

    def __init__(self, data: bytes) -> None:
        decoded = decode_paper_root(data)
        self._head = FinancialHead(decoded.financial, body_digest(data))

    @property
    def digest(self) -> str:
        return self._head.digest

    @property
    def revision(self) -> int:
        return self._head.revision

    @property
    def audit_head(self) -> str:
        return self._head.head

    def initial_records(self) -> tuple[bytes, ...]:
        """Genesis/restart audit DATA only; normal steps use their own delta."""
        return tuple(self._head.records)

    def ledger(self) -> "ReservationLedger":
        return self._head.ledger

    def prepare(self, data: bytes) -> PreparedStep:
        step = decode_paper_step(data)
        if step.parent != self._head.digest:
            raise InvalidCommit("native PAPER step parent changed")
        with _snapshot_replay_scope():
            return _prepare_book_step(self._head.base(), step)

    def commit(self, prepared: PreparedStep, data: bytes) -> None:
        # The native journal calls this only for its already-verified committed row.
        # Pure model/graph mutation alone never establishes physical publication.
        self._head.commit(prepared, body_digest(data))

    def snapshot(self) -> bytes:
        head = self._head
        value = PaperRiskRoot(
            "trader.paper-risk-root.v1",
            NativeFinancialState(
                1,
                head.head,
                (
                    FinancialBook(
                        RiskBook.PAPER,
                        head.revision,
                        head.states,
                        head.ledger,
                        tuple(head.cash_holds),
                    ),
                ),
                tuple(head.receipts.items()),
                tuple(head.contexts.items()),
                tuple(head.records),
            ),
        )
        data = _root_bytes(value)
        decode_paper_root(data)
        return data
