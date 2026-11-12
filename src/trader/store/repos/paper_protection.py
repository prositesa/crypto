"""Verified PAPER protection origins from the original committed Writer.

These records are DATA, never a send capability or an acknowledgement of an
effect.  The Source issues and retains the actor only after this read returns.
No Core/Recon database or caller-provided fill/stop is used here.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Same-package original PAPER replay, on its owned Writer.
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
from heapq import heappop, heappush
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.risk.native_paper import (
    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION as _ACCESS_TOKEN,
)
from trader.risk.native_paper import (
    _require_native_paper_system_execution as _access_require,
)
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import _NATIVE_STORE_HEALTH_CONNECTION
from trader.store.repos.base import RepositoryConflictError, outbox_pending
from trader.store.repos.paper_risk import (
    PAPER_RISK_EVENT_KIND,
    PaperRiskEvent,
    _native_primary_observed_origin,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchPurpose, Ownership
from trader_domain.exec_journal import DispatchRecord, note_payload
from trader_domain.exec_machine import (
    EffectKind,
    LocalAction,
    LocalEvidence,
    OrderEvidence,
    OrderRecord,
    TradeRecord,
)
from trader_domain.exec_plan import PlanFacts
from trader_domain.paper_financial import encode_financial
from trader_domain.paper_ports import encode_transition
from trader_domain.paper_protection import protection_journal_data
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import NEW_TRADE, RiskBook
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import CancelRequest, OrderRequest, VenueFill

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    from trader.store.connection import WriterConnection
    from trader.store.repos.events import OutboxEvent
    from trader.store.repos.paper import PaperRepository
    from trader.store.repos.paper_risk import PaperRiskPublication
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.paper_ports import PaperSaved

PROTECTION_CHECKPOINT_KIND = "PAPER_PROTECTION_CHECKPOINT_V1"


@dataclass(frozen=True, slots=True)
class NativePaperProtectionCensus:
    """Replay-verified checkpoint DATA, never an effect completion receipt.

    Each checkpoint cell is ``(trade_id, cover_sha256, canonical_cover_bytes)``.
    Only original Store replay authenticates its audit and predecessor chain.
    A consumer must additionally join actual Saved positions/algos and require
    both debt lists empty; a VERIFIED value alone has no closure authority.
    """

    publication_id: str
    checkpoints: tuple[tuple[str, str, bytes], ...]
    pending_primary: tuple[tuple[str, int], ...]
    unresolved_dispatches: tuple[DispatchKey, ...]


def system_origin_is_protection(origin_json: str) -> bool:
    value = loads_strict(origin_json.encode("ascii"))
    return type(value) is dict and value.get("format") == "trader.native-paper-protection-origin.v1"


def read_items[T](writer: WriterConnection, values: Iterable[T]) -> Iterator[T]:
    """Visit complete DATA under the current physical read budget, never a fresh lease."""
    writer.check_read_budget()
    for value in values:
        writer.check_read_budget()
        yield value
        writer.check_read_budget()
    writer.check_read_budget()


def ordered_keys(writer: WriterConnection, keys: Iterable[str]) -> Iterator[str]:
    """Keep exact census lexical order with checks during both heap build and drain."""
    heap: list[str] = []
    for key in read_items(writer, keys):
        heappush(heap, key)
    while heap:
        writer.check_read_budget()
        yield heappop(heap)
        writer.check_read_budget()
    writer.check_read_budget()


def read_check(
    paper: PaperRepository, writer: WriterConnection, deadline_ns: int
) -> Callable[[], None]:
    """Restriction over the actual physical Writer clock; never a read-success grant."""
    paper._verify_native_owner()
    _NATIVE_STORE_HEALTH_CONNECTION(writer)
    if type(deadline_ns) is not int or not paper.owner.audit_connection_is_owned(writer):
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_READ_DEADLINE_REQUIRED")
    clock = paper.owner.clock

    def check() -> None:
        if paper.owner.clock is not clock or clock.monotonic_ns() >= deadline_ns:
            raise RepositoryConflictError("PAPER_PROTECTION_PHYSICAL_READ_DEADLINE_EXPIRED")

    return check


def read_protection_census(
    paper: PaperRepository,
    writer: WriterConnection,
) -> NativePaperProtectionCensus:
    """Capture on the original committed Writer; FULL rechecks the entire DATA."""
    paper._verify_native_owner()
    if writer.transaction_active or not paper.owner.audit_connection_is_owned(writer):
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_COMMITTED_WRITER_REQUIRED")
    paper._sync(writer, paper._financial_scopes)
    return recheck_protection_census(paper, writer)


def recheck_protection_census(
    paper: PaperRepository,
    writer: WriterConnection,
) -> NativePaperProtectionCensus:
    """Same Writer census usable immediately before FULL, without a new reader."""
    paper._verify_native_owner()
    protection_cover_kind(paper)
    paper._home(writer)
    if not paper.owner.audit_connection_is_owned(writer):
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_WRITER_REQUIRED")
    journal, current = paper._risk, paper._risk_publication
    if journal is None or current is None:
        raise RepositoryConflictError("PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED")
    pending = tuple(
        (debt.publication_id, debt.event_ordinal)
        for debt in read_items(writer, journal.primary_effects_pending(writer, current))
        if any(
            effect.kind is EffectKind.PROTECT_FILL for effect in read_items(writer, debt.effects)
        )
    )
    states = dict(read_items(writer, current.machine.dispatch_states))
    unresolved = tuple(
        key
        for key, body in read_items(writer, current.machine.dispatches)
        if key.purpose not in {DispatchPurpose.PRIMARY, DispatchPurpose.SETTING_LEVERAGE}
        and DispatchRecord.from_body(loads_strict(body.encode("ascii"))).scope.book
        is RiskBook.PAPER
        and states.get(key) not in {"NOT_SENT", "OUTCOME"}
    )
    rows = writer.query(
        "SELECT payload_json FROM event_outbox WHERE kind=? ORDER BY seq",
        (PROTECTION_CHECKPOINT_KIND,),
    )
    covers: dict[str, tuple[str, str, bytes]] = {}
    for row in read_items(writer, rows):
        if len(row) != 1 or type(row[0]) is not str:
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_ROW_REQUIRED")
        value = loads_strict(row[0].encode("utf-8"))
        if type(value) is not dict:
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_OBJECT_REQUIRED")
        trade_id, digest, image = value["trade_id"], value["cover_sha256"], value["cover_json"]
        if any(type(part) is not str for part in (trade_id, digest, image)):
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_FIELDS_REQUIRED")
        raw = image.encode("ascii")
        prior = covers.get(trade_id)
        if (
            sha256(raw).hexdigest() != digest
            or canonical_bytes(loads_strict(raw)) != raw
            or value["previous_cover_sha256"] != (None if prior is None else prior[1])
        ):
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_CHAIN_REQUIRED")
        covers[trade_id] = (trade_id, digest, raw)
    return NativePaperProtectionCensus(
        current.event_id,
        tuple(covers[key] for key in ordered_keys(writer, covers)),
        pending,
        unresolved,
    )


@dataclass(frozen=True, slots=True)
class PaperProtectionOrigin:
    """One verified obligation and its complete native opening lineage."""

    publication_id: str
    event_ordinal: int
    current_publication_id: str
    dispatch: DispatchRecord
    order: OrderRecord
    approval: ApprovedOrderIntent
    spec: InstrumentRiskSpec
    facts: PlanFacts
    request: OrderRequest
    saved: PaperSaved
    fills: tuple[VenueFill, ...]
    first_fill_mono_ns: int
    original_boot_id: str
    trade_id: str
    plan_json: str


def protection_cover_kind(paper: PaperRepository) -> type[object]:
    """Use the already authenticated Source declaration for its original DATA kind."""
    operation = _access_require(_ACCESS_TOKEN, "_native_paper_economic_access")
    source, methods = operation(paper)
    if source is None:
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_SOURCE_REQUIRED")
    kind = methods["protection_cover_kind"](source)
    if type(kind) is not type:
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_COVER_TYPE_REQUIRED")
    return kind


def capture_protection_origin(
    paper: PaperRepository,
    writer: WriterConnection,
    publication_id: str,
    event_ordinal: int,
) -> PaperProtectionOrigin:
    """Read actual replayed debt, original plan, reservation and Saved fill ledger.

    The original repository wrapper authenticates defining code before calling
    this helper.  The callback must run before a transaction, on the same Writer
    that performed the original audited publication, never a committed reader.
    """
    paper._verify_native_owner()
    if writer.transaction_active or not paper.owner.audit_connection_is_owned(writer):
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_COMMITTED_WRITER_REQUIRED")
    if type(publication_id) is not str or type(event_ordinal) is not int or event_ordinal < 0:
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_COORDINATES_REQUIRED")
    paper._sync(writer, paper._financial_scopes)
    return _capture_protection_origin(paper, writer, publication_id, event_ordinal)


def _capture_protection_origin(  # noqa: C901, PLR0912, PLR0915 -- Replay calls only after original journal predecessors are installed.
    paper: PaperRepository,
    writer: WriterConnection,
    publication_id: str,
    event_ordinal: int,
) -> PaperProtectionOrigin:
    paper._home(writer)
    journal, current = paper._risk, paper._risk_publication
    if journal is None or current is None or journal._risk_graph is None:
        raise RepositoryConflictError("PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED")
    debts = tuple(
        debt
        for debt in read_items(writer, journal.primary_effects_pending(writer, current))
        if debt.publication_id == publication_id and debt.event_ordinal == event_ordinal
    )
    if len(debts) != 1 or not any(
        effect.kind is EffectKind.PROTECT_FILL for effect in read_items(writer, debts[0].effects)
    ):
        raise RepositoryConflictError("PAPER_PROTECTION_ACTUAL_FILL_DEBT_REQUIRED")
    event = journal._event(writer, publication_id)
    value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
    if value.plan_origin_json is None:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_OBSERVATION_REQUIRED")
    observed = _native_primary_observed_origin(
        value, loads_strict(value.plan_origin_json.encode("ascii"))
    )
    dispatch = DispatchRecord.from_body(loads_strict(observed["dispatch_json"].encode("ascii")))
    if dispatch.key != debts[0].dispatch_key or observed["event_ordinal"] != event_ordinal:
        raise AuditIntegrityError("PAPER_PROTECTION_EFFECT_COORDINATES_CHANGED")
    saved = paper._primary_observed_saved(writer, event.payload)
    if saved is None or saved.sequence != debts[0].saved_sequence:
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_SAVED_REQUIRED")
    body = dict(read_items(writer, current.machine.orders)).get(dispatch.key)
    if body is None:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_ORDER_REQUIRED")
    order = TypeAdapter(OrderRecord).validate_json(body, strict=True)
    head = journal._event(writer, current.event_id)
    rows = writer.query(
        "SELECT event_id FROM event_outbox WHERE kind=? AND seq<=? ORDER BY seq",
        (PAPER_RISK_EVENT_KIND, head.sequence),
    )
    plan: str | None = None
    first: int | None = None
    for row in read_items(writer, rows):
        if len(row) != 1 or type(row[0]) is not str:
            raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_EVENT_REQUIRED")
        prior_event = journal._event(writer, row[0])
        prior = PaperRiskEvent.from_bytes(canonical_bytes(prior_event.payload))
        if prior.dispatch_json is None or prior.plan_origin_json is None:
            continue
        previous = DispatchRecord.from_body(loads_strict(prior.dispatch_json.encode("ascii")))
        if previous.key != dispatch.key:
            continue
        document = loads_strict(prior.plan_origin_json.encode("ascii"))
        if type(document) is not dict:
            raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_PLAN_REQUIRED")
        if document.get("format") == "trader.native-plan-origin.v1":
            if plan is not None and plan != prior.plan_origin_json:
                raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_PLAN_CHANGED")
            plan = prior.plan_origin_json
        elif document.get("format") == "trader.native-paper-primary-observed.v1":
            origin = _native_primary_observed_origin(prior, document)
            if first is None and loads_strict(origin["fill_ids_json"].encode("ascii")):
                evidence = TypeAdapter(OrderEvidence).validate_json(
                    origin["evidence_json"], strict=True
                )
                first = evidence.observed_mono_ns
    if plan is None or first is None:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_PLAN_FIRST_FILL_REQUIRED")
    document = loads_strict(plan.encode("ascii"))
    if type(document) is not dict:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_PLAN_REQUIRED")
    approval = TypeAdapter(ApprovedOrderIntent).validate_json(
        document["approval_json"], strict=True
    )
    spec = TypeAdapter(InstrumentRiskSpec).validate_json(document["spec_json"], strict=True)
    facts = TypeAdapter(PlanFacts).validate_json(document["facts_json"], strict=True)
    request = TypeAdapter(OrderRequest).validate_json(document["request_json"], strict=True)
    approval.verify()
    original_intents = tuple(
        item.spec.original
        for item in read_items(writer, journal._risk_graph.ledger().items)
        if item.spec.original.intent_id == dispatch.key.intent_id
    )
    if len(original_intents) != 1 or original_intents[0].trade_ref != NEW_TRADE:
        # An ADD needs the original existing trade/checkpoint; never start a new one.
        raise RepositoryConflictError("PAPER_PROTECTION_NEW_TRADE_ORIGINAL_RESERVATION_REQUIRED")
    current_saves = tuple(
        chain.latest
        for chain in read_items(writer, paper._chains.values())
        if chain.latest.transition.scope == dispatch.scope
    )
    if len(current_saves) != 1:
        raise AuditIntegrityError("PAPER_PROTECTION_CURRENT_SAVED_REQUIRED")
    fills = tuple(
        row.fill
        for row in read_items(writer, current_saves[0].transition.fills)
        if row.fill.client_id == dispatch.client_id
    )
    if (
        dispatch.key.purpose is not DispatchPurpose.PRIMARY
        or dispatch.scope.book is not RiskBook.PAPER
        or not dispatch.tx2_boot_id
        or not fills
        or request.envelope is None
        or any(
            fill.scope != dispatch.scope
            or fill.key != dispatch.instrument
            or fill.ownership is not Ownership.OWN
            or fill.side != request.side
            for fill in read_items(writer, fills)
        )
        or len({(fill.order_id, fill.trade_id) for fill in read_items(writer, fills)}) != len(fills)
        or sum((fill.quantity for fill in read_items(writer, fills)), Decimal(0))
        != order.cumulative_quantity
    ):
        # The original obligation stays bound to its Saved; protection covers
        # the complete current fill ledger, including later partial fills.
        raise AuditIntegrityError("PAPER_PROTECTION_COMPLETE_OWN_FILL_WINDOW_REQUIRED")
    return PaperProtectionOrigin(
        publication_id,
        event_ordinal,
        current.event_id,
        dispatch,
        order,
        approval,
        spec,
        facts,
        request,
        saved,
        fills,
        first,
        dispatch.tx2_boot_id,
        "trd_" + dispatch.key.intent_id.removeprefix("ti_"),
        plan,
    )


def check_checkpoint(paper: PaperRepository, writer: WriterConnection, payload: object) -> None:
    """Replay joins the stored image to its actual original fill/plan window."""
    fields = {
        "format",
        "primary_publication_id",
        "event_ordinal",
        "source_publication_id",
        "trade_id",
        "boot_id",
        "cover_json",
        "cover_sha256",
        "previous_cover_sha256",
    }
    if (
        type(payload) is not dict
        or set(payload) != fields
        or payload["format"] != "trader.native-paper-protection-checkpoint.v1"
        or type(payload["event_ordinal"]) is not int
        or any(
            type(payload[key]) is not str
            for key in fields - {"event_ordinal", "previous_cover_sha256"}
        )
        or (
            payload["previous_cover_sha256"] is not None
            and type(payload["previous_cover_sha256"]) is not str
        )
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_CLOSED_CHECKPOINT_REQUIRED")
    origin = _capture_protection_origin(
        paper,
        writer,
        payload["primary_publication_id"],
        payload["event_ordinal"],
    )
    raw = payload["cover_json"].encode("ascii")
    image = loads_strict(raw)
    if (
        type(image) is not dict
        or canonical_bytes(image) != raw
        or sha256(raw).hexdigest() != payload["cover_sha256"]
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_CANONICAL_CHECKPOINT_REQUIRED")
    trade = TypeAdapter(TradeRecord).validate_json(canonical_bytes(image["trade"]), strict=True)
    binding = image["binding"]
    if type(binding) is not dict:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_CHECKPOINT_BINDING_REQUIRED")
    initial = TypeAdapter(TradeRecord).validate_json(canonical_bytes(binding["trade"]), strict=True)
    interval = origin.facts.protection_deadline_mono_ns - origin.facts.now_mono_ns
    expected_deadline = origin.first_fill_mono_ns + interval
    if (
        interval <= 0
        or payload["trade_id"] != origin.trade_id
        or payload["source_publication_id"] != origin.current_publication_id
        or payload["boot_id"] != origin.original_boot_id
        or trade.trade_id != origin.trade_id
        or initial.trade_id != origin.trade_id
        or trade.entry_client_ids != (origin.order.client_id,)
        or initial.entry_client_ids != trade.entry_client_ids
        or trade.first_fill_mono_ns != origin.first_fill_mono_ns
        or initial.first_fill_mono_ns != origin.first_fill_mono_ns
        or trade.protection_deadline_mono_ns != expected_deadline
        or initial.protection_deadline_mono_ns != expected_deadline
        or image["deadline_mono_ns"] != expected_deadline
        or trade.filled_quantity != origin.order.cumulative_quantity
        or trade.stop != origin.approval.stop
        or initial.stop != origin.approval.stop
        or binding["intent_id"] != origin.dispatch.key.intent_id
        or canonical_bytes(image["fills"])
        != canonical_bytes(loads_strict(TypeAdapter(tuple[VenueFill, ...]).dump_json(origin.fills)))
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_FILL_CHECKPOINT_CHANGED")


def latest_checkpoint(
    paper: PaperRepository,
    writer: WriterConnection,
    origin: PaperProtectionOrigin,
) -> tuple[str, bytes] | None:
    """Verified latest image; a stored status is not an effect ACK."""
    paper._home(writer)
    rows = writer.query(
        "SELECT event_id FROM event_outbox WHERE kind=? AND "
        "json_extract(payload_json,'$.trade_id')=? ORDER BY seq",
        (PROTECTION_CHECKPOINT_KIND, origin.trade_id),
    )
    journal = paper._risk
    if journal is None:
        raise RepositoryConflictError("PAPER_PROTECTION_NATIVE_JOURNAL_REQUIRED")
    previous = None
    result = None
    for row in read_items(writer, rows):
        if len(row) != 1 or type(row[0]) is not str:
            raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_EVENT_REQUIRED")
        event = journal._event(writer, row[0])
        payload = event.payload
        if payload.get("previous_cover_sha256") != previous:
            raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_PREDECESSOR_CHANGED")
        image, digest = payload["cover_json"], payload["cover_sha256"]
        if type(image) is not str or type(digest) is not str:
            raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_FIELDS_CHANGED")
        raw = image.encode("ascii")
        if sha256(raw).hexdigest() != digest:
            raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_DIGEST_CHANGED")
        previous = digest
        result = previous, raw
    return result


def publish_checkpoint(
    paper: PaperRepository,
    writer: WriterConnection,
    captured: object,
) -> str:
    """Actual audited FULL from the fixed Source's retained checkpoint capture."""
    from trader.store.repos.paper import _NATIVE_FLAT_PORTS_CANONICAL  # noqa: PLC0415 -- Original defining completion precedes callback lookup.

    ports = paper._native_flat_ports
    if ports is None or paper.financial is None:
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_SOURCE_REQUIRED")
    _NATIVE_FLAT_PORTS_CANONICAL(ports)
    source = paper.financial.source
    check = dict(tuple.__getitem__(ports, 3))["require_protection_checkpoint"]
    payload = check(source, captured, writer)
    deadline = dict(tuple.__getitem__(ports, 3))["protection_checkpoint_read_deadline"](
        source, captured, writer
    )
    budget = read_check(paper, writer, deadline)
    with writer.read_budget(budget):
        paper._sync(writer, paper._financial_scopes)
        check_checkpoint(paper, writer, payload)
        origin = _capture_protection_origin(
            paper, writer, payload["primary_publication_id"], payload["event_ordinal"]
        )
        previous = latest_checkpoint(paper, writer, origin)
        if payload["previous_cover_sha256"] != (None if previous is None else previous[0]):
            raise RepositoryConflictError("PAPER_PROTECTION_CHECKPOINT_CURRENT_PREDECESSOR_CHANGED")
        before = paper._fingerprint(writer)
    with writer.transaction():
        with writer.read_budget(budget):
            if check(source, captured, writer) != payload or paper._fingerprint(writer) != before:
                raise RepositoryConflictError("PAPER_PROTECTION_CHECKPOINT_CAPTURE_CHANGED")
        context = AuditContext("SYSTEM", "paper.protection.checkpoint", RiskBook.PAPER)
        audit = AuditLog(writer, paper.owner.clock).append_pending(
            PROTECTION_CHECKPOINT_KIND,
            payload,
            context,
        )
        outbox_pending(
            writer, paper.owner.clock, context, PROTECTION_CHECKPOINT_KIND, payload, audit.sequence
        )
    paper._trust = None
    with writer.read_budget(budget):
        paper._sync(writer, paper._financial_scopes)
    # Actual caller joins the original return and a subsequent physical barrier.
    digest = payload["cover_sha256"]
    if type(digest) is not str:
        raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_DIGEST_CHANGED")
    return digest


