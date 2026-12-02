"""Normal known-entry Review2 intake on the SAME Core journal/manager.

Only actual owned facts/evidence can enter the atomic Writer callback. The
normal production producer is not implemented on this base; None stays HOLD.
Normalized advice never fabricates a Risk answer, original horizon or profile.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Concrete SAME Core Writer/manager composition, not substitute ownership.
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Protocol

from trader.agent.brain.management import ManagementReviewResults
from trader.plans.review import ReviewUnavailableError
from trader.positions.manager import EventKind, ManagementEvent
from trader.positions.native_journal import ManagementJournalConflictError, management_record_bytes
from trader.store.audit_db import AuditContext, AuditHead, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader.store.repos.position_management import rows_with_heads
from trader.sys.service.management_review_receipt import (
    INTAKE_ACTION,
    INTAKE_PREFIX,
    IntakeDisposition,
    IntakeHold,
    ManagementReviewIntakePosition,
    ManagementReviewIntakeReceipt,
    management_review_intake_bytes,
    management_review_intake_from_bytes,
)
from trader.sys.service.management_runtime import (
    NativeManagementReviewOutcome,
    _governing,
    _states,
    management_record_ref,
)
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.manage_review import ReviewV2Action, ReviewV2Position
from trader_domain.manage_vocab import ManageAction, ReviewDirective
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from trader.agent.brain.management import ManagementReviewDelivery
    from trader.agent.brain.runtime import BrainRuntime
    from trader.positions.manager import ExecutionAvailability, ManagementRecord
    from trader.store.connection import WriterConnection
    from trader.sys.service.brain_account_context import ContextIdentity
    from trader.sys.service.management_runtime import (
        NativeManagementJournalOwner,
        NativeManagementRuntime,
    )
    from trader_domain.brain_management import ManagementScopeV1
    from trader_domain.manage_vocab import ManageFacts


def normal_review_directive(answer: ReviewV2Position) -> ReviewDirective:
    """Adapt actual normalized V2 advice to the shared L0 rule input, no V1 parser.

    The SAME manage_merge still enforces THESIS, MFE and stop/quantity policy.
    RE_STUDY is never collapsed to HOLD; SET_TRAIL remains code-only.
    """
    if type(answer) is not ReviewV2Position:
        raise TypeError("actual normalized review.v2 position required")
    actions = {
        ReviewV2Action.HOLD: None,
        ReviewV2Action.CLOSE: ManageAction.CLOSE,
        ReviewV2Action.REDUCE: ManageAction.REDUCE,
        ReviewV2Action.TIGHTEN_STOP: ManageAction.TIGHTEN_STOP,
    }
    if answer.action not in actions:
        raise ReviewUnavailableError("actual study producer or code-only trail path required")
    return ReviewDirective(
        action=actions[answer.action],
        category=answer.reason,
        state_ver=answer.state_ver,
        stop=answer.stop_price,
        reduce_fraction=answer.reduce_fraction,
    )


def require_normal_review_governing(
    original: ManagementRecord, current: ManagementRecord, *, state_ver: int
) -> None:
    """Compare actual resolved Core origins inside the original Writer callback.

    The native caller must resolve the supplied references in actual AuditLog
    history first. A price/time/extreme alone is not governing-version drift.
    This pure check is not evidence resolution or financial send authority.
    """
    if (
        original.trade != current.trade
        or current.trade.entry.book is not RiskBook.PAPER
        or original.state.state_ver != state_ver
        or current.state.state_ver != state_ver
        or _governing(original) != _governing(current)
    ):
        raise ManagementJournalConflictError("NORMAL_REVIEW_GOVERNING_STATE_CHANGED")


@dataclass(frozen=True, slots=True)
class NormalManagementFacts:
    """One owned capture, never a request/scope DTO or freshness boolean.

    Each Core reference must resolve to an actual audited original record. The
    original source additionally resolves its opaque scope evidence INSIDE the
    Core transaction, without filesystem, market, Paper or provider I/O.
    """

    exchange_now_ns: int
    positions: tuple[tuple[str, str, ManageFacts, ExecutionAvailability], ...]


class OwnedNormalManagementFacts(Protocol):
    async def capture(self, delivery: ManagementReviewDelivery) -> NormalManagementFacts | None:
        """Capture actual current facts outside TX; join/reap owned I/O before return/raise."""
        ...

    def require_evidence(
        self,
        writer: WriterConnection,
        scope: ManagementScopeV1,
        capture: NormalManagementFacts,
        records: tuple[ManagementRecord, ...],
    ) -> None:
        """Resolve actual producer/evidence/source ownership on original DB only.

        This is an owner implementation seam, not a boolean supplied by advice.
        A production implementation is currently missing and must not be replaced
        with a no-op, queue id, timestamp comparison or fabricated source root.
        """
        ...


def held_review_receipt(
    delivery: ManagementReviewDelivery, reason: IntakeHold
) -> ManagementReviewIntakeReceipt:
    """Explicit durable-intake HOLD DATA; no management/effect refs are invented."""
    if reason is IntakeHold.NONE:
        raise ValueError("an actual HOLD reason is required")
    return ManagementReviewIntakeReceipt(
        delivery_ref=delivery.delivery_ref,
        request_id=delivery.request_id,
        request_record_hash=delivery.request_record_hash,
        dispatch_record_hash=delivery.dispatch_record_hash,
        invocation_record_hash=delivery.invocation_record_hash,
        result_record_hash=delivery.result_record_hash,
        scope=delivery.scope,
        operation_horizon=delivery.operation_horizon,
        positions=tuple(
            ManagementReviewIntakePosition(
                trade_ref=row.trade_ref,
                state_ver=row.state_ver,
                disposition=IntakeDisposition.HELD,
                hold=reason,
                before_record_ref=None,
                after_record_ref=None,
                pending_ids=(),
            )
            for row in delivery.scope.positions
        ),
    )


def _bound_receipt(
    receipt: ManagementReviewIntakeReceipt, delivery: ManagementReviewDelivery
) -> None:
    expected = held_review_receipt(delivery, IntakeHold.SOURCE_UNKNOWN)
    for name in (
        "delivery_ref",
        "request_id",
        "request_record_hash",
        "dispatch_record_hash",
        "invocation_record_hash",
        "result_record_hash",
        "scope",
        "operation_horizon",
    ):
        if getattr(receipt, name) != getattr(expected, name):
            raise AuditIntegrityError("NORMAL_REVIEW_ORIGINAL_RECEIPT_CHANGED")


def _receipt(
    writer: WriterConnection,
    core: NativeManagementJournalOwner,
    delivery: ManagementReviewDelivery,
) -> tuple[AuditHead, bytes] | None:
    found: tuple[AuditHead, bytes] | None = None
    for head, action, raw in rows_with_heads(writer, core._clock, prefix=INTAKE_PREFIX):
        if action != INTAKE_ACTION:
            raise AuditIntegrityError("NORMAL_REVIEW_INTAKE_ACTION_REFUSED")
        item = management_review_intake_from_bytes(raw)
        if item.delivery_ref != delivery.delivery_ref:
            continue
        _bound_receipt(item, delivery)
        if found is not None:
            raise AuditIntegrityError("NORMAL_REVIEW_DUPLICATE_FULL_RECEIPT")
        found = (head, raw)
    return found


class NativePaperManagementReviewIntake:
    """ONE actual financial task, whole-scope FULL, then the existing Risk/send.

    A production facts/evidence owner is REQUIRED for effects; None only records
    explicit HOLD. The Core DB observation bound is issued once per original
    intake, independently of the unchanged supplied financial operation horizon.
    """

    def __init__(
        self,
        *,
        core: NativeManagementJournalOwner,
        management: NativeManagementRuntime,
        brain: BrainRuntime,
        facts: OwnedNormalManagementFacts | None,
    ) -> None:
        if management._owner is not core:
            raise ValueError("normal intake requires the SAME Core/management owner")
        self.core, self.management, self.facts = core, management, facts
        self.results = ManagementReviewResults(brain.journal)

    async def deliver(self, delivery: ManagementReviewDelivery) -> None:
        if self.management._job is not None:
            await self.management.collect_review_intake(delivery)
            return
        # This registered DB-only bound is not an AI timeout or financial H.
        deadline = self.core._clock.monotonic_ns() + self.core._wait_ms * NS_PER_MS
        originals = tuple(row for row in self.results.pending() if row == delivery)
        if len(originals) != 1 or delivery.pack.native_document().book is not RiskBook.PAPER:
            raise ReviewUnavailableError("actual normalized PAPER original unavailable")

        async def original() -> NativeManagementReviewOutcome:
            existing = await self._read(delivery, deadline)
            if existing is not None:
                await self._recover(existing, deadline)
                return existing
            capture = None
            if self.facts is not None and delivery.operation_horizon is not None:
                capture = await self.facts.capture(delivery)
            head, tagged = await self._commit(delivery, capture, deadline)
            branch, raw = tagged[:1], tagged[1:]
            if branch not in {b"N", b"E"}:
                raise AuditIntegrityError("NORMAL_REVIEW_ORIGINAL_DB_OUTCOME_REFUSED")
            receipt = management_review_intake_from_bytes(raw)
            outcome = NativeManagementReviewOutcome(raw, management_record_ref(head))
            if branch == b"E":
                await self._recover(outcome, deadline)
            else:
                for row in receipt.positions:
                    if row.pending_ids:
                        await self.management.dispatch_prepared(
                            row.trade_ref,
                            delivery.delivery_ref,
                            row.pending_ids,
                            journal_deadline_ns=deadline,
                        )
            return outcome

        # No parallel task/map: the existing Runtime owns FULL through ALL first sends.
        await self.management._call(("review-intake", delivery, deadline), original, deadline)

    async def _recover(self, outcome: NativeManagementReviewOutcome, deadline: int) -> None:
        receipt = management_review_intake_from_bytes(outcome.receipt_document)
        for row in receipt.positions:
            if row.pending_ids:
                await self.management._manager.recover(row.trade_ref, journal_deadline_ns=deadline)

    async def _read(
        self, delivery: ManagementReviewDelivery, deadline: int
    ) -> NativeManagementReviewOutcome | None:
        def read(writer: WriterConnection) -> tuple[str, ...]:
            found = _receipt(writer, self.core, delivery)
            return (
                () if found is None else (management_record_ref(found[0]), found[1].decode("ascii"))
            )

        rows = await self.core._run(
            ("intake-read", delivery.delivery_ref, deadline), read, deadline
        )
        if not rows:
            return None
        return NativeManagementReviewOutcome(rows[1].encode("ascii"), rows[0])

    def _horizon_hold(
        self, delivery: ManagementReviewDelivery, identity: ContextIdentity | None
    ) -> IntakeHold | None:
        horizon, mono = delivery.operation_horizon, self.core._clock.monotonic_ns()
        if horizon is None or identity is None:
            return IntakeHold.ORIGINAL_HORIZON_UNKNOWN
        if (
            horizon.remaining_ns(
                monotonic_ns=mono, boot_id=identity.boot_id, time_namespace=identity.time_namespace
            )
            is not None
        ):
            return None
        if (identity.boot_id, identity.time_namespace) == (
            horizon.boot_id,
            horizon.time_namespace,
        ) and mono >= horizon.deadline_mono_ns:
            return IntakeHold.ORIGINAL_HORIZON_EXPIRED
        return IntakeHold.ORIGINAL_HORIZON_UNKNOWN

    async def _commit(
        self,
        delivery: ManagementReviewDelivery,
        capture: NormalManagementFacts | None,
        deadline: int,
    ) -> tuple[AuditHead, bytes]:
        def commit(writer: WriterConnection) -> tuple[AuditHead, bytes]:
            try:
                identity: ContextIdentity | None = self.core._measured_identity()
            except (OSError, RuntimeError, ValueError):
                identity = None
            require_full(writer)
            with writer.transaction():
                prior = _receipt(writer, self.core, delivery)
                if prior is not None:
                    return prior[0], b"E" + prior[1]
                reason = self._horizon_hold(delivery, identity)
                prepared: list[
                    tuple[AuditHead, ManagementRecord, ManagementRecord, tuple[str, ...]]
                ] = []
                if reason is None:
                    try:
                        prepared, reason = self._prepared(writer, delivery, capture)
                    except ManagementJournalConflictError:
                        reason = IntakeHold.STATE_CHANGED
                    except ReviewUnavailableError:
                        reason = IntakeHold.EVIDENCE_UNKNOWN
                if reason is None:
                    reason = self._horizon_hold(delivery, identity)
                if reason is not None:
                    receipt = held_review_receipt(delivery, reason)
                else:
                    rows: list[ManagementReviewIntakePosition] = []
                    for old_head, old, updated, ids in prepared:
                        head = self.core._append_state(
                            writer,
                            old.revision,
                            management_record_bytes(replace(updated, revision=old.revision + 1)),
                        )
                        rows.append(
                            ManagementReviewIntakePosition(
                                trade_ref=old.trade.trade_ref,
                                state_ver=old.state.state_ver,
                                disposition=IntakeDisposition.COMMITTED,
                                hold=IntakeHold.NONE,
                                before_record_ref=management_record_ref(old_head),
                                after_record_ref=management_record_ref(head),
                                pending_ids=ids,
                            )
                        )
                    receipt = held_review_receipt(delivery, IntakeHold.NO_ANSWER)
                    answers = {row.trade_ref: row for row in rows}
                    receipt = ManagementReviewIntakeReceipt.model_validate(
                        {
                            **receipt.model_dump(mode="python"),
                            "positions": tuple(
                                answers.get(row.trade_ref, row) for row in receipt.positions
                            ),
                        },
                        strict=True,
                    )
                if reason is None and self._horizon_hold(delivery, identity) is not None:
                    # Expiry while preparing/appending cannot publish partial
                    # state. Roll back this SAME FULL; the durable P9 result
                    # remains available for an explicit original-bound HOLD.
                    raise ReviewUnavailableError("original horizon elapsed inside intake FULL")
                raw = management_review_intake_bytes(receipt)
                head = AuditLog(writer, self.core._clock).append_pending(
                    INTAKE_ACTION,
                    loads_strict(raw),
                    AuditContext("SYSTEM", "execution.position-management", RiskBook.PAPER),
                    input_ref=delivery.delivery_ref,
                )
                return head, b"N" + raw

        # The SAME Runtime._invoke owns this callback and joins the actual
        # original Core task/result on cancellation, timeout or physical error.
        return await self.core._run(("intake-full", delivery, deadline), commit, deadline)

    def _prepared(
        self,
        writer: WriterConnection,
        delivery: ManagementReviewDelivery,
        capture: NormalManagementFacts | None,
    ) -> tuple[
        list[tuple[AuditHead, ManagementRecord, ManagementRecord, tuple[str, ...]]],
        IntakeHold | None,
    ]:
        if capture is None or self.facts is None:
            return [], IntakeHold.SOURCE_UNKNOWN
        answer = delivery.answer
        if answer is None or not answer.positions:
            return [], IntakeHold.NO_ANSWER
        actions = {row.action for row in answer.positions}
        unavailable = {
            ReviewV2Action.RE_STUDY: IntakeHold.STUDY_PRODUCER_UNKNOWN,
            ReviewV2Action.SET_TRAIL: IntakeHold.ACTION_REFUSED,
        }
        unsupported = next(
            (hold for action, hold in unavailable.items() if action in actions), None
        )
        if unsupported is not None:
            return [], unsupported
        states = _states(writer, self.core._clock)
        originals = {management_record_ref(head): (head, record) for head, _raw, record in states}
        latest = {record.trade.trade_ref: (head, record) for head, _raw, record in states}
        versions = {row.trade_ref: row.state_ver for row in delivery.scope.positions}
        pack_positions = {row.trade_ref: row for row in delivery.pack.native_document().positions}
        if tuple(row[0] for row in capture.positions) != tuple(versions):
            raise ReviewUnavailableError("actual complete facts scope unavailable")
        current: list[ManagementRecord] = []
        for trade_ref, reference, _facts, availability in capture.positions:
            origin, actual = originals.get(reference), latest.get(trade_ref)
            if origin is None or actual is None or origin[1].trade.trade_ref != trade_ref:
                raise ReviewUnavailableError("actual Core origin unavailable")
            packed = pack_positions.get(trade_ref)
            saved = origin[1]
            if packed is None or (
                packed.state_ver,
                packed.instrument,
                packed.side,
                packed.quantity,
                packed.current_stop,
            ) != (
                saved.state.state_ver,
                saved.trade.entry.instrument_key,
                saved.trade.profile.side,
                saved.state.quantity,
                saved.state.stop,
            ):
                raise ReviewUnavailableError("actual original pack differs from its Core origin")
            require_normal_review_governing(origin[1], actual[1], state_ver=versions[trade_ref])
            if actual[1].availability is not availability or actual[1].closed:
                raise ManagementJournalConflictError("NORMAL_REVIEW_OWNER_CHANGED")
            current.append(actual[1])
        self.facts.require_evidence(writer, delivery.scope, capture, tuple(current))
        by_answer = {row.trade_ref: row for row in answer.positions}
        if answer.pack_ref != delivery.scope.pack_ref or any(
            row.trade_ref not in versions or row.state_ver != versions[row.trade_ref]
            for row in answer.positions
        ):
            raise ReviewUnavailableError("actual normalized answer scope differs")
        prepared: list[tuple[AuditHead, ManagementRecord, ManagementRecord, tuple[str, ...]]] = []
        for (trade_ref, _ref, facts, availability), record in zip(
            capture.positions, current, strict=True
        ):
            advice = by_answer.get(trade_ref)
            if advice is None:
                continue
            event = ManagementEvent(
                trade_ref=trade_ref,
                sequence=record.event_sequence + 1,
                event_ref=delivery.delivery_ref,
                kind=EventKind.REVIEW,
                expected_state_ver=versions[trade_ref],
                facts=facts,
                availability=availability,
                review=normal_review_directive(advice),
            )
            updated, ids = self.management._manager.prepared_event(
                record,
                event,
                now_ns=capture.exchange_now_ns,
                operation_horizon=delivery.operation_horizon,
            )
            prepared.append((latest[trade_ref][0], record, updated, ids))
        return prepared, None
