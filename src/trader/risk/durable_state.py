"""E4/E11 closed native LIVE financial-state codec, without runtime source authority.

The complete financial graph is retained. Clock/market producer identities and
virtual-book capabilities are never encoded; restart needs fresh native sources.
No record, approval, H1 or cash arithmetic is implemented a second time here.

Bounded publication (P5 lane RiskDelta, P4 R8 rules): the Store keeps the complete graph as
ONE genesis snapshot followed by one canonical step per publication. A step carries only what
that publication appended or replaced (records, receipts, changed H1 items, changed state
slots) and names its parent by digest, so a row's bytes, its encode/decode and its validation
do not grow with the history. A receipt's states/ledger/records are written as references to
the step that committed it; contexts and cash holds are derived from the receipts exactly as
the complete validation derives them. Applying every step to the genesis snapshot restores the
same canonical graph, which is then validated in full once (``decode_state``).

A step's H1 check revalidates only the items it changed or appended: every older item was
checked by the step (or snapshot) that installed it, and a reservation-id index of the parent
ledger keeps whole-book identity uniqueness without walking the book. A receipt whose ledger
is the step's own checked ledger is not revalidated a second time.

Verification debt (outside this lane: the P4 domain and ``keep_pending``): the original H1
transitions (reserve/dispatch/fill/terminal/expiry) still validate the whole book, the Store
side still digests one canonical whole-ledger body per new ledger (``keep_pending`` writes it
into the RESERVATION_LEDGER audit payload and the publication repository compares its digest),
and retained terminal tombstones are never compacted. So per-decision work is bounded only for
this codec's own step checks; the H1 audit payload still grows with the retained items.
"""

import hashlib
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from functools import cache
from itertools import compress, islice
from operator import is_not
from types import MappingProxyType
from typing import ClassVar, Final, Literal

from pydantic import ConfigDict, TypeAdapter

from trader.risk.memory_store import (
    AdmissionStamp,
    AnchoredDecision,
    AuditItem,
    CashPublication,
    ContextBinding,
    DecisionReceipt,
    DecisionRequest,
    EvaluationRequest,
    InvalidCommit,
    PaperCashPublication,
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
from trader.risk.recovered_management import recovered_check_record
from trader.risk.replay_scope import _decode_replayed_context, _snapshot_replay_scope
from trader.risk.reservations import _reservation_from_replayed
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.recovered_management import RecoveredManagementRequest
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import (
    GENESIS_HASH,
    RiskCheckRecord,
    RiskEventRecord,
    RiskStateRecord,
    canonical_json,
    verify_chain,
)
from trader_domain.risk_reservations import ReservationItem, ReservationLedger, ReservationSpec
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


def _audit_record(data: bytes) -> AuditItem:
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
    return record


def audit_records(state: NativeFinancialState) -> tuple[AuditItem, ...]:
    result = tuple(_audit_record(data) for data in state.records)
    verify_chain(result)
    if state.head != (result[-1].record_hash if result else GENESIS_HASH):
        raise InvalidCommit("financial audit head changed")
    return result


def _installed(
    ledger: ReservationLedger, reservation_id: object, index: Mapping[str, int] | None
) -> list[ReservationSpec]:
    """Every installed original with this identity; ``index`` is a complete unique id index."""
    if index is None:
        return [
            item.spec
            for item in ledger.items
            if item.spec.original.reservation_id == reservation_id
        ]
    position = index.get(reservation_id) if type(reservation_id) is str else None
    return [] if position is None else [ledger.items[position].spec]


def _receipt_anchor(
    receipt: DecisionReceipt, index: Mapping[str, int] | None = None
) -> AnchoredDecision | None:
    binding = receipt.context
    answer = receipt.answer
    if binding is None:
        if answer.verdict.effect is IntentEffect.RISK_INCREASING and (
            answer.approval is not None or answer.protection_approval is not None
        ):
            raise InvalidCommit("financial executable context missing")
        return None
    final = receipt.records[-1]
    context, replayed = _decode_replayed_context(
        binding.context_bytes,
        expected_context_hash=binding.context_hash,
        expected_release_sha256=binding.release_sha256,
        expected_record_bytes=final.to_json().encode("ascii"),
    )
    if binding.record_hash != final.record_hash or canonical_json(
        replayed.answer
    ) != canonical_json(answer):
        raise InvalidCommit("financial context answer changed")
    if answer.approval is not None:
        spec = _reservation_from_replayed(context, replayed)
        installed = _installed(receipt.ledger_after, answer.approval.reservation_id, index)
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
    *,
    checked: ReservationLedger | None = None,
) -> DecisionReceipt:
    if checked is not None and raw.ledger_after is checked:
        # ``checked`` is a step's own H1 ledger, already checked item by item (``_step_ledger``);
        # every other receipt field is copied and revalidated exactly as below.
        placeholder = replace(raw, ledger_after=ReservationLedger(checked.book))
        receipt = replace(_receipt(placeholder, state_copy=durable_state), ledger_after=checked)
    else:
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
    if type(receipt.request.intent) is RecoveredManagementRequest:
        _checked_recovered_receipt(receipt)
    if receipt.answer.approval is not None:
        receipt.answer.approval.verify()
    if receipt.answer.protection_approval is not None:
        receipt.answer.protection_approval.verify()
    return receipt


