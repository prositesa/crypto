"""One retained Core mail submission over the original authenticated frame link.

The injected opener owns peer, purpose and resource admission. This consumer
opens no socket and imports no SafeBox implementation. SafeBox MailSend/Outbox
remain the sole per-template schema and queue owners. A queue acknowledgement
is not SMTP delivery, and an indeterminate submission is never retried here.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from trader.adapters.base.sbox_verbs import (
    FRAME_CAP_BYTES,
    _close_observed_link,
    _outer,
    _payload_of,
)
from trader_domain.canonical_json import CanonicalJsonError

if TYPE_CHECKING:
    from trader.adapters.base.sbox_verbs import FrameLink, LinkOpener
    from trader_domain.clock import Clock

MAIL_VERB: Final = "mail.send"
_NS_PER_S: Final = 1_000_000_000


class MailRequestError(ValueError):
    """A local admission/shape refusal; the request body is never echoed."""


class MailBusyError(RuntimeError):
    """The prior exact operation must be collected before admitting another."""


class MailState(StrEnum):
    QUEUED = "QUEUED"
    REFUSED = "REFUSED"
    UNAVAILABLE = "UNAVAILABLE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class MailResult:
    """Queue fact only. UNKNOWN must not trigger an automatic resubmission."""

    state: MailState
    queued_id: int | None = None

    def __post_init__(self) -> None:
        if (
            type(self.state) is not MailState
            or (
                self.state is MailState.QUEUED
                and (type(self.queued_id) is not int or self.queued_id <= 0)
            )
            or (self.state is not MailState.QUEUED and self.queued_id is not None)
        ):
            raise MailRequestError("MAIL_RESULT_REFUSED")


class MailSubmissionError(RuntimeError):
    """The result is retained even when transport or physical cleanup failed.

    The original failure, or both original failures in a BaseExceptionGroup,
    remains the cause. Neither body nor remote error text enters this message.
    """

    def __init__(self, result: MailResult) -> None:
        self.result = result
        super().__init__("MAIL_SUBMISSION_FAILED")


def _captured(body: bytes) -> bytes:
    if type(body) is not bytes or not 0 < len(body) <= FRAME_CAP_BYTES:
        raise MailRequestError("MAIL_REQUEST_REFUSED")
    payload = _payload_of(body, MAIL_VERB)
    if (
        payload is None
        or set(payload) != {"template_id", "fields"}
        or type(payload["template_id"]) is not str
        or not payload["template_id"]
        or type(payload["fields"]) is not dict
    ):
        raise MailRequestError("MAIL_REQUEST_REFUSED")
    # Native SafeBox owns the exact template fields and the recipient identity.
    # No mirror of its template grammar, address or SMTP configuration lives here.
    return body


def mail_request_body(template_id: str, fields: Mapping[str, object]) -> bytes:
    """Capture the existing generic v1 request before any asynchronous work."""
    if type(template_id) is not str or not isinstance(fields, Mapping):
        raise MailRequestError("MAIL_REQUEST_REFUSED")
    try:
        body = _outer(MAIL_VERB, {"template_id": template_id, "fields": dict(fields)})
    except (CanonicalJsonError, ValueError, TypeError, RecursionError):
        raise MailRequestError("MAIL_REQUEST_REFUSED") from None
    return _captured(body)


def _answer(body: bytes) -> MailResult:
    if type(body) is not bytes or not 0 < len(body) <= FRAME_CAP_BYTES:
        raise MailRequestError("MAIL_ANSWER_REFUSED")
    payload = _payload_of(body, MAIL_VERB)
    if payload is not None:
        if set(payload) == {"queued"}:
            value = payload["queued"]
            if type(value) is int and value > 0:
                return MailResult(MailState.QUEUED, value)
        elif set(payload) == {"refused"} and payload["refused"] == "MAIL.SCHEMA":
            return MailResult(MailState.REFUSED)
    raise MailRequestError("MAIL_ANSWER_REFUSED")


@dataclass(slots=True)
class _Operation:
    body: bytes = field(repr=False)
    deadline_ns: int
    result: MailResult | None = None
    delivery_possible: bool = False
    cleanup_failed: bool = False
    task: asyncio.Task[MailResult] | None = field(default=None, repr=False)


def _observe(task: asyncio.Task[MailResult]) -> None:
    if not task.cancelled():
        task.exception()


class NativeMailClient:
    """One original link per request; one retained operation per service owner.

    Observer cancellation retains the same task and its original deadline.
    collect/close observes that operation; it cannot donate a prior ACK to a
    subsequent submission. A failed close remains visible debt and blocks
    admission. The composition owner retires the borrowed opener separately.
    """

    def __init__(self, opener: LinkOpener | None, clock: Clock) -> None:
        self._opener, self._clock = opener, clock
        self._operation: _Operation | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._closed = False

    def _same_loop(self) -> None:
        loop = asyncio.get_running_loop()
        if self._loop is None:
            self._loop = loop
        elif self._loop is not loop:
            raise MailRequestError("MAIL_OWNER_LOOP_CHANGED")

    def _seconds(self, deadline_ns: int) -> float:
        now = self._clock.monotonic_ns()
        if type(deadline_ns) is not int or type(now) is not int or now < 0:
            raise MailRequestError("MAIL_DEADLINE_REFUSED")
        if now >= deadline_ns:
            raise TimeoutError("MAIL_DEADLINE_EXPIRED")
        return (deadline_ns - now) / _NS_PER_S

    @property
    def pending_result(self) -> MailResult | None:
        """Only this retained operation's observation; never delivery or readiness."""
        operation = self._operation
        if operation is None:
            return None
        if operation.result is not None:
            return operation.result
        return MailResult(MailState.UNKNOWN) if operation.delivery_possible else None

    @property
    def release_ready(self) -> bool:
        """This client's task/link retired; the borrowed opener is not covered."""
        return self._closed and self._operation is None

    async def submit(self, body: bytes, *, deadline_ns: int) -> MailResult:
        self._same_loop()
        if self._closed:
            raise MailRequestError("MAIL_OWNER_CLOSED")
        if self._operation is not None:
            raise MailBusyError("MAIL_COMPLETION_UNCOLLECTED")
        captured = _captured(body)
        self._seconds(deadline_ns)
        operation = _Operation(captured, deadline_ns)
        self._operation = operation
        operation.task = asyncio.create_task(self._exchange(operation))
        operation.task.add_done_callback(_observe)
        return await self.collect()

    async def collect(self) -> MailResult:
        self._same_loop()
        operation = self._operation
        if operation is None or operation.task is None:
            raise MailRequestError("MAIL_NO_RETAINED_OPERATION")
        try:
            result = await asyncio.shield(operation.task)
        except asyncio.CancelledError:
            # Even a completed ACK stays retained when its observer was cancelled.
            raise
        except BaseException:
            if not operation.cleanup_failed and self._operation is operation:
                self._operation = None
            raise
        else:
            if self._operation is operation:
                self._operation = None
            return result

    def revoke(self) -> None:
        """Synchronously close admission while retaining the exact in-flight result."""
        self._closed = True

    async def close(self) -> MailResult | None:
        self._same_loop()
        self.revoke()
        return None if self._operation is None else await self.collect()

    async def _exchange(self, operation: _Operation) -> MailResult:
        if self._opener is None:
            operation.result = MailResult(MailState.UNAVAILABLE)
            return operation.result
        link: FrameLink | None = None
        primary: BaseException | None = None
        cleanup: BaseException | None = None
        try:
            async with asyncio.timeout(self._seconds(operation.deadline_ns)):
                link = await self._opener.open(deadline_ns=operation.deadline_ns)
                self._seconds(operation.deadline_ns)
                # send may partially write before raising: mark before its first await.
                operation.delivery_possible = True
                await link.send(operation.body)
                self._seconds(operation.deadline_ns)
                answer = await link.receive()
                # A received valid queue ACK remains a fact if the clock crosses H;
                # it grants no new work, deadline, SMTP delivery or authority.
                operation.result = _answer(answer)
        except BaseException as failure:  # noqa: BLE001 -- Preserve original failure after the owned link retires.
            primary = failure
        finally:
            if link is not None:
                try:
                    # Original close owner retains cleanup through cancellation.
                    await _close_observed_link(link)
                except BaseException as failure:  # noqa: BLE001 -- Do not discard an ACK or a prior transport failure.
                    operation.cleanup_failed = True
                    cleanup = failure
        if operation.result is None:
            operation.result = MailResult(
                MailState.UNKNOWN if operation.delivery_possible else MailState.UNAVAILABLE
            )
        if primary is not None or cleanup is not None:
            combined = (
                BaseExceptionGroup("mail operation and close failures", [primary, cleanup])
                if primary is not None and cleanup is not None
                else primary
                if primary is not None
                else cleanup
            )
            raise MailSubmissionError(operation.result) from combined
        return operation.result
