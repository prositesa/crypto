"""The Bybit read pipeline: one unsigned GET from a table row to a decoded V5 answer, or an outcome.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV7: the public
    REST reads, "Must NOT: sign anything; name a write path; open a private route"; section 5.1
    law 2: tests send no request to a non-loopback origin); ARCHITECTURE.md AR-D-06 (a request plus
    deadlines in, a response or a fault out); EXECUTION.md 6 (EX-41, the phase of a fault) and 12
    (the budget); the Binance read pipeline (``trader.adapters.binance.client``), which is the
    model and which this package does not import (contract AR-MV-INDEP).
Filled in: multi-venue task MV7, READ SIDE ONLY.

Order of events for one request, and why:

1. The row must be, by IDENTITY, a row of ``endpoints.READ_ENDPOINTS``, and the parameters must be
   exactly allowed by it (no unknown name, no name twice, every required name present). Otherwise
   the request is refused here and nothing is sent or charged: a path or a parameter cannot be
   smuggled in by a caller, and a split string cannot dodge a static scan of the paths.
2. The request is built: the settings' REST origin, the row's path, the parameters in the order
   given, the byte cap of the row. NOTHING IS SIGNED and no key header exists: every row is public.
3. One request of the IP pool is reserved (``RequestBudget.admit``); a refusal (the venue is DOWN,
   a throttle runs, the share or the pool is spent) is reported and nothing is sent.
4. The request is sent once through the transport seam. A CONNECT fault gives the reservation
   back (nothing reached the venue); a later phase keeps it.
5. What the HTTP STATUS alone decides comes first, before a header or the body is read: HTTP 403 is
   the IP ban, the venue is DOWN for every call for 600 s at least (``record_ip_ban``: VENUE_DOWN);
   HTTP 429 holds the lanes other than PROTECT. A hostile header or body cannot hide either.
6. The ``X-Bapi-Limit*`` headers go to the budget, the body is decoded and its ``retCode`` read,
   and ``outcomes.classify_bybit_read`` decides. Only ``ACCEPTED`` returns data; a rate-limit
   retCode on HTTP 200 (10006, 10018, 10429) holds the lanes like a 429. An answer that raises
   while it is read is INDETERMINATE (or RATE_LIMITED when the status said so), never another
   exception type.

There is no retry and no sleep here: the owner of a read asks again under the budget. The error
carries the class and a rule code, never a body or a message of the venue (untrusted text).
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
from trader.adapters.bybit.budget import (
    BudgetRefusal,
    RequestBudget,
    Ticket,
    read_rate_headers,
)
from trader.adapters.bybit.endpoints import ReadEndpoint, is_listed
from trader.adapters.bybit.outcomes import HTTP_IP_BAN, classify_bybit_read
from trader.adapters.bybit.parsing import JsonError, decode_json
from trader.adapters.bybit.settings import BybitReadSettings
from trader_domain.outcomes import (
    HTTP_OK,
    HTTP_TOO_MANY_REQUESTS,
    ClassifiedOutcome,
    ExchangeReadError,
    OutcomeClass,
    classify_read_outcome,
)

RETRY_AFTER_HEADER: Final = "retry-after"
RETRY_AFTER_MAX_DIGITS: Final = 9
"""``Retry-After`` is read only as a number of seconds of at most this many digits."""
STATUS_BACK_OFF: Final = frozenset({HTTP_IP_BAN, HTTP_TOO_MANY_REQUESTS})
"""The statuses whose consequence the status alone decides (DOC v5/rate-limit)."""
RET_CODE_KEY: Final = "retCode"
POSSIBLE_IP_BAN_CODE: Final = 10009
"""U-5 calls this a region refusal; the saved MV7 review cites DOC v5/error as an IP ban.
Keep the plan's REGION/REJECTED outcome, but conservatively stop the shared IP pool for 600 s.
"""

RULE_BUDGET_PREFIX: Final = "local:"
RULE_NOT_IN_TABLE: Final = "local:endpoint_not_in_table"
RULE_PARAMETERS: Final = "local:parameters_not_of_the_row"
RULE_REQUEST_REFUSED: Final = "local:request_refused"
RULE_BAD_JSON: Final = "parse:json"
RULE_UNREADABLE: Final = "parse:unreadable_answer"

_UNDECODABLE: Final = object()


def local_outcome(outcome_class: OutcomeClass, rule: str) -> ClassifiedOutcome:
    """A class decided here, before or without an answer from the venue."""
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


def _with_wait(outcome: ClassifiedOutcome, waited_s: int | None) -> ClassifiedOutcome:
    return outcome if waited_s is None else replace(outcome, retry_after_s=waited_s)


def _lenient_decode(body: bytes) -> object:
    try:
        return decode_json(body)
    except JsonError:
        return _UNDECODABLE


def _ret_code(decoded: object) -> int | None:
    """The ``retCode`` of a decoded answer when it is a plain integer, else None."""
    if not isinstance(decoded, dict):
        return None
    code = decoded.get(RET_CODE_KEY)
    return code if isinstance(code, int) and not isinstance(code, bool) else None


def _unreadable_outcome(http_status: int) -> ClassifiedOutcome:
    by_status = classify_bybit_read(http_status=http_status)
    if by_status.outcome_class is OutcomeClass.RATE_LIMITED:
        return by_status
    return ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_UNREADABLE, http_status)


class BybitReadClient:
    """Sends the unsigned GETs of the Bybit read table and returns decoded V5 answers.

    One instance belongs to one event loop. ``budget`` is THE budget of the process (one IP pool
    for both origins and every lane): the composition root builds it once
    (``BybitReadSettings.request_budget``) and hands the same object to every Bybit client.
    """

    def __init__(
        self,
        *,
        settings: BybitReadSettings,
        transport: HttpTransport,
        budget: RequestBudget,
    ) -> None:
        """Create the client; it holds no connection (the transport opens one per request)."""
        self._settings = settings
        self._transport = transport
        self._budget = budget

    @property
    def settings(self) -> BybitReadSettings:
        """The settings the client was built with."""
        return self._settings

    @property
    def budget(self) -> RequestBudget:
        """The budget this client charges."""
        return self._budget

    async def get(self, endpoint: ReadEndpoint, params: Sequence[tuple[str, str]] = ()) -> object:
        """GET ``endpoint`` with ``params`` and return the decoded JSON of an ACCEPTED answer.

        Numbers with a fraction are ``Decimal`` (never a float).

        Raises:
            ExchangeReadError: the answer is not trustworthy data, or the request was refused
                locally (not in the table, a parameter of another row, the budget); the class
                and the rule say which.
            TransportClosedError: the transport was closed (nothing was sent or charged).
        """
        operation = endpoint.name
        request = self._request(operation, endpoint, params)
        ticket = self._admit(operation, endpoint)
        response = await self._send(operation, ticket, request)
        return self._interpret(operation, ticket, response)

    # -- steps -------------------------------------------------------------------------------

    def _request(
        self, operation: str, endpoint: ReadEndpoint, params: Sequence[tuple[str, str]]
    ) -> HttpRequest:
        if not is_listed(endpoint):
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.REJECTED, RULE_NOT_IN_TABLE)
            )
        names = [name for name, _ in params]
        if (
            len(set(names)) != len(names)
            or not set(names) <= endpoint.params
            or not endpoint.required <= set(names)
        ):
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.REJECTED, RULE_PARAMETERS)
            )
        try:
            return HttpRequest(
                origin=self._settings.rest_origin,
                path=endpoint.path,
                query=tuple(params),
                max_response_bytes=self._settings.response_cap(endpoint.cap),
            )
        except ValueError:
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.REJECTED, RULE_REQUEST_REFUSED)
            ) from None

    def _admit(self, operation: str, endpoint: ReadEndpoint) -> Ticket:
        try:
            return self._budget.admit(endpoint.lane)
        except BudgetRefusal as refusal:
            raise ExchangeReadError(
                operation,
                local_outcome(
                    OutcomeClass.RATE_LIMITED, f"{RULE_BUDGET_PREFIX}{refusal.reason.value}"
                ),
            ) from None

    async def _send(self, operation: str, ticket: Ticket, request: HttpRequest) -> HttpResponse:
        try:
            return await self._transport.send(request, self._settings.deadlines())
        except TransportFault as fault:
            if not fault.request_may_have_been_sent:
                self._budget.refund(ticket)
            raise ExchangeReadError(operation, fault_outcome(fault)) from None
        except RequestRefusedError:
            self._budget.refund(ticket)
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.REJECTED, RULE_REQUEST_REFUSED)
            ) from None
        except TransportClosedError:
            self._budget.refund(ticket)
            raise

    def _interpret(self, operation: str, ticket: Ticket, response: HttpResponse) -> object:
        status_wait_s = self._apply_status_consequences(response)
        try:
            self._budget.record_response(ticket, read_rate_headers(response))
            decoded = _lenient_decode(response.body)
            outcome = classify_bybit_read(http_status=response.status, ret_code=_ret_code(decoded))
        except Exception:  # noqa: BLE001 - any failure to read the answer is an unreadable answer
            raise ExchangeReadError(
                operation, _with_wait(_unreadable_outcome(response.status), status_wait_s)
            ) from None
        class_wait_s = self._apply_class_consequences(response, outcome)
        outcome = _with_wait(outcome, status_wait_s if status_wait_s is not None else class_wait_s)
        if not outcome.data_trustworthy:
            raise ExchangeReadError(operation, outcome)
        if decoded is _UNDECODABLE:
            raise ExchangeReadError(
                operation, ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_BAD_JSON, HTTP_OK)
            )
        return decoded

    def _apply_status_consequences(self, response: HttpResponse) -> int | None:
        """The ban or the throttle that the HTTP status alone decides; the applied wait in
        seconds when the answer named one (``Retry-After``), else None."""
        if response.status not in STATUS_BACK_OFF:
            return None
        retry_after = _retry_after_seconds(response)
        if response.status == HTTP_IP_BAN:
            applied = self._budget.record_ip_ban(retry_after)
        else:
            applied = self._budget.record_throttle(retry_after)
        return None if retry_after is None else applied

    def _apply_class_consequences(
        self, response: HttpResponse, outcome: ClassifiedOutcome
    ) -> int | None:
        """A code can stop the IP pool or hold lanes even when HTTP status was successful."""
        if (
            outcome.exchange_code == POSSIBLE_IP_BAN_CODE
            and response.status not in STATUS_BACK_OFF
        ):
            return self._budget.record_ip_ban(_retry_after_seconds(response))
        if (
            outcome.outcome_class is not OutcomeClass.RATE_LIMITED
            or response.status in STATUS_BACK_OFF
        ):
            return None
        retry_after = _retry_after_seconds(response)
        applied = self._budget.record_throttle(retry_after)
        return None if retry_after is None else applied


__all__ = [
    "RETRY_AFTER_HEADER",
    "RULE_BAD_JSON",
    "RULE_BUDGET_PREFIX",
    "RULE_NOT_IN_TABLE",
    "RULE_PARAMETERS",
    "RULE_REQUEST_REFUSED",
    "RULE_UNREADABLE",
    "STATUS_BACK_OFF",
    "BybitReadClient",
    "fault_outcome",
    "local_outcome",
]