def _checked_recovered_receipt(receipt: DecisionReceipt) -> None:
    """Replay the actual position request, including its original operation horizon.

    A recovered reduction uses the same receipt and RiskCheckRecord schema. It
    cannot acquire entry context, cash, protection approval or a recheck chain on
    restoration; missing historical horizons stay missing in the retained DATA.
    """
    request = receipt.request
    original = request.intent
    if type(original) is not RecoveredManagementRequest:
        raise InvalidCommit("exact recovered financial request required")
    if (
        type(request) is not EvaluationRequest
        or receipt.answer.verdict.effect is not IntentEffect.RISK_REDUCING
        or receipt.answer.approval is not None
        or receipt.answer.protection_approval is not None
        or receipt.context is not None
        or receipt.cash is not None
        or len(receipt.records) != 1
        or type(receipt.records[0]) is not RiskCheckRecord
        or receipt.after.revision != receipt.before.revision + 1
    ):
        raise InvalidCommit("recovered financial receipt is reduction-only")
    final = receipt.records[0]
    rebuilt = recovered_check_record(
        original,
        receipt.answer.verdict,
        prev_hash=final.prev_hash,
        at_utc_ns=final.at_utc_ns,
    )
    if rebuilt.to_json() != final.to_json():
        raise InvalidCommit("recovered financial record differs from request or answer")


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


@cache
def _state_adapter() -> TypeAdapter[NativeFinancialState]:
    return TypeAdapter(NativeFinancialState)


def _encode(state: NativeFinancialState) -> bytes:
    return canonical_bytes(loads_strict(_state_adapter().dump_json(state)))


def decode_state(data: bytes) -> NativeFinancialState:
    with _snapshot_replay_scope():
        if type(data) is not bytes or canonical_bytes(loads_strict(data)) != data:
            raise InvalidCommit("financial snapshot bytes are not canonical")
        state = _state_adapter().validate_json(data, strict=True)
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


# ---------------------------------------------------------------------------------------------
# Bounded publication steps (P5 lane RiskDelta)
# ---------------------------------------------------------------------------------------------

_HEX: Final = frozenset("0123456789abcdef")
_DIGEST_LENGTH: Final = 64


@dataclass(frozen=True, slots=True)
class StoredReceipt:
    """One committed receipt inside the step that committed it.

    ``records`` names that step's records by hash; ``states_after``/``ledger_after`` None means
    the step's own resulting state slots / H1 ledger (the same objects the commit installed).
    """

    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(extra="forbid", strict=True)
    request: DecisionRequest
    request_content: bytes
    before: AdmissionStamp
    after: AdmissionStamp
    answer: GateAnswer
    records: tuple[str, ...]
    context: ContextBinding | None
    states_after: tuple[RiskState, ...] | None
    ledger_after: ReservationLedger | None
    cash: CashPublication | PaperCashPublication | None


