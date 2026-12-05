"""Closed approval publisher through the current original AdminApi lifetime.

The supplied current_api observation must be synchronous and perform no I/O: the
original repository re-enters this live source inside its FULL and read budget.
No admission is serialized, renewed or inferred from this adapter. The actual
native source still owns its deadline, pairing, peer and one-use observation.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.admin.api.api import AdminApi
from trader.sys.service.promotion_session import ApprovalSessionRefusedError

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.clock import Clock
    from trader_domain.promotion_approval import (
        AdmittedPromotionRequest,
        ApprovalAdmissionRecord,
        ApprovalIntent,
        ApprovalReceipt,
    )


class _CurrentAdminAdmission:
    def __init__(
        self,
        source: AdmittedPromotionRequest,
        api: AdminApi,
        current_api: Callable[[], AdminApi | None],
    ) -> None:
        self._source, self._api, self._current_api = source, api, current_api

    def _current(self) -> None:
        if self._current_api() is not self._api:
            raise ApprovalSessionRefusedError

    def _call[T](self, operation: Callable[[], T]) -> T:
        self._current()
        value = operation()
        # A successful source result cannot escape a withdrawn/replaced API.
        # Original source failures propagate unchanged, without an overriding check.
        self._current()
        return value

    @property
    def intent(self) -> ApprovalIntent:
        return self._call(lambda: self._source.intent)

    @property
    def deadline_ns(self) -> int:
        return self._call(lambda: self._source.deadline_ns)

    def recheck(self) -> None:
        self._call(self._source.recheck)

    def observed(self) -> ApprovalAdmissionRecord:
        return self._call(self._source.observed)


class NativeCurrentPromotionPublisher:
    def __init__(self, clock: Clock, current_api: Callable[[], AdminApi | None]) -> None:
        self._clock, self._current_api = clock, current_api

    @property
    def clock(self) -> Clock:
        return self._clock

    async def publish(self, source: AdmittedPromotionRequest) -> ApprovalReceipt | None:
        api = self._current_api()
        if api is None:
            return None
        if type(api) is not AdminApi:
            raise ApprovalSessionRefusedError
        wrapped = _CurrentAdminAdmission(source, api, self._current_api)
        # A returned receipt is already committed. No lifetime/clock recheck may
        # convert that durable result into a fabricated failure after this await.
        return await api.approve_promotion(wrapped)
