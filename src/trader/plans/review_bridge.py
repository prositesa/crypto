"""OP17 L0 review bridge: a ReviewV1 reply becomes a bound ``ReviewReply``; a journalled
``ReviewDelivery`` reaches an injected apply port.

* ``review_index_of`` builds the ``manage_review.ReviewPackIndex`` of one review batch: per open
  position the ``state_ver``, side and stop in force captured in the batch snapshot.
* ``reply_of`` reads the provider's ReviewV1 bytes with the strict L0 parser and validator
  (``manage_review.review_v1_of_bytes`` and ``validate_review``). Any refusal (STALE_PACK,
  UNKNOWN_TRADE, WIDENING, CODE_ONLY or a schema fault) is NO answer: ``None``, which the queue
  treats as HOLD while the code exits keep running. A pack index that belongs to another pack
  than the prepared request is a wiring fault and raises.
* ``ReviewApplySink`` implements ``review.ReviewSink``: it rechecks the delivery reference, the
  current position version and the deadline at intake, then hands the ``ReviewedPosition`` and
  its immutable prepared deadline to the injected ``ReviewApplyPort``. That owner must check the
  current version and deadline at its actual durable admission and record ``delivery_ref`` with
  the effect. One owned task per delivery coalesces concurrent redeliveries without holding a
  lock across port I/O. Cancellation drains that task before returning. The production service
  adapter to the existing management merge remains to be implemented and qualified.

AR-P-10: this module imports only ``trader.plans`` and L0 ``trader_domain``; it never imports
``trader.positions``. It grants no trading authority: a passed reply is only a directive that the
merge may still refuse. Plan: ``.cache/p10-design/PLAN.md`` OP17, OP15 PM-8, mutations M10-41
(a widening accepted) and M10-42 (an old pack applied).
"""

import asyncio
from copy import deepcopy
from dataclasses import replace
from enum import StrEnum
from typing import Protocol

from trader.plans.review import (
    PreparedReview,
    ReviewBatch,
    ReviewClock,
    ReviewDelivery,
    ReviewedPosition,
    ReviewPosition,
    ReviewReply,
)
from trader_domain import manage_review
from trader_domain.canonical_json import content_id
from trader_domain.manage_review import (
    PackedPosition,
    ReviewAnswer,
    ReviewPackIndex,
    ReviewRefusal,
    ReviewV1,
    ValidatedReview,
)
from trader_domain.risk_intent import RiskBook

DELIVERY_PREFIX = "rvd_"
"""The ``content_id`` prefix ``ReviewDue`` gives a delivery (``review.ReviewDue._finish``)."""


class ReviewIntake(StrEnum):
    """What the sink did with one delivery."""

    APPLIED = "APPLIED"
    """Handed to the apply port, which recorded it with its effect."""
    DUPLICATE = "DUPLICATE"
    """The port already recorded this delivery_ref: no second effect."""
    UNBOUND_REF = "UNBOUND_REF"
    """The delivery_ref is not the reference of this batch, trade and version."""
    STALE_VERSION = "STALE_VERSION"
    """The position is closed, unknown or at another state version now."""
    LATE = "LATE"
    """The exchange clock reached the prepared deadline."""


class ReviewApplyPort(Protocol):
    """The Core owner of the reviewed positions; the production adapter is still owed.

    Every read and apply receives the same original ``deadline_ns`` and must use it to bound
    its actual I/O, including owned cancellation/retirement. It must finish that cleanup before
    returning or raising, and must never renew the deadline. An expired read raises TimeoutError;
    the sink maps it to LATE only when the original corrected deadline has actually arrived.
    Other failures remain visible. The production adapter must prove this bounded lifetime;
    sink post-await checks alone do not bound a stalled read.

    ``apply`` is the atomic admission authority: immediately before the durable effect it checks
    that deadline, current position version and durable idempotency. A preliminary sink check
    replaces none of these.
    """

    async def current_state_ver(
        self, book: RiskBook, trade_ref: str, *, deadline_ns: int
    ) -> int | None:
        """The current state version of an open owned trade; ``None`` when closed or unknown."""
        ...

    async def applied(self, delivery_ref: str, *, deadline_ns: int) -> bool:
        """True when the durable journal already holds this delivery's effect."""
        ...

    async def apply(
        self,
        delivery_ref: str,
        book: RiskBook,
        answer: ReviewedPosition,
        *,
        deadline_ns: int,
    ) -> ReviewIntake:
        """Atomically admit through the existing merge and record the reference with its effect.

        Return APPLIED only for that commit; DUPLICATE for an already committed reference, or
        STALE_VERSION/LATE without an effect. Never refresh the supplied prepared deadline.
        """
        ...