@dataclass(frozen=True, slots=True)
class FinancialStep:
    """What one publication appended to or replaced in its parent's complete graph.

    ``parent`` is the parent publication's digest (the SHA-256 of its stored body), so the
    steps form one hash chain from the genesis snapshot. ``states`` None: unchanged slots.
    ``ledger_items``: (index, item) of every replaced H1 item and every appended one.
    """

    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(extra="forbid", strict=True)
    step: Literal[1]
    parent: str
    revision: int
    head: str
    states: tuple[RiskState, ...] | None
    ledger_revision: int
    ledger_items: tuple[tuple[int, ReservationItem], ...]
    receipts: tuple[tuple[RequestKey, StoredReceipt], ...]
    records: tuple[bytes, ...]


@dataclass(frozen=True, slots=True)
class StepBase:
    """The parent coordinates a step is checked against (a native root or a Store head)."""

    head: str
    revision: int
    states: tuple[RiskState, ...]
    ledger: ReservationLedger
    receipts: Mapping[RequestKey, DecisionReceipt]
    contexts: Mapping[str, AnchoredDecision]
    # reservation_id -> index of EVERY item of ``ledger`` (complete; ids are unique).
    reservations: Mapping[str, int]


@dataclass(frozen=True, slots=True)
class PreparedStep:
    """A checked step: the successor's coordinates and exactly what it appends."""

    revision: int
    head: str
    states: tuple[RiskState, ...]
    ledger: ReservationLedger
    records: tuple[bytes, ...]
    audit: tuple[AuditItem, ...]
    receipts: tuple[tuple[RequestKey, DecisionReceipt], ...]
    contexts: tuple[tuple[str, AnchoredDecision], ...]
    cash_holds: tuple[_CashHold, ...]
    states_changed: bool
    # reservation_id -> index of each H1 item this step appended (the id index's delta).
    appended: Mapping[str, int]

    @property
    def ledger_only(self) -> bool:
        """True for a pure H1 lifecycle step (dispatch, fill, terminal, unknown, expiry)."""
        return not (self.records or self.receipts or self.states_changed)


@cache
def _step_adapter() -> TypeAdapter[FinancialStep]:
    return TypeAdapter(FinancialStep)


def _encode_step(step: FinancialStep) -> bytes:
    return canonical_bytes(loads_strict(_step_adapter().dump_json(step)))


def body_digest(body: bytes) -> str:
    """A publication's identity: the SHA-256 of its stored body (snapshot or step)."""
    if type(body) is not bytes:
        raise InvalidCommit("financial publication bytes required")
    return hashlib.sha256(body).hexdigest()


def _digest_text(value: object) -> bool:
    return type(value) is str and len(value) == _DIGEST_LENGTH and set(value) <= _HEX


def decode_step(data: bytes) -> FinancialStep:
    if type(data) is not bytes or canonical_bytes(loads_strict(data)) != data:
        raise InvalidCommit("financial step bytes are not canonical")
    step = _step_adapter().validate_json(data, strict=True)
    if _encode_step(step) != data:
        raise InvalidCommit("financial step normalized or ignored input")
    if (
        not _digest_text(step.parent)
        or type(step.revision) is not int
        or step.revision < 1
        or type(step.ledger_revision) is not int
        or step.ledger_revision < 0
    ):
        raise InvalidCommit("financial step coordinates refused")
    return step


def is_step_body(data: bytes) -> bool:
    """A step body is an object with the key ``step``; a snapshot never has that key."""
    if type(data) is not bytes:
        raise InvalidCommit("financial publication bytes required")
    value = loads_strict(data)
    return type(value) is dict and "step" in value


