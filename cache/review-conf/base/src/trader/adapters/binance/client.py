"""The read pipeline: one GET from an endpoint row to a decoded JSON payload, or an error class.

Owner document: ARCHITECTURE.md AR-D-06 (a request plus deadlines in, a response or a fault out),
EXECUTION.md 6 (EX-41 to EX-43, the timeout rule) and 12 (the rate-limit budget),
research/binance.md 7.1 and 7.2 (BX-ERR-01 to 08, the outcome classes), BX-RL-02 and BX-RL-03
(headers, 429, 418), BX-TIME-01 and BX-TIME-02 (``-1021``), BX-DC-12, BX-DC-18.
Filled in: Phase 2 (AR-P-02), read side.

Order of events for one request, and why:

1. Build the request from the endpoint row (host, path, size cap). Nothing is sent yet.
2. SIGNED rows only: sign it (``RequestSigner``). If there is no key or no usable clock offset the
   request is not signed and nothing is sent (fail closed, BX-TIME-01). Unsigned rows never carry
   the key.
3. Reserve the weight in the budget of the host (``WeightBudget.admit``). A request that does not
   fit is refused locally and nothing is sent (EXECUTION 12).
4. Send through the transport seam. A fault is classified by the phase it reached (EX-41): a
   CONNECT fault refunds the reservation (nothing reached the exchange), a later phase keeps it.
5. Read the rate-limit headers into the budget, then classify the response with
   ``classify_read_outcome`` (the table of binance.md 7.2; anything it does not name is
   INDETERMINATE). Only ``ACCEPTED`` returns data; every other class raises ``ExchangeReadError``.
6. Side effects of a class: RATE_LIMITED or HTTP 403 (the WAF limit, BX-ERR-01) start a back-off in
   the budget (``Retry-After`` when present); HTTP 418 bans every host, because an IP ban covers all
   of them (BX-RL-03); ``-1021`` and ``-5028`` tell the owner to drop the clock samples.

There is no retry here and no sleep (EX-42 allows retries for writes only, and a read that failed is
re-asked by its owner under the budget). The error carries the class and a rule code, never a
response body or a message of the exchange (untrusted text, GL D-29).
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from typing import Final

from trader.adapters.base.transport import (
    Deadlines,
    HttpRequest,
    HttpResponse,
    HttpTransport,
    RequestRefusedError,
    RequestSigner,
    SigningRefusedError,
    TransportFault,
    extract_rate_limit_headers,
)
from trader.adapters.binance.budget import BudgetRefusal, Ticket, WeightBudget
from trader.adapters.binance.endpoints import SYMBOL_PARAM, HostKind, ReadEndpoint, ResponseCap
from trader.adapters.binance.parsing import JsonError, decode_json
from trader.adapters.binance.settings import TIME_MAX_RESPONSE_BYTES, BinanceReadSettings
from trader_domain.outcomes import (
    HTTP_OK,
    HTTP_TEAPOT_BAN,
    HTTP_TOO_MANY_REQUESTS,
    ClassifiedOutcome,
    ExchangeReadError,
    OutcomeClass,
    classify_read_outcome,
)

HTTP_WAF_LIMIT: Final = 403
"""BX-ERR-01: "403 WAF limit". No wait is documented; it is treated like a 429 (engineering)."""
RETRY_AFTER_HEADER: Final = "retry-after"
RETRY_AFTER_MAX_DIGITS: Final = 9
"""``Retry-After`` is read only as a number of seconds of at most this many digits."""
MESSAGE_SCAN_CHARS: Final = 200
"""How much of a non-JSON error body is shown to the classifier (it reads it for HTTP 503 only)."""

RULE_NO_SPOT_ORIGIN: Final = "local:spot_origin_not_configured"
RULE_NO_SIGNING_KEY: Final = "local:no_signing_key"
RULE_SIGNING_REFUSED: Final = "local:signing_refused"
RULE_REQUEST_REFUSED: Final = "local:request_refused"
RULE_BAD_JSON: Final = "parse:json"
RULE_BUDGET_PREFIX: Final = "local:"

_UNDECODABLE: Final = object()


def local_outcome(outcome_class: OutcomeClass, rule: str) -> ClassifiedOutcome:
    """A class decided here, before or without an answer from the exchange."""
    return ClassifiedOutcome(outcome_class, rule)


def fault_outcome(fault: TransportFault) -> ClassifiedOutcome:
    """The class of a transport fault (EX-41) with the fixed fault reason added to the rule."""
    base = classify_read_outcome(fault_phase=fault.phase.value)
    return replace(base, rule=f"{base.rule}:{fault.reason.value}")


def _retry_after_seconds(response: HttpResponse) -> int | None:
    value = response.header(RETRY_AFTER_HEADER)
    if value is None:
        return None
    text = value.strip()
    if text.isascii() and text.isdigit() and len(text) <= RETRY_AFTER_MAX_DIGITS:
        return int(text)
    return None


def _lenient_decode(body: bytes) -> object:
    try:
        return decode_json(body)
    except JsonError:
        return _UNDECODABLE


def _error_fields(decoded: object, body: bytes) -> tuple[int | None, str | None]:
    """The Binance ``code`` and ``msg`` of an answer, for the classifier only.

    A JSON object with an integer ``code`` has the error shape (no success payload of a read
    endpoint has a top-level ``code``); its ``msg``, if it is text, is the message. A body that is
    not JSON contributes its first characters as the message, because the 503 texts of BX-ERR-02
    and BX-ERR-03 may come as plain text.
    """
    if isinstance(decoded, dict):
        code = decoded.get("code")
        message = decoded.get("msg")
        return (
            code if isinstance(code, int) and not isinstance(code, bool) else None,
            message if isinstance(message, str) else None,
        )
    if decoded is _UNDECODABLE:
        return None, body[:MESSAGE_SCAN_CHARS].decode("utf-8", errors="replace")
    return None, None


class ReadClient:
    """Sends the GET requests of ``ReadEndpoint`` rows and returns decoded JSON.

    One instance belongs to one event loop (the budgets are not thread safe). ``on_clock_refused``
    is called when the exchange answers ``-1021`` or ``-5028``: the owner of the clock estimator
    drops its samples there, so that nothing is signed with the refused offset again.
    """

    def __init__(
        self,
        *,
        settings: BinanceReadSettings,
        transport: HttpTransport,
        budgets: Mapping[HostKind, WeightBudget],
        signer: RequestSigner | None,
        on_clock_refused: Callable[[], None],
    ) -> None:
        """Create the client; it holds no connection (the transport opens one per request)."""
        self._settings = settings
        self._transport = transport
        self._budgets = budgets
        self._signer = signer
        self._on_clock_refused = on_clock_refused
        self._deadlines: Deadlines = settings.deadlines()

    async def get(self, endpoint: ReadEndpoint, params: Sequence[tuple[str, str]] = ()) -> object:
        """GET ``endpoint`` with ``params`` and return the decoded JSON of an ACCEPTED answer.

        Numbers with a fraction are ``Decimal`` (never a float).

        Raises:
            ExchangeReadError: the answer is not trustworthy data, or the request was refused
                locally (no key, no clock offset, over budget, ban); the class says which.
        """
        operation = endpoint.name
        request = self._request(operation, endpoint, params)
        if endpoint.signed:
            request = self._signed(operation, request)
        budget = self._budgets[endpoint.host]
        symbol_given = any(name == SYMBOL_PARAM for name, _ in params)
        ticket = self._admit(operation, budget, endpoint, symbol_given=symbol_given)
        response = await self._send(operation, budget, ticket, request)
        return self._interpret(operation, budget, ticket, response)

    # -- steps -------------------------------------------------------------------------------

    def _origin(self, operation: str, endpoint: ReadEndpoint) -> str:
        if endpoint.host is HostKind.FUTURES:
            return self._settings.futures_origin
        if self._settings.spot_origin is None:
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.REJECTED, RULE_NO_SPOT_ORIGIN)
            )
        return self._settings.spot_origin

    def _cap(self, endpoint: ReadEndpoint) -> int:
        if endpoint.cap is ResponseCap.TIME:
            return min(TIME_MAX_RESPONSE_BYTES, self._settings.max_response_bytes)
        if endpoint.cap is ResponseCap.EXCHANGE_INFO:
            return self._settings.exchange_info_max_bytes
        return self._settings.max_response_bytes

    def _request(
        self, operation: str, endpoint: ReadEndpoint, params: Sequence[tuple[str, str]]
    ) -> HttpRequest:
        return HttpRequest(
            origin=self._origin(operation, endpoint),
            path=endpoint.path,
            query=tuple(params),
            max_response_bytes=self._cap(endpoint),
        )

    def _signed(self, operation: str, request: HttpRequest) -> HttpRequest:
        if self._signer is None:
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.AUTH_OR_CLOCK, RULE_NO_SIGNING_KEY)
            )
        try:
            return self._signer.sign(request)
        except SigningRefusedError:
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.AUTH_OR_CLOCK, RULE_SIGNING_REFUSED)
            ) from None

    @staticmethod
    def _admit(
        operation: str, budget: WeightBudget, endpoint: ReadEndpoint, *, symbol_given: bool
    ) -> Ticket:
        try:
            return budget.admit(endpoint.lane, endpoint.weight(symbol_given=symbol_given))
        except BudgetRefusal as refusal:
            raise ExchangeReadError(
                operation,
                local_outcome(
                    OutcomeClass.RATE_LIMITED, f"{RULE_BUDGET_PREFIX}{refusal.reason.value}"
                ),
            ) from None

    async def _send(
        self, operation: str, budget: WeightBudget, ticket: Ticket, request: HttpRequest
    ) -> HttpResponse:
        try:
            return await self._transport.send(request, self._deadlines)
        except TransportFault as fault:
            if not fault.request_may_have_been_sent:
                budget.refund(ticket)
            raise ExchangeReadError(operation, fault_outcome(fault)) from None
        except RequestRefusedError:
            budget.refund(ticket)
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.REJECTED, RULE_REQUEST_REFUSED)
            ) from None

    def _interpret(
        self, operation: str, budget: WeightBudget, ticket: Ticket, response: HttpResponse
    ) -> object:
        budget.record_response(ticket, extract_rate_limit_headers(response))
        decoded = _lenient_decode(response.body)
        code, message = _error_fields(decoded, response.body)
        outcome = classify_read_outcome(
            http_status=response.status, exchange_code=code, message=message
        )
        self._apply_consequences(budget, response, outcome)
        if not outcome.data_trustworthy:
            raise ExchangeReadError(operation, outcome)
        if decoded is _UNDECODABLE:
            raise ExchangeReadError(
                operation,
                ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_BAD_JSON, HTTP_OK),
            )
        return decoded

    def _apply_consequences(
        self, budget: WeightBudget, response: HttpResponse, outcome: ClassifiedOutcome
    ) -> None:
        if outcome.outcome_class is OutcomeClass.RATE_LIMITED or response.status == HTTP_WAF_LIMIT:
            retry_after = _retry_after_seconds(response)
            if outcome.stop_all_requests:
                budget.record_throttle(HTTP_TEAPOT_BAN, retry_after)
                for other in self._budgets.values():
                    if other is not budget:
                        other.ban(retry_after)
            else:
                budget.record_throttle(HTTP_TOO_MANY_REQUESTS, retry_after)
        if outcome.clock_resync_required:
            self._on_clock_refused()
