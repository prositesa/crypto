"""Injected-port component controls; no native factory, registry or HUMAN acceptance."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.unit.domain.test_portal_promotion_wire import _page, _request
from trader.admin.api.portal_promotion import PortalPromotionReadApi
from trader.store.audit_db import AuditIntegrityError
from trader_domain.admin_wire import PortalRefusalCode, PortalVerb
from trader_domain.clock import ManualClock
from trader_domain.portal_promotion_wire import (
    PromotionReadRefusedV2,
    PromotionReadReplyV2,
    promotion_cursor_bytes,
    promotion_page_bytes,
    promotion_source_byte_budget,
)
from trader_domain.promotion_catalogue_port import (
    CatalogueBudgetError,
    CatalogueCursorError,
    CatalogueUnavailableError,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.portal_promotion_wire import PromotionReadRequestV2, PromotionReadResponseV2


class ComponentPort:
    def __init__(
        self,
        *,
        payload: bytes = b"",
        failure: BaseException | None = None,
        effect: Callable[[], None] | None = None,
    ) -> None:
        self.payload, self.failure, self.effect = payload, failure, effect
        self.calls: list[tuple[bytes | None, int, int, int]] = []

    async def read_catalogue(
        self, *, cursor: bytes | None, limit: int, max_bytes: int, deadline_ns: int
    ) -> bytes:
        self.calls.append((cursor, limit, max_bytes, deadline_ns))
        if self.effect is not None:
            self.effect()
        if self.failure is not None:
            raise self.failure
        return self.payload


def _read(
    api: PortalPromotionReadApi,
    request: PromotionReadRequestV2 | None = None,
    *,
    deadline_ns: int = 100,
) -> PromotionReadResponseV2:
    # Internal projection exercises no peer grant or replacement registry.
    return asyncio.run(
        api._read(_request() if request is None else request, deadline_ns=deadline_ns)
    )


@pytest.mark.parametrize("uid", [0, 1002, 1000, 1001, 1003, -1, True])
def test_public_handler_uses_actual_registered_peers_and_missing_source_fails_closed(
    uid: int,
) -> None:
    assert PortalVerb("promotion.catalogue") is PortalVerb.PROMOTION_CATALOGUE
    api = PortalPromotionReadApi(None, clock=ManualClock(0))
    reply = asyncio.run(api.handle(uid, _request(), deadline_ns=100))
    assert isinstance(reply, PromotionReadRefusedV2)
    assert reply.detail == (
        "SOURCE_UNAVAILABLE" if type(uid) is int and uid in (0, 1002) else "PEER_REFUSED"
    )


@pytest.mark.parametrize(("admitted", "deadline"), [(7, 91), (0, 2**63), (2**80, 2**80 + 1)])
def test_component_port_receives_original_deadline_cursor_limit_and_independent_budget(
    admitted: int, deadline: int
) -> None:
    clock = ManualClock(0, admitted)
    request = _request(limit=1)
    native = _page()
    port = ComponentPort(payload=native)
    reply = _read(PortalPromotionReadApi(port, clock=clock), request, deadline_ns=deadline)
    assert isinstance(reply, PromotionReadReplyV2)
    assert promotion_page_bytes(reply) == native
    assert port.calls == [
        (promotion_cursor_bytes(request.query), 1, promotion_source_byte_budget(request), deadline)
    ]


@pytest.mark.parametrize(
    ("failure", "detail", "code"),
    [
        (CatalogueCursorError(), "CURSOR_CHANGED", PortalRefusalCode.UNAVAILABLE),
        (
            CatalogueBudgetError("complete item exceeds allocation"),
            "LIMIT",
            PortalRefusalCode.LIMIT,
        ),
        (
            CatalogueUnavailableError("original registrar absent"),
            "SOURCE_UNAVAILABLE",
            PortalRefusalCode.UNAVAILABLE,
        ),
    ],
)
def test_neutral_typed_refusals_never_quarantine(
    failure: Exception, detail: str, code: PortalRefusalCode
) -> None:
    observed: list[str] = []
    api = PortalPromotionReadApi(
        ComponentPort(failure=failure), clock=ManualClock(0), integrity=observed.append
    )
    reply = _read(api)
    assert isinstance(reply, PromotionReadRefusedV2)
    assert (reply.detail, reply.code) == (detail, code)
    assert observed == []


@pytest.mark.parametrize(
    "failure", [TimeoutError("original H"), AuditIntegrityError("original prefix")]
)
def test_original_timeout_and_audit_objects_causes_remain_visible(failure: Exception) -> None:
    cause = LookupError("original cause")
    failure.__cause__ = cause
    observed: list[str] = []
    api = PortalPromotionReadApi(
        ComponentPort(failure=failure), clock=ManualClock(0), integrity=observed.append
    )
    with pytest.raises(type(failure)) as result:
        _read(api)
    assert result.value is failure
    assert result.value.__cause__ is cause
    assert observed == (["promotion.catalogue"] if isinstance(failure, AuditIntegrityError) else [])


@pytest.mark.parametrize("observer_fails", [False, True])
def test_late_integrity_and_cancellation_group_is_preserved(observer_fails: bool) -> None:
    original = BaseExceptionGroup(
        "actual owner settlement",
        [asyncio.CancelledError(), AuditIntegrityError("original prefix")],
    )
    observer_failure = LookupError("original observer failure")
    observed: list[str] = []

    def observe(verb: str) -> None:
        observed.append(verb)
        if observer_fails:
            raise observer_failure

    api = PortalPromotionReadApi(
        ComponentPort(failure=original), clock=ManualClock(0), integrity=observe
    )
    with pytest.raises(BaseExceptionGroup) as result:
        _read(api)
    if observer_fails:
        assert result.value.exceptions == (original, observer_failure)
    else:
        assert result.value is original
    assert observed == ["promotion.catalogue"]


@pytest.mark.parametrize("deadline", [0, -1, True])
def test_invalid_or_expired_deadline_refuses_before_port(deadline: int) -> None:
    port = ComponentPort(payload=_page())
    reply = _read(PortalPromotionReadApi(port, clock=ManualClock(0)), deadline_ns=deadline)
    assert isinstance(reply, PromotionReadRefusedV2)
    assert reply.detail == "SOURCE_UNAVAILABLE"
    assert port.calls == []


def test_absent_port_is_unavailable_not_an_empty_verified_catalogue() -> None:
    reply = _read(PortalPromotionReadApi(None, clock=ManualClock(0)))
    assert isinstance(reply, PromotionReadRefusedV2)
    assert reply.detail == "SOURCE_UNAVAILABLE"


def test_late_source_result_is_not_returned_after_original_horizon() -> None:
    clock = ManualClock(0, 7)
    port = ComponentPort(payload=_page(), effect=lambda: clock.advance_ns(93))
    reply = _read(PortalPromotionReadApi(port, clock=clock), deadline_ns=100)
    assert isinstance(reply, PromotionReadRefusedV2)
    assert reply.detail == "SOURCE_UNAVAILABLE"
    assert port.calls[0][3] == 100


def test_oversized_source_is_limit_while_malformed_source_is_unavailable() -> None:
    for payload, detail in (
        (b"x" * (promotion_source_byte_budget(_request()) + 1), "LIMIT"),
        (b'{"items":[]}', "SOURCE_UNAVAILABLE"),
    ):
        reply = _read(PortalPromotionReadApi(ComponentPort(payload=payload), clock=ManualClock(0)))
        assert isinstance(reply, PromotionReadRefusedV2)
        assert reply.detail == detail