def _step_states_for_book(
    base: tuple[RiskState, ...], proposed: tuple[RiskState, ...], book: RiskBook
) -> tuple[RiskState, ...]:
    slots = []
    for item in proposed:
        checked = durable_state(item)
        if checked.book is not book:
            raise InvalidCommit("financial state slots changed")
        slots.append((checked.book, checked.scope))
    if len(set(slots)) != len(slots) or set(slots) != {(row.book, row.scope) for row in base}:
        raise InvalidCommit("financial state slots changed")
    return proposed


def ledger_index(ledger: ReservationLedger) -> dict[str, int]:
    """reservation_id -> index of every item of a ledger whose identities are unique."""
    return {item.spec.original.reservation_id: index for index, item in enumerate(ledger.items)}


class ReservationIndex(Mapping[str, int]):
    """The complete id index of a step's ledger: its parent's index plus what it appended.

    The appended ids were checked absent from the parent's index (``_step_ledger``); a holder
    may later add the same entries to that parent (``FinancialHead.commit``), which leaves
    every lookup unchanged. A lookup is O(1), nothing is copied and nothing is changed here.
    """

    __slots__ = ("_appended", "_parent")

    def __init__(self, appended: Mapping[str, int], parent: Mapping[str, int]) -> None:
        self._appended = appended
        self._parent = parent

    def __getitem__(self, key: str) -> int:
        if key in self._appended:
            return self._appended[key]
        return self._parent[key]

    def __iter__(self) -> Iterator[str]:
        yield from self._parent
        yield from (key for key in self._appended if key not in self._parent)

    def __len__(self) -> int:
        return len(self._parent) + sum(1 for key in self._appended if key not in self._parent)


def _stepped_ledger(
    book: RiskBook, revision: int, items: tuple[ReservationItem, ...]
) -> ReservationLedger:
    """The successor ledger, without re-running the whole-book constructor check.

    ``_step_ledger`` has established everything that check covers: the book, the revision and
    every changed item through the original constructor, every unchanged item when its own step
    (or snapshot) installed it, and identity uniqueness through the parent's id index.
    """
    ledger = object.__new__(ReservationLedger)
    object.__setattr__(ledger, "book", book)
    object.__setattr__(ledger, "revision", revision)
    object.__setattr__(ledger, "items", items)
    return ledger


def _step_ledger(
    base: StepBase, step: FinancialStep
) -> tuple[ReservationLedger, dict[str, int], Mapping[str, int]]:
    """The checked successor H1 ledger, the ids the step appended and the successor's index."""
    parent = base.ledger
    if not step.ledger_items and step.ledger_revision == parent.revision:
        return parent, {}, base.reservations
    if step.ledger_revision < parent.revision:
        raise InvalidCommit("financial H1 revision regressed")
    items = list(parent.items)
    appended: dict[str, int] = {}
    previous = -1
    for index, item in step.ledger_items:
        if type(index) is not int or index <= previous:
            raise InvalidCommit("financial H1 step order refused")
        previous = index
        if index < len(parent.items):
            if item.spec != parent.items[index].spec:
                raise InvalidCommit("financial H1 original changed")
            items[index] = item
        elif index == len(items):
            reservation_id = item.spec.original.reservation_id
            if reservation_id in base.reservations or reservation_id in appended:
                raise InvalidCommit("financial H1 reservation identity repeated")
            appended[reservation_id] = index
            items.append(item)
        else:
            raise InvalidCommit("financial H1 step left a gap")
    # Every original event/witness of each changed item, its book and the revision are
    # revalidated by the original constructors (bounded by the step). A replaced item keeps its
    # original, so its identity and index; an appended identity was checked against the parent's
    # complete id index above. Nothing older is revalidated: its own step already did that.
    changed = tuple(item for _, item in step.ledger_items)
    _ledger(ReservationLedger(parent.book, step.ledger_revision, changed))
    known = ReservationIndex(appended, base.reservations) if appended else base.reservations
    return _stepped_ledger(parent.book, step.ledger_revision, tuple(items)), appended, known