def consume_checkpoint(
    paper: PaperRepository, writer: WriterConnection, event: OutboxEvent
) -> None:
    journal = paper._risk
    if (
        journal is None
        or event.kind != PROTECTION_CHECKPOINT_KIND
        or journal._event(writer, event.event_id) != event
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_EVENT_REQUIRED")
    if AuditLog(writer, paper.owner.clock).payload(event.audit_sequence) != event.payload:
        raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_AUDIT_CHANGED")
    check_checkpoint(paper, writer, event.payload)
    trade_id = event.payload["trade_id"]
    if type(trade_id) is not str:
        raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_TRADE_REQUIRED")
    rows = writer.query(
        "SELECT payload_json FROM event_outbox WHERE kind=? AND seq<? AND "
        "json_extract(payload_json,'$.trade_id')=? ORDER BY seq DESC LIMIT 1",
        (PROTECTION_CHECKPOINT_KIND, event.sequence, trade_id),
    )
    previous = None
    if rows:
        if len(rows[0]) != 1 or type(rows[0][0]) is not str:
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_ROW_REQUIRED")
        prior = loads_strict(rows[0][0].encode("utf-8"))
        if type(prior) is not dict:
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_OBJECT_REQUIRED")
        previous = prior["cover_sha256"]
    if event.payload["previous_cover_sha256"] != previous:
        raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_PREDECESSOR_CHANGED")


def check_system_origin(paper: PaperRepository, writer: WriterConnection, text: str) -> None:
    """Every SYSTEM FULL and replay re-joins its real original PRIMARY debt."""
    data = protection_journal_data(text)
    origin = _capture_protection_origin(
        paper, writer, data.primary_publication_id, data.event_ordinal
    )
    if data.plan_json != origin.plan_json or data.boot_id != origin.original_boot_id:
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_SYSTEM_PARENT_CHANGED")
    check_checkpoint(
        paper,
        writer,
        {
            "format": "trader.native-paper-protection-checkpoint.v1",
            "primary_publication_id": origin.publication_id,
            "event_ordinal": origin.event_ordinal,
            "source_publication_id": origin.current_publication_id,
            "trade_id": origin.trade_id,
            "boot_id": origin.original_boot_id,
            "cover_json": data.cover_json,
            "cover_sha256": sha256(data.cover_json.encode("ascii")).hexdigest(),
            "previous_cover_sha256": None,
        },
    )
    if data.outcome_json is not None:
        outcome = loads_strict(data.outcome_json.encode("ascii"))
        fields = {
            "format",
            "transition_event_id",
            "transition_audit_sequence",
            "transition_sha256",
            "publication_id",
            "reply_kind",
            "reply_json",
            "observed_result_json",
        }
        if (
            type(outcome) is not dict
            or set(outcome) != fields
            or outcome["format"] != "trader.native-paper-protection-outcome.v1"
            or canonical_bytes(outcome) != data.outcome_json.encode("ascii")
            or type(outcome["transition_audit_sequence"]) is not int
            or any(type(outcome[key]) is not str for key in fields - {"transition_audit_sequence"})
        ):
            raise AuditIntegrityError("PAPER_PROTECTION_CLOSED_ACTUAL_OUTCOME_REQUIRED")
        matches = tuple(
            paper._saved_at(writer, chain, index)
            for chain in read_items(writer, paper._chains.values())
            for index, revision in enumerate(read_items(writer, chain.revisions))
            if chain.scope == data.record.scope
            and revision.event_id == outcome["transition_event_id"]
        )
        if len(matches) != 1 or paper._risk is None:
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_SAVED_ANCESTRY_REQUIRED")
        saved = matches[0]
        publication = paper._risk._event(writer, outcome["publication_id"])
        published = PaperRiskEvent.from_bytes(canonical_bytes(publication.payload))
        expected_operation = (
            "SUBMIT_ALGO"
            if data.record.key.purpose is DispatchPurpose.PROTECT_STOP
            else "CANCEL_ALGO"
            if isinstance(data.request, CancelRequest) and data.request.store.value == "ALGO"
            else "CANCEL_ORDER"
            if data.record.key.purpose in {DispatchPurpose.CLEANUP, DispatchPurpose.CANCEL_ENTRY}
            else "SUBMIT_ORDER"
        )
        if (
            saved.audit_sequence != outcome["transition_audit_sequence"]
            or sha256(encode_transition(saved.transition)).hexdigest()
            != outcome["transition_sha256"]
            or saved.transition.reply_kind != outcome["reply_kind"]
            or saved.transition.reply_json != outcome["reply_json"]
            or saved.transition.operation != expected_operation
            or saved.transition.operation_id
            != sha256(
                canonical_bytes(
                    (
                        "PAPER_DISPATCH_V1",
                        data.record.key.intent_id,
                        data.record.key.purpose.value,
                        data.record.key.attempt,
                        data.record.key.slice,
                    )
                )
            ).hexdigest()
            or published.economic_event_id != saved.event_id
            or published.economic_audit_sequence != saved.audit_sequence
        ):
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_PAIRED_FULL_CHANGED")


def validate_protection_event(value: PaperRiskEvent) -> None:
    """Closed SYSTEM journal DATA checks shared by publication and replay."""
    if value.plan_origin_json is None:
        raise ValueError("PAPER_PROTECTION_ORIGINAL_EVENT_ORIGIN_REQUIRED")
    data = protection_journal_data(value.plan_origin_json)
    if (
        value.operation != "JOURNAL"
        or value.risk_codec != "UNCHANGED"
        or value.risk_json is not None
        or value.risk_payload_sha256 is not None
        or value.risk_audit_sequences
        or value.effects
        or value.dispatch_json != canonical_bytes(data.record.body()).decode("ascii")
        or value.order_json is not None
        or value.order_previous_sha256 is not None
    ):
        raise ValueError("PAPER_PROTECTION_CANNOT_BORROW_PRIMARY_OR_RISK_CHANGE")
    evidence = (
        None
        if value.order_evidence_json is None
        else TypeAdapter(LocalEvidence).validate_json(value.order_evidence_json, strict=True)
    )
    if (
        (data.phase in {"TX1", "PROTECTION_OUTCOME"} and evidence is not None)
        or (
            data.phase == "TX2"
            and (evidence is None or evidence.action is not LocalAction.TX2_COMMITTED)
        )
        or (
            data.phase == "O2"
            and (
                evidence is None
                or evidence.action not in {LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2}
            )
        )
    ):
        raise ValueError("PAPER_PROTECTION_ORIGINAL_LOCAL_PHASE_REQUIRED")


def protection_journal_value(
    current: PaperRiskPublication,
    cut: PaperFinancialCut,
    record: DispatchRecord,
    evidence: LocalEvidence | None,
    *,
    origin_json: str,
) -> PaperRiskEvent:
    """Distinct reducing journal calculation, original publisher owns FULL."""
    data = protection_journal_data(origin_json)
    if data.record != record:
        raise RepositoryConflictError("PAPER_PROTECTION_EXACT_SYSTEM_RECORD_REQUIRED")
    old = dict(current.machine.dispatches).get(record.key)
    if dict(current.machine.orders).get(record.key) is not None or (
        evidence is not None and old is None
    ):
        raise RepositoryConflictError("PAPER_PROTECTION_CANNOT_BORROW_PRIMARY_ORDER")
    note = None if evidence is None else loads_strict(note_payload(record.key, evidence))
    if note is not None and type(note) is not dict:
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_LOCAL_NOTE_REQUIRED")
    return PaperRiskEvent(
        format="trader.paper-risk-publication.v2",
        operation="JOURNAL",
        parent_publication_id=current.event_id,
        policy_sha256=cut.policy_sha256,
        economic_event_id=current.value.economic_event_id,
        economic_audit_sequence=current.value.economic_audit_sequence,
        economic_cut_sha256=sha256(encode_financial(cut)).hexdigest(),
        risk_codec="UNCHANGED",
        risk_json=None,
        risk_payload_sha256=None,
        risk_audit_sequences=(),
        dispatch_previous_sha256=None if old is None else sha256(old.encode("ascii")).hexdigest(),
        dispatch_json=canonical_bytes(record.body()).decode("ascii"),
        effects={},
        order_previous_sha256=None,
        order_json=None,
        order_evidence_json=None
        if note is None
        else canonical_bytes(note["evidence"]).decode("ascii"),
        plan_origin_json=origin_json,
    )
