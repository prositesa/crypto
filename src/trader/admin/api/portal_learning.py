"""Original LearningCenter read adapter; no learning/config/authority operation is exposed."""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from typing import TYPE_CHECKING

from pydantic import BaseModel, ValidationError

from trader.store.audit_db import AuditIntegrityError
from trader.store.errors import StoreError
from trader.store.migrate import MigrationError
from trader.store.repos.base import RepositoryError
from trader.store.repos.learn_adapt import AdaptStoreError
from trader.store.writer_thread import WriterClosedError
from trader_domain.admin_wire import PORTAL_VERB_SPECS, PortalRefusalCode, PortalVerb
from trader_domain.canonical_json import CanonicalJsonError, loads_strict
from trader_domain.health_wire import WireError
from trader_domain.portal_learning_wire import (
    LearningAdaptEventV2,
    LearningPageV2,
    LearningReadRefusedV2,
    LearningReadReplyV2,
    LearningReadRequestV2,
    LearningReadResponseV2,
    encode_learning_reply,
    validate_learning_response,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.learn.view import LearningCenter, LearningViewPage


def _values(record: object) -> dict[str, object]:
    if isinstance(record, BaseModel):
        return {name: getattr(record, name) for name in type(record).model_fields}
    if not is_dataclass(record) or isinstance(record, type):
        raise TypeError("the original learning read record is required")
    return {field.name: getattr(record, field.name) for field in fields(record)}


def _optional(record: object | None) -> dict[str, object] | None:
    return None if record is None else _values(record)


def _projection(page: LearningViewPage) -> LearningPageV2:
    result = _values(page)
    runs = []
    for row in page.runs:
        run = _values(row)
        run["audit"] = _values(row.audit)
        run["epoch_audit"] = _optional(row.epoch_audit)
        run["input_refs"] = tuple(
            _values(item) | {"audit": _values(item.audit)} for item in row.input_refs
        )
        run["evidence_refs"] = (
            None
            if row.evidence_refs is None
            else tuple(_values(item) for item in row.evidence_refs)
        )
        if row.epoch is not None:
            run["epoch"] = _values(row.epoch) | {"budget": _values(row.epoch.budget)}
        run["pending_actions"] = (
            None
            if row.pending_actions is None
            else tuple(_values(item) for item in row.pending_actions)
        )
        runs.append(run)
    result["runs"] = tuple(runs)
    result["adaptation_current_pointer_audit"] = _optional(page.adaptation_current_pointer_audit)
    result["adaptation_current_control_event_audit"] = _optional(
        page.adaptation_current_control_event_audit
    )
    if page.adaptation_current is not None:
        adaptation = _values(page.adaptation_current)
        raw = page.adaptation_current.event_json
        event = None
        if raw is not None:
            loads_strict(raw)
            event = LearningAdaptEventV2.model_validate_json(raw, strict=True)
        adaptation["event_json"] = event
        result["adaptation_current"] = adaptation
    return LearningPageV2.model_validate(result, strict=True)


def _refused(request: LearningReadRequestV2, code: PortalRefusalCode) -> LearningReadRefusedV2:
    return LearningReadRefusedV2(
        v=2,
        request_id=request.request_id,
        verb="refused",
        code=code,
        detail="PEER_REFUSED"
        if code is PortalRefusalCode.PEER_REFUSED
        else ("LIMIT" if code is PortalRefusalCode.LIMIT else "SOURCE_UNAVAILABLE"),
    )


class PortalLearningReadApi:
    def __init__(
        self, center: LearningCenter, *, integrity: Callable[[str], None] | None = None
    ) -> None:
        if integrity is not None and not callable(integrity):
            raise TypeError("the original integrity observer must be callable")
        self.center, self._integrity = center, integrity
        self._clock = center.repository.owner.clock

    def _within(self, admitted: int, deadline_ns: int) -> bool:
        finished = self._clock.monotonic_ns()
        return type(finished) is int and admitted <= finished < deadline_ns

    async def handle(
        self, uid: int, request: LearningReadRequestV2, *, deadline_ns: int
    ) -> LearningReadResponseV2:
        peers = PORTAL_VERB_SPECS[PortalVerb("learn.status")].peers
        if type(uid) is not int or uid not in peers:
            return _refused(request, PortalRefusalCode.PEER_REFUSED)
        admitted = self._clock.monotonic_ns()
        if (
            type(admitted) is not int
            or admitted < 0
            or type(deadline_ns) is not int
            or (not admitted < deadline_ns <= 2**63 - 1)
        ):
            return _refused(request, PortalRefusalCode.UNAVAILABLE)
        try:
            page = await self.center.page(
                deadline_ns=deadline_ns,
                after_run_id=request.query.after_run_id,
                gate_audit_highwater=request.query.gate_audit_highwater,
                limit=request.query.limit,
            )
            reply = LearningReadReplyV2(
                v=2,
                request_id=request.request_id,
                verb="learn.status",
                query=request.query,
                page=_projection(page),
            )
            validate_learning_response(request, reply)
            encode_learning_reply(reply)
        except BaseExceptionGroup as failures:
            # The original owner settles admitted work during cancellation. Its late
            # integrity failure remains grouped with that exact cancellation.
            if failures.subgroup(AuditIntegrityError) is not None and self._integrity is not None:
                try:
                    self._integrity(request.verb)
                except BaseException as observer_error:  # noqa: BLE001 -- Preserve both the original group and observer failure.
                    raise BaseExceptionGroup(
                        "learning read and integrity observer failures", [failures, observer_error]
                    ) from None
            raise
        except AuditIntegrityError:
            if self._integrity is not None:
                self._integrity(request.verb)
            return _refused(request, PortalRefusalCode.UNAVAILABLE)
        except (
            TimeoutError,
            RepositoryError,
            AdaptStoreError,
            StoreError,
            MigrationError,
            WriterClosedError,
            ValidationError,
            CanonicalJsonError,
        ):
            return _refused(request, PortalRefusalCode.UNAVAILABLE)
        except WireError:
            return _refused(request, PortalRefusalCode.LIMIT)
        return (
            reply
            if self._within(admitted, deadline_ns)
            else _refused(request, PortalRefusalCode.UNAVAILABLE)
        )


class PortalLearningDispatcher:
    def __init__(self, api: PortalLearningReadApi, *, request_wait_ns: int) -> None:
        if type(request_wait_ns) is not int or not 0 < request_wait_ns <= 2**63 - 1:
            raise ValueError("the original registered finite learning read wait is required")
        self._api = api
        self._clock = api.center.repository.owner.clock
        self._wait_ns = request_wait_ns
        self._closed = False

    def close(self) -> None:
        self._closed = True

    def _current(self) -> bool:
        return not self._closed

    async def handle_learning_v2(
        self, uid: int, request: LearningReadRequestV2
    ) -> LearningReadResponseV2:
        if not self._current():
            return _refused(request, PortalRefusalCode.UNAVAILABLE)
        admitted = self._clock.monotonic_ns()
        if type(admitted) is not int or admitted < 0:
            return _refused(request, PortalRefusalCode.UNAVAILABLE)
        deadline = admitted + self._wait_ns
        reply = await self._api.handle(uid, request, deadline_ns=deadline)
        finished = self._clock.monotonic_ns()
        if type(finished) is int and admitted <= finished < deadline and self._current():
            return reply
        return _refused(request, PortalRefusalCode.UNAVAILABLE)