def prepare_step(base: StepBase, step: FinancialStep) -> PreparedStep:
    """Check one step against its parent exactly as the complete validation would.

    Only the step's own records, receipts, contexts, cash holds and H1 items are examined;
    everything older was checked when its own step (or the genesis snapshot) was.
    """
    if type(step) is not FinancialStep or step.revision != base.revision + 1:
        raise InvalidCommit("financial step revision is not its parent's successor")
    if base.ledger.book is not RiskBook.LIVE:
        raise InvalidCommit("durable financial owner requires exactly its LIVE book")
    return _prepare_book_step(base, step)


def _checked_recovered_step(
    base: StepBase, step: FinancialStep, receipt: DecisionReceipt, ledger: ReservationLedger
) -> None:
    if type(receipt.request.intent) is RecoveredManagementRequest and (
        len(step.receipts) != 1
        or step.states is not None
        or ledger != base.ledger
        or receipt.ledger_after != base.ledger
        or receipt.states_after != base.states
        or receipt.before != AdmissionStamp(base.ledger.book, base.revision, base.head)
        or receipt.after != AdmissionStamp(base.ledger.book, step.revision, step.head)
    ):
        raise InvalidCommit("recovered financial step changes only its decision audit")


def _prepare_book_step(base: StepBase, step: FinancialStep) -> PreparedStep:  # noqa: C901 -- Original single bounded financial check.
    if type(step) is not FinancialStep or step.revision != base.revision + 1:
        raise InvalidCommit("financial step revision is not its parent's successor")
    records = tuple(_audit_record(data) for data in step.records)
    verify_chain(records, start=base.head)
    head = records[-1].record_hash if records else base.head
    if step.head != head:
        raise InvalidCommit("financial step audit head changed")
    states = (
        base.states
        if step.states is None
        else _step_states_for_book(base.states, step.states, base.ledger.book)
    )
    ledger, appended_ids, index = _step_ledger(base, step)
    book = FinancialBook(base.ledger.book, step.revision, states, ledger, ())
    by_hash = {record.record_hash: record for record in records}
    if len(by_hash) != len(records):
        raise InvalidCommit("financial audit record repeated")
    receipts: list[tuple[RequestKey, DecisionReceipt]] = []
    contexts: list[tuple[str, AnchoredDecision]] = []
    holds: list[_CashHold] = []
    approved: dict[str | None, object] = {}
    for key, stored in step.receipts:
        if key in base.receipts or any(key == seen for seen, _ in receipts):
            raise InvalidCommit("financial request repeated")
        try:
            owned = tuple(by_hash[record_hash] for record_hash in stored.records)
        except KeyError:
            raise InvalidCommit("financial receipt is outside its audit chain") from None
        raw = DecisionReceipt(
            stored.request,
            stored.request_content,
            stored.before,
            stored.after,
            stored.answer,
            owned,
            stored.context,
            states if stored.states_after is None else stored.states_after,
            ledger if stored.ledger_after is None else stored.ledger_after,
            stored.cash,
        )
        receipt = _checked_receipt(
            key, raw, book, by_hash, checked=ledger if stored.ledger_after is None else None
        )
        _checked_recovered_step(base, step, receipt, ledger)
        # The step's own ledger is answered by its id index; a stored whole ledger is scanned.
        lookup = index if receipt.ledger_after is ledger else None
        final = receipt.records[-1].record_hash
        anchor = _receipt_anchor(receipt, lookup)
        if anchor is not None:
            if final in base.contexts or any(final == seen for seen, _ in contexts):
                raise InvalidCommit("financial context index changed")
            contexts.append((final, anchor))
        if receipt.cash is not None:
            hold = _CashHold(final, receipt.cash.requirement, receipt.after, key)
            replace(hold.requirement)  # Original constructor replays all financial facts.
            _stamp(hold.after)
            holds.append(hold)
        approval = receipt.answer.approval
        if approval is not None:
            matching = _installed(receipt.ledger_after, approval.reservation_id, lookup)
            if len(matching) != 1 or approval.reservation_id in approved:
                raise InvalidCommit("financial reservation receipt identity changed")
            approved[approval.reservation_id] = matching[0]
        receipts.append((key, raw))
    appended = {
        item.spec.original.reservation_id: item.spec
        for item in ledger.items[len(base.ledger.items) :]
    }
    if appended != approved:
        raise InvalidCommit("financial H1 originals lost their actual decision receipts")
    return PreparedStep(
        step.revision,
        head,
        states,
        ledger,
        step.records,
        records,
        tuple(receipts),
        tuple(contexts),
        tuple(holds),
        step.states is not None,
        MappingProxyType(appended_ids),
    )