def _packed(position: ReviewPosition) -> PackedPosition:
    return PackedPosition(position.state.state_ver, position.profile.side, position.state.stop)


def review_index_of(batch: ReviewBatch, pack_ref: str) -> ReviewPackIndex:
    """The pack index of ``batch``: one packed row per captured open position.

    Raises:
        TypeError: ``batch`` is not a native ReviewBatch.
        ValueError: a malformed pack or trade reference (``ReviewPackIndex``).
    """
    if type(batch) is not ReviewBatch:
        raise TypeError("native ReviewBatch required")
    return ReviewPackIndex(pack_ref, {p.trade_ref: _packed(p) for p in batch.positions})


def _same_pack(prepared: PreparedReview, index: ReviewPackIndex) -> bool:
    return prepared.pack_ref == index.pack_ref


def _parsed(data: bytes) -> ReviewV1 | ReviewRefusal:
    return manage_review.review_v1_of_bytes(data)


def _validated(reply: ReviewV1, index: ReviewPackIndex) -> ValidatedReview | ReviewRefusal:
    return manage_review.validate_review(reply, index)


def _reviewed(answer: ReviewAnswer) -> ReviewedPosition:
    return ReviewedPosition(
        trade_ref=answer.trade_ref,
        state_ver=answer.directive.state_ver,
        directive=answer.directive,
    )


def reply_of(prepared: PreparedReview, index: ReviewPackIndex, data: bytes) -> ReviewReply | None:
    """The bound reply ``data`` gives for ``prepared``, or ``None`` (no answer: HOLD).

    Raises:
        TypeError: non-native prepared, index or bytes.
        ValueError: ``index`` belongs to another pack than ``prepared``.
    """
    if type(prepared) is not PreparedReview or type(index) is not ReviewPackIndex:
        raise TypeError("native PreparedReview and ReviewPackIndex required")
    if type(data) is not bytes:
        raise TypeError("the provider reply must be bytes")
    if not _same_pack(prepared, index):
        raise ValueError("the pack index does not belong to this prepared review")
    parsed = _parsed(data)
    if isinstance(parsed, ReviewRefusal):
        return None
    validated = _validated(parsed, index)
    if isinstance(validated, ReviewRefusal):
        return None
    return ReviewReply(
        prepared=replace(prepared), answers=tuple(_reviewed(a) for a in validated.answers)
    )


def _delivery_ref_of(delivery: ReviewDelivery) -> str:
    return content_id(
        DELIVERY_PREFIX,
        {
            "batch": delivery.prepared.batch_ref,
            "trade": delivery.answer.trade_ref,
            "state_ver": delivery.answer.state_ver,
        },
    )


def _same_version(current: int | None, answer: ReviewedPosition) -> bool:
    return current is not None and current == answer.state_ver


def _in_time(now: int, prepared: PreparedReview) -> bool:
    if prepared.deadline_ns is None:
        raise ValueError("V2 intake requires the original native management owner")
    return now < prepared.deadline_ns


def _checked(delivery: ReviewDelivery) -> ReviewDelivery:
    if (
        type(delivery) is not ReviewDelivery
        or type(delivery.book) is not RiskBook
        or type(delivery.prepared) is not PreparedReview
        or type(delivery.answer) is not ReviewedPosition
        or type(delivery.delivery_ref) is not str
    ):
        raise TypeError("native ReviewDelivery required")
    return deepcopy(delivery)


