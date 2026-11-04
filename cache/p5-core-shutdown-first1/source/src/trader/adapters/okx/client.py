"""One native unsigned public GET from a closed table, without retry (MV8).

Only a complete accepted envelope is returned. Status throttles are applied before
body parsing, so a malformed body cannot hide429. Transport proven-unsent failures
refund only the exact reservation; ambiguous failures stay charged.
"""

from collections.abc import Sequence
from dataclasses import replace
from typing import Final

from trader.adapters.base.transport import (
    HttpRequest,
    HttpResponse,
    HttpTransport,
    RequestRefusedError,
    TransportClosedError,
    TransportFault,
)
from trader.adapters.okx.budget import BudgetRefusal, RequestBudget
from trader.adapters.okx.endpoints import ReadEndpoint, is_listed
from trader.adapters.okx.outcomes import HTTP_THROTTLED, classify_okx_read
from trader.adapters.okx.parsing import JsonError, decode_json
from trader.adapters.okx.settings import OkxReadSettings
from trader_domain.clock import NS_PER_S
from trader_domain.outcomes import ClassifiedOutcome, ExchangeReadError, OutcomeClass

_HEADER_DIGITS: Final = 9


def _retry_after(response: HttpResponse) -> int | None:
    value = response.header("retry-after")
    return (
        int(value)
        if value and value.isascii() and value.isdigit() and len(value) <= _HEADER_DIGITS
        else None
    )


def _code(payload: object) -> int | None:
    if not isinstance(payload, dict):
        return None
    value = payload.get("code")
    if (
        not isinstance(value, str)
        or not value.isascii()
        or not value.isdigit()
        or len(value) > _HEADER_DIGITS
        or (value != "0" and value.startswith("0"))
    ):
        return None
    return int(value)


class OkxReadClient:
    """A settings/transport pair sharing the process's one OKX budget."""

    def __init__(
        self, transport: HttpTransport, *, settings: OkxReadSettings, budget: RequestBudget
    ) -> None:
        """Keep native seams; construction sends nothing."""
        self._transport = transport
        self.settings = settings
        self.budget = budget

    async def get(self, endpoint: ReadEndpoint, params: Sequence[tuple[str, str]] = ()) -> object:
        """Read a native table row once; local refusals neither send nor spend capacity."""
        if not is_listed(endpoint):
            raise ExchangeReadError(
                "public_read",
                ClassifiedOutcome(OutcomeClass.REJECTED, "local:endpoint_not_in_table"),
            )
        names = [key for key, _ in params]
        if (
            len(names) != len(set(names))
            or not set(names) <= endpoint.params
            or not endpoint.required <= set(names)
        ):
            raise ExchangeReadError(
                endpoint.name, ClassifiedOutcome(OutcomeClass.REJECTED, "local:parameters")
            )
        try:
            request = HttpRequest(
                origin=self.settings.rest_origin,
                path=endpoint.path,
                query=tuple(params),
                max_response_bytes=self.settings.response_cap(endpoint.cap),
            )
        except ValueError:
            raise ExchangeReadError(
                endpoint.name, ClassifiedOutcome(OutcomeClass.REJECTED, "local:request_refused")
            ) from None
        try:
            ticket = self.budget.admit(endpoint)
        except BudgetRefusal as failure:
            raise ExchangeReadError(
                endpoint.name,
                ClassifiedOutcome(
                    OutcomeClass.RATE_LIMITED,
                    f"local:{failure.reason}",
                    retry_after_s=(failure.retry_after_ns + NS_PER_S - 1) // NS_PER_S,
                ),
            ) from None
        try:
            response = await self._transport.send(request, self.settings.deadlines())
        except TransportFault as failure:
            if not failure.request_may_have_been_sent:
                self.budget.refund(ticket)
            outcome = classify_okx_read(fault_phase=failure.phase.value)
            raise ExchangeReadError(
                endpoint.name, replace(outcome, rule=f"{outcome.rule}:{failure.reason.value}")
            ) from None
        except (RequestRefusedError, TransportClosedError):
            self.budget.refund(ticket)
            raise
        return self._interpret(endpoint, response)

    def _interpret(self, endpoint: ReadEndpoint, response: HttpResponse) -> object:
        wait = (
            self.budget.record_throttle(_retry_after(response))
            if response.status == HTTP_THROTTLED
            else None
        )
        try:
            payload = decode_json(response.body)
        except JsonError:
            outcome = classify_okx_read(http_status=response.status)
            raise ExchangeReadError(endpoint.name, replace(outcome, retry_after_s=wait)) from None
        outcome = classify_okx_read(http_status=response.status, code=_code(payload))
        if outcome.outcome_class is OutcomeClass.RATE_LIMITED and wait is None:
            wait = self.budget.record_throttle(_retry_after(response))
        if not outcome.data_trustworthy:
            raise ExchangeReadError(endpoint.name, replace(outcome, retry_after_s=wait))
        return payload