class FinancialHead:
    """The complete graph of one verified publication head, held by ONE Store cache entry.

    Appends are O(step). It changes only through ``commit``; a holder that can still fail
    after ``commit`` drops its reference first, so a half-published head is never reused.
    """

    __slots__ = (
        "cash_holds",
        "contexts",
        "digest",
        "head",
        "ledger",
        "ledger_hash",
        "receipts",
        "records",
        "reservations",
        "revision",
        "states",
    )

    def __init__(self, state: NativeFinancialState, digest: str) -> None:
        if type(state) is not NativeFinancialState or not _digest_text(digest):
            raise InvalidCommit("financial head requires a decoded state and its digest")
        book = state.books[0]
        self.digest = digest
        self.head = state.head
        self.revision = book.revision
        self.states = book.states
        self.ledger = book.ledger
        self.cash_holds = list(book.cash_holds)
        self.receipts = dict(state.receipts)
        self.contexts = dict(state.contexts)
        self.records = list(state.records)
        # The complete id index of ``ledger`` (the decoded ledger's identities are unique);
        # each commit adds only what its step appended.
        self.reservations = ledger_index(book.ledger)
        # A Store's digest of exactly the ledger object named here, kept by its holder so a
        # head's whole-ledger digest is computed once per installed ledger, never per read.
        self.ledger_hash: tuple[ReservationLedger, str] | None = None

    def base(self) -> StepBase:
        return StepBase(
            self.head,
            self.revision,
            self.states,
            self.ledger,
            self.receipts,
            self.contexts,
            self.reservations,
        )

    def prepare(self, step: FinancialStep) -> PreparedStep:
        if step.parent != self.digest:
            raise InvalidCommit("financial step parent is not this head")
        return prepare_step(self.base(), step)

    def commit(self, prepared: PreparedStep, digest: str) -> None:
        if type(prepared) is not PreparedStep or not _digest_text(digest):
            raise InvalidCommit("financial head requires a prepared step and its digest")
        self.digest = digest
        self.head = prepared.head
        self.revision = prepared.revision
        self.states = prepared.states
        self.ledger = prepared.ledger
        self.cash_holds.extend(prepared.cash_holds)
        self.receipts.update(prepared.receipts)
        self.contexts.update(prepared.contexts)
        self.records.extend(prepared.records)
        self.reservations.update(prepared.appended)

    def state(self) -> NativeFinancialState:
        """The complete graph (O(history)); restart and inspection only."""
        return NativeFinancialState(
            1,
            self.head,
            (
                FinancialBook(
                    RiskBook.LIVE, self.revision, self.states, self.ledger, tuple(self.cash_holds)
                ),
            ),
            tuple(self.receipts.items()),
            tuple(self.contexts.items()),
            tuple(self.records),
        )

    def snapshot(self) -> bytes:
        """The canonical complete bytes, validated in full (``decode_state``)."""
        data = _encode(self.state())
        decode_state(data)
        return data


def _live_book(root: _Root) -> _Book:
    if set(root.books) != {RiskBook.LIVE} or root.books[RiskBook.LIVE].virtual is not None:
        raise InvalidCommit(
            "durable financial publication is LIVE only; virtual owners stay ephemeral"
        )
    return root.books[RiskBook.LIVE]


def root_base(root: _Root) -> StepBase:
    """A native root as a step parent. Its id index is one pass over identities (no item is
    revalidated); the owner's original H1 transitions walk the whole book anyway (P4 debt)."""
    book = _live_book(root)
    return _book_base(root, book)


