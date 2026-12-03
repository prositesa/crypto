"""Injected original promotion catalogue READ; no issuer, Store or permission grant."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import ValidationError

from trader.store.audit_db import AuditIntegrityError
from trader_domain.admin_wire import (
    PORTAL_VERB_SPECS,
    PortalConfirmation,
    PortalRefusalCode,
    PortalVerb,
)
from trader_domain.health_wire import WireError
from trader_domain.portal_promotion_wire import (
    PromotionReadRefusedV2,
    PromotionReadRequestV2,
    PromotionReadResponseV2,
    promotion_cursor_bytes,
    promotion_reply_from_bytes,
    promotion_source_byte_budget,
    validate_promotion_response,
)
from trader_domain.promotion_catalogue_port import (
    CatalogueBudgetError,
    CatalogueCursorError,
    CatalogueUnavailableError,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.clock import Clock
    from trader_domain.promotion_catalogue_port import PromotionCatalogueReadPort

type _Detail = Literal["SOURCE_UNAVAILABLE", "CURSOR_CHANGED", "LIMIT", "PEER_REFUSED"]


def _refused(request: PromotionReadRequestV2, detail: _Detail) -> PromotionReadRefusedV2:
    return PromotionReadRefusedV2(
        v=2,
        request_id=request.request_id,
        verb="refused",
        request_verb="promotion.catalogue",
        code={
            "SOURCE_UNAVAILABLE": PortalRefusalCode.UNAVAILABLE,
            "CURSOR_CHANGED": PortalRefusalCode.UNAVAILABLE,
            "LIMIT": PortalRefusalCode.LIMIT,
            "PEER_REFUSED": PortalRefusalCode.PEER_REFUSED,
        }[detail],
        detail=detail,
    )


def _projection(
    request: PromotionReadRequestV2, native_page: bytes, max_native: int
) -> PromotionReadResponseV2:
    if type(native_page) is not bytes:
        return _refused(request, "SOURCE_UNAVAILABLE")
    if len(native_page) > max_native:
        return _refused(request, "LIMIT")
    reply = promotion_reply_from_bytes(request, native_page)
    validate_promotion_response(request, reply)
    return reply


class PortalPromotionReadApi:
    def __init__(
        self,
        port: PromotionCatalogueReadPort | None,
        *,
        clock: Clock,
        integrity: Callable[[str], None] | None = None,
    ) -> None:
        """The owner supplies its original port and the SAME Core Clock."""
        if integrity is not None and not callable(integrity):
            raise TypeError("the original integrity observer must be callable")
        self._port, self._clock, self._integrity = port, clock, integrity

    @property
    def clock(self) -> Clock:
        """The original Core Clock supplied by the native composition owner."""
        return self._clock

    def _within(self, admitted: int, deadline_ns: int) -> bool:
        finished = self._clock.monotonic_ns()
        return type(finished) is int and admitted <= finished < deadline_ns

    async def handle(
        self, uid: int, request: PromotionReadRequestV2, *, deadline_ns: int
    ) -> PromotionReadResponseV2:
        try:
            spec = PORTAL_VERB_SPECS[PortalVerb("promotion.catalogue")]
        except (ValueError, KeyError):
            # No shared registration exists yet: this leaf grants no permission.
            return _refused(request, "SOURCE_UNAVAILABLE")
        if spec.kind != "read" or spec.confirmation is not PortalConfirmation.NONE:
            return _refused(request, "SOURCE_UNAVAILABLE")
        if type(uid) is not int or uid not in spec.peers:
            return _refused(request, "PEER_REFUSED")
        return await self._read(request, deadline_ns=deadline_ns)

    def _observe(self, failure: BaseException, verb: str) -> None:
        if self._integrity is None:
            return
        try:
            self._integrity(verb)
        except BaseException as observer_error:  # noqa: BLE001 -- Preserve both original failures.
            raise BaseExceptionGroup(
                "promotion read and integrity observer failures", [failure, observer_error]
            ) from None

    async def _read(
        self, request: PromotionReadRequestV2, *, deadline_ns: int
    ) -> PromotionReadResponseV2:
        """Internal projection only; peer admission belongs to handle and the owner."""
        admitted = self._clock.monotonic_ns()
        if (
            self._port is None
            or type(admitted) is not int
            or admitted < 0
            or type(deadline_ns) is not int
            or not admitted < deadline_ns
        ):
            return _refused(request, "SOURCE_UNAVAILABLE")
        max_native = promotion_source_byte_budget(request)
        if max_native <= 0:
            return _refused(request, "LIMIT")
        try:
            native_page = await self._port.read_catalogue(
                cursor=promotion_cursor_bytes(request.query),
                limit=request.query.limit,
                max_bytes=max_native,
                deadline_ns=deadline_ns,
            )
            if not self._within(admitted, deadline_ns):
                return _refused(request, "SOURCE_UNAVAILABLE")
            reply = _projection(request, native_page, max_native)
        except BaseExceptionGroup as failures:
            if failures.subgroup(AuditIntegrityError) is not None:
                self._observe(failures, request.verb)
            raise
        except AuditIntegrityError as failure:
            self._observe(failure, request.verb)
            raise
        except CatalogueCursorError:
            reply = _refused(request, "CURSOR_CHANGED")
        except CatalogueBudgetError:
            reply = _refused(request, "LIMIT")
        except CatalogueUnavailableError:
            reply = _refused(request, "SOURCE_UNAVAILABLE")
        except (ValidationError, WireError):
            reply = _refused(request, "SOURCE_UNAVAILABLE")
        return (
            reply
            if self._within(admitted, deadline_ns)
            else _refused(request, "SOURCE_UNAVAILABLE")
        )


class PortalPromotionDispatcher:
    """One original-clock read horizon; closure cannot republish an old result."""

    def __init__(self, api: PortalPromotionReadApi, *, request_wait_ns: int) -> None:
        if type(request_wait_ns) is not int or request_wait_ns <= 0:
            raise ValueError("the original registered finite promotion read wait is required")
        self._api, self._clock = api, api.clock
        self._wait_ns = request_wait_ns
        self._closed = False

    def close(self) -> None:
        self._closed = True

    async def handle_promotion_v2(
        self, uid: int, request: PromotionReadRequestV2
    ) -> PromotionReadResponseV2:
        if self._closed:
            return _refused(request, "SOURCE_UNAVAILABLE")
        admitted = self._clock.monotonic_ns()
        if type(admitted) is not int or admitted < 0:
            return _refused(request, "SOURCE_UNAVAILABLE")
        deadline = admitted + self._wait_ns
        reply = await self._api.handle(uid, request, deadline_ns=deadline)
        finished = self._clock.monotonic_ns()
        if type(finished) is int and admitted <= finished < deadline and not self._closed:
            return reply
        return _refused(request, "SOURCE_UNAVAILABLE")