class ReviewApplySink:
    """``review.ReviewSink`` over an apply port; one owned task per delivery reference."""

    def __init__(self, *, clock: ReviewClock, port: ReviewApplyPort) -> None:
        self._clock = clock
        self._port = port
        self._pending: dict[str, asyncio.Task[ReviewIntake]] = {}

    async def _already(self, delivery_ref: str, *, deadline_ns: int) -> bool:
        seen = await self._port.applied(delivery_ref, deadline_ns=deadline_ns)
        if type(seen) is not bool:
            raise TypeError("the apply port must answer a native bool")
        return seen

    def _now(self) -> int:
        now = self._clock.corrected_utc_ns()
        if type(now) is not int or now < 0:
            raise ValueError("native nonnegative exchange time required")
        return now

    async def intake(self, delivery: ReviewDelivery) -> ReviewIntake:
        """Join this delivery's owned operation; unrelated deliveries remain independent."""
        delivery = _checked(delivery)
        reference = delivery.delivery_ref
        if reference != _delivery_ref_of(delivery):
            return ReviewIntake.UNBOUND_REF
        task = self._pending.get(reference)
        joined = task is not None
        if task is None:
            # Registration completes before the operation can run or invoke a reentrant port.
            task = asyncio.get_running_loop().create_task(self._apply(delivery), eager_start=False)
            self._pending[reference] = task
        if task is asyncio.current_task():
            raise RuntimeError("a review apply task cannot await its own delivery")
        outcome = await self._collect(reference, task)
        return ReviewIntake.DUPLICATE if joined and outcome is ReviewIntake.APPLIED else outcome

    async def _collect(self, reference: str, task: asyncio.Task[ReviewIntake]) -> ReviewIntake:
        """Finish the actual operation before propagating caller cancellation; expose errors."""
        cancelled: asyncio.CancelledError | None = None
        try:
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError as error:
                    if task.cancelled():
                        raise
                    cancelled = error
            outcome = task.result()
        finally:
            if task.done() and self._pending.get(reference) is task:
                del self._pending[reference]
        if cancelled is not None:
            raise cancelled
        return outcome

    async def _apply(self, delivery: ReviewDelivery) -> ReviewIntake:
        deadline_ns = delivery.prepared.deadline_ns
        if deadline_ns is None:
            raise ValueError("V2 intake requires the original native management owner")
        if not _in_time(self._now(), delivery.prepared):
            return ReviewIntake.LATE
        try:
            if await self._already(delivery.delivery_ref, deadline_ns=deadline_ns):
                return ReviewIntake.DUPLICATE
            current = await self._port.current_state_ver(
                delivery.book, delivery.answer.trade_ref, deadline_ns=deadline_ns
            )
        except TimeoutError:
            if not _in_time(self._now(), delivery.prepared):
                return ReviewIntake.LATE
            raise
        if current is not None and type(current) is not int:
            raise TypeError("the apply port must answer a native version")
        # Read the clock after the await above. The owner rechecks at its actual commit.
        if not _in_time(self._now(), delivery.prepared):
            return ReviewIntake.LATE
        if not _same_version(current, delivery.answer):
            return ReviewIntake.STALE_VERSION
        outcome = await self._port.apply(
            delivery.delivery_ref,
            delivery.book,
            deepcopy(delivery.answer),
            deadline_ns=deadline_ns,
        )
        if type(outcome) is not ReviewIntake or outcome not in {
            ReviewIntake.APPLIED,
            ReviewIntake.DUPLICATE,
            ReviewIntake.STALE_VERSION,
            ReviewIntake.LATE,
        }:
            raise TypeError("the apply port must answer its typed admission outcome")
        return outcome

    async def deliver(self, delivery: ReviewDelivery) -> None:
        """``ReviewSink.deliver``: returning acknowledges intake, not venue execution."""
        await self.intake(delivery)