def _book_base(root: _Root, book: _Book) -> StepBase:
    return StepBase(
        root.head,
        book.revision,
        book.states,
        book.ledger,
        root.receipts,
        root.contexts,
        ledger_index(book.ledger),
    )


def _appended[T](before: tuple[T, ...], after: tuple[T, ...]) -> tuple[T, ...]:
    size = len(before)
    # C-level prefix comparison (identity first); the root shares every older element.
    if len(after) < size or after[:size] != before:
        raise InvalidCommit("financial step cannot express a changed history")
    return after[size:]


def _appended_items[K, V](before: Mapping[K, V], after: Mapping[K, V]) -> tuple[tuple[K, V], ...]:
    size = len(before)
    if len(after) < size or not before.keys() <= after.keys():
        raise InvalidCommit("financial step cannot express a changed history")
    added = tuple(islice(after.items(), size, None))
    if any(key in before for key, _ in added):
        raise InvalidCommit("financial step cannot express a changed history")
    return added


def _ledger_changes(
    before: ReservationLedger, after: ReservationLedger
) -> tuple[tuple[int, ReservationItem], ...]:
    old, new = before.items, after.items
    if after.book is not before.book or len(new) < len(old) or after.revision < before.revision:
        raise InvalidCommit("financial H1 step cannot be expressed")
    # Identity scan at C level; only items the root actually replaced are compared/encoded.
    flagged = compress(range(len(old)), map(is_not, old, new))
    changed = [(index, new[index]) for index in flagged if new[index] != old[index]]
    changed.extend((index, new[index]) for index in range(len(old), len(new)))
    return tuple(changed)


def _stored_receipt(
    receipt: DecisionReceipt, book: _Book, step_hashes: frozenset[str]
) -> StoredReceipt:
    hashes = tuple(record.record_hash for record in receipt.records)
    if not set(hashes) <= step_hashes:
        raise InvalidCommit("financial receipt is outside its step")
    states = receipt.states_after
    ledger = receipt.ledger_after
    return StoredReceipt(
        receipt.request,
        receipt.request_content,
        receipt.before,
        receipt.after,
        receipt.answer,
        hashes,
        receipt.context,
        None if states is book.states or states == book.states else states,
        None if ledger is book.ledger or ledger == book.ledger else ledger,
        receipt.cash,
    )


def encode_step(before: _Root, after: _Root, parent: str) -> bytes:
    """The canonical step from ``before`` (published as ``parent``) to ``after``.

    The step is checked against ``before`` and must reproduce ``after`` exactly, so the
    Store's chain restores the same graph; its size and work do not depend on the history.
    """
    if not _digest_text(parent):
        raise InvalidCommit("financial step parent digest required")
    old, new = _live_book(before), _live_book(after)
    return _encode_book_step(before, after, parent, old, new)


def _encode_book_step(before: _Root, after: _Root, parent: str, old: _Book, new: _Book) -> bytes:
    records = _appended(before.records, after.records)
    receipts = _appended_items(before.receipts, after.receipts)
    contexts = _appended_items(before.contexts, after.contexts)
    holds = _appended(old.cash_holds, new.cash_holds)
    step_hashes = frozenset(_audit_record(data).record_hash for data in records)
    step = FinancialStep(
        1,
        parent,
        new.revision,
        after.head,
        None if new.states is old.states or new.states == old.states else new.states,
        new.ledger.revision,
        _ledger_changes(old.ledger, new.ledger),
        tuple((key, _stored_receipt(value, new, step_hashes)) for key, value in receipts),
        records,
    )
    body = _encode_step(step)
    prepared = _prepare_book_step(_book_base(before, old), decode_step(body))
    if (
        prepared.revision != new.revision
        or prepared.head != after.head
        or prepared.states != new.states
        or prepared.ledger != new.ledger
        or prepared.records != records
        or prepared.receipts != receipts
        or prepared.contexts != contexts
        or prepared.cash_holds != holds
    ):
        raise InvalidCommit("financial step does not reproduce its successor")
    return body
