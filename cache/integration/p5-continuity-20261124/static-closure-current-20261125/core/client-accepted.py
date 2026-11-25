"""The read pipeline: one GET from an endpoint row to a decoded JSON payload, or an error class.

Owner document: ARCHITECTURE.md AR-D-06 (a request plus deadlines in, a response or a fault out),
EXECUTION.md 6 (EX-41 to EX-43, the timeout rule) and 12 (the rate-limit budget),
research/binance.md 7.1 and 7.2 (BX-ERR-01 to 08, the outcome classes), BX-RL-02 and BX-RL-03
(headers, 429, 418), BX-TIME-01 and BX-TIME-02 (``-1021``), BX-DC-12, BX-DC-18.
Filled in: Phase 2 (AR-P-02), read side.

Order of events for one request, and why:

1. Build the request from the endpoint row (host, path, size cap). Nothing is sent yet. A row whose
   host has no configured origin (spot, COIN-M) is refused here, before anything is signed.
2. SIGNED rows only: sign it (``RequestSigner``). If there is no key or no usable clock offset the
   request is not signed and nothing is sent (fail closed, BX-TIME-01). Unsigned rows never carry
   the key.
3. Reserve the weight in the budget of the host (``WeightBudget.admit``). A request that does not
   fit is refused locally and nothing is sent (EXECUTION 12).
4. Send through the transport seam. A fault is classified by the phase it reached (EX-41): a
   CONNECT fault refunds the reservation (nothing reached the exchange), a later phase keeps it.
   A caller that holds an ``HttpSession`` (the clock probes) can send through it instead (``via``):
   everything else in this list is the same.
5. The side effects that follow from the HTTP STATUS alone come first, before a header or a body is
   read: HTTP 429 and HTTP 403 (the WAF limit, BX-ERR-01) start a back-off in the budget
   (``Retry-After`` when present), HTTP 418 bans every host, because an IP ban covers all of them
   (BX-RL-03). A hostile header or body therefore cannot hide a throttle or a ban from the budget
   (SAFE-02).
6. Read the rate-limit headers into the budget (the used-weight counter of an endpoint whose
   counter the exchange calls inaccurate is left out, ``ReadEndpoint.weight_header_reliable``),
   then classify the response with
   ``classify_read_outcome`` (the table of binance.md 7.2; anything it does not name is
   INDETERMINATE). Only ``ACCEPTED`` returns data; every other class raises ``ExchangeReadError``.
   If a header or the body cannot be read at all the answer is INDETERMINATE (``RULE_UNREADABLE``),
   never another exception type: the Protocol promises ``ExchangeReadError`` and nothing else.
7. Side effects of the CLASS: a RATE_LIMITED class that a body code (``-1003``, ``-1015``) decided
   on a status other than 429 or 418 starts the same back-off; ``-1021`` and ``-5028`` tell the
   owner to drop the clock samples.
8. A ``Retry-After`` that the budget applied is also put in the outcome (``retry_after_s``): the
   budget is forgotten when the process ends, so the wait has to reach the person who runs the
   next command (SAFE-03).

There is no retry here and no sleep (EX-42 allows retries for writes only, and a read that failed is
re-asked by its owner under the budget). The error carries the class and a rule code, never a
response body or a message of the exchange (untrusted text, GL D-29).
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from hashlib import sha256
from typing import TYPE_CHECKING, Final

from trader.adapters.base.transport import (
    Deadlines,
    HttpRequest,
    HttpResponse,
    HttpSession,
    HttpTransport,
    RequestRefusedError,
    TransportClosedError,
    TransportFault,
    _native_request_signer_type,
    _native_signing_refused_type,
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

if TYPE_CHECKING:
    from trader.adapters.base.transport import ExchangeTimeSource, RequestSigner

HTTP_WAF_LIMIT: Final = 403
"""BX-ERR-01: "403 WAF limit". No wait is documented; it is treated like a 429 (engineering)."""
STATUS_BACK_OFF: Final = frozenset({HTTP_TOO_MANY_REQUESTS, HTTP_TEAPOT_BAN, HTTP_WAF_LIMIT})
"""The HTTP statuses whose back-off or ban is decided by the status alone (BX-RL-03, BX-ERR-01)."""
RETRY_AFTER_HEADER: Final = "retry-after"
RETRY_AFTER_MAX_DIGITS: Final = 9
"""``Retry-After`` is read only as a number of seconds of at most this many digits."""
MESSAGE_SCAN_CHARS: Final = 200
"""How much of a non-JSON error body is shown to the classifier (it reads it for HTTP 503 only)."""

RULE_NO_SPOT_ORIGIN: Final = "local:spot_origin_not_configured"
RULE_NO_COIN_M_ORIGIN: Final = "local:coin_m_origin_not_configured"
RULE_NO_SIGNING_KEY: Final = "local:no_signing_key"
RULE_SIGNING_REFUSED: Final = "local:signing_refused"
RULE_REQUEST_REFUSED: Final = "local:request_refused"
RULE_BAD_JSON: Final = "parse:json"
RULE_UNREADABLE: Final = "parse:unreadable_answer"
"""A header or body that raised while it was read (SAFE-02); the exception text is not kept."""
RULE_BUDGET_PREFIX: Final = "local:"

_UNDECODABLE: Final = object()
RULE_OBSERVATION_MISSING: Final = "local:body_observation_unavailable"
RULE_OBSERVATION_SIGNED: Final = "local:observed_read_must_be_unsigned"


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


def _with_wait(outcome: ClassifiedOutcome, waited_s: int | None) -> ClassifiedOutcome:
    """``outcome`` with the wait the exchange asked for (``retry_after_s``); unchanged if none."""
    return outcome if waited_s is None else replace(outcome, retry_after_s=waited_s)


def _unreadable_outcome(http_status: int) -> ClassifiedOutcome:
    """The class of an answer that raised while it was read: the status decides, else INDETERMINATE.

    A 429 or 418 stays RATE_LIMITED (BX-RL-03; the status alone says so and the budget has
    already been told); everything else is INDETERMINATE, never ACCEPTED (fail closed).
    """
    by_status = classify_read_outcome(http_status=http_status)
    if by_status.outcome_class is OutcomeClass.RATE_LIMITED:
        return by_status
    return ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_UNREADABLE, http_status)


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


@dataclass(frozen=True, slots=True, repr=False)
class _ObservedJson:
    """Accepted payload plus supplied unqualified facts, never a provenance capability."""

    payload: object
    body_available_mono_ns: int
    body_sha256: str

    def __repr__(self) -> str:
        """Keep payload, request values and hash out of incidental descriptions."""
        return "_ObservedJson()"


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
        signer: "RequestSigner | None",
        on_clock_refused: Callable[[], None],
    ) -> None:
        """Create the client; it holds no connection (the transport opens one per request, or a
        session the caller passes to ``get`` keeps one)."""
        self._settings = settings
        self._transport = transport
        self._budgets = budgets
        self._signer = signer
        self._on_clock_refused = on_clock_refused
        self._deadlines: Deadlines = settings.deadlines()

    @property
    def budgets(self) -> Mapping[HostKind, WeightBudget]:
        """The budgets this client charges: one per host, the objects of the shared pool."""
        return self._budgets

    def require_clock_binding(
        self,
        *,
        settings: BinanceReadSettings,
        transport: HttpTransport,
        on_clock_refused: Callable[[], None],
        time_source: "ExchangeTimeSource",
    ) -> None:
        """Check actual native bindings without a request, signing or key export."""
        if type(self) is not ReadClient:
            raise TypeError("an exact ReadClient is required")
        if type(settings) is not BinanceReadSettings:
            raise TypeError("exact native Binance settings are required")
        if (
            self._settings is not settings
            or self._transport is not transport
            or self._on_clock_refused is not on_clock_refused
        ):
            raise ValueError("read client does not share the required native clock bindings")
        if self._signer is not None:
            if type(self._signer) is not _native_request_signer_type():
                raise TypeError("an exact native RequestSigner is required")
            self._signer.require_time_source(time_source)

    async def get(
        self,
        endpoint: ReadEndpoint,
        params: Sequence[tuple[str, str]] = (),
        *,
        via: HttpSession | None = None,
    ) -> object:
        """GET ``endpoint`` with ``params`` and return the decoded JSON of an ACCEPTED answer.

        Numbers with a fraction are ``Decimal`` (never a float). ``via`` sends the request on an
        open ``HttpSession`` (a kept connection) instead of a connection of its own.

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
        response = await self._send(operation, budget, ticket, request, via)
        return self._interpret(operation, budget, ticket, response, endpoint)

    async def get_observed(
        self, endpoint: ReadEndpoint, params: Sequence[tuple[str, str]] = ()
    ) -> _ObservedJson:
        """Read once, retaining supplied body facts without native or Clock authority.

        The private shallow snapshot precedes interpretation's budget callbacks. Its body is
        immutable bytes, so mutation of the donated response cannot change decoder/hash binding.
        Status/ban/header effects precede refusal of missing or malformed optional metadata.
        """
        operation = endpoint.name
        if endpoint.signed:
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.REJECTED, RULE_OBSERVATION_SIGNED)
            )
        request = self._request(operation, endpoint, params)
        budget = self._budgets[endpoint.host]
        symbol_given = any(name == SYMBOL_PARAM for name, _ in params)
        ticket = self._admit(operation, budget, endpoint, symbol_given=symbol_given)
        response = await self._send(operation, budget, ticket, request, None)
        snapshot = HttpResponse.model_copy(response)
        body = snapshot.body
        mono = snapshot.body_available_mono_ns
        payload = self._interpret(operation, budget, ticket, snapshot, endpoint)
        if type(mono) is not int:
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.INDETERMINATE, RULE_OBSERVATION_MISSING)
            )
        return _ObservedJson(payload, mono, sha256(body).hexdigest())

    # -- steps -------------------------------------------------------------------------------

    def _origin(self, operation: str, endpoint: ReadEndpoint) -> str:
        if endpoint.host is HostKind.FUTURES:
            return self._settings.futures_origin
        if endpoint.host is HostKind.COIN_M:
            if self._settings.coin_m_origin is None:
                raise ExchangeReadError(
                    operation, local_outcome(OutcomeClass.REJECTED, RULE_NO_COIN_M_ORIGIN)
                )
            return self._settings.coin_m_origin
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
        refused_type = _native_signing_refused_type()
        try:
            return self._signer.sign(request)
        except refused_type:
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
        self,
        operation: str,
        budget: WeightBudget,
        ticket: Ticket,
        request: HttpRequest,
        via: HttpSession | None,
    ) -> HttpResponse:
        sender = self._transport if via is None else via
        try:
            return await sender.send(request, self._deadlines)
        except TransportFault as fault:
            if not fault.request_may_have_been_sent:
                budget.refund(ticket)
            raise ExchangeReadError(operation, fault_outcome(fault)) from None
        except RequestRefusedError:
            budget.refund(ticket)
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.REJECTED, RULE_REQUEST_REFUSED)
            ) from None
        except TransportClosedError:
            # The transport (or the session) was closed: nothing was sent, so nothing is charged
            # (T8 review F1). The error is the caller's to handle; it is not an exchange answer.
            budget.refund(ticket)
            raise

    def _interpret(
        self,
        operation: str,
        budget: WeightBudget,
        ticket: Ticket,
        response: HttpResponse,
        endpoint: ReadEndpoint,
    ) -> object:
        status_wait_s = self._apply_status_consequences(budget, response)
        try:
            budget.record_response(
                ticket,
                extract_rate_limit_headers(response),
                weight_header_reliable=endpoint.weight_header_reliable,
            )
            decoded = _lenient_decode(response.body)
            code, message = _error_fields(decoded, response.body)
            outcome = classify_read_outcome(
                http_status=response.status, exchange_code=code, message=message
            )
        except Exception:  # noqa: BLE001
            # Whatever a hostile header or body makes the readers raise (SAFE-02 found
            # ``decimal.InvalidOperation`` and ``ValueError``) is an answer that cannot be read.
            # The text of the exception is not kept (it could carry part of the answer).
            raise ExchangeReadError(
                operation, _with_wait(_unreadable_outcome(response.status), status_wait_s)
            ) from None
        class_wait_s = self._apply_class_consequences(budget, response, outcome)
        # At most one of the two waits exists: the class path runs only for a status the first
        # path did not handle. The outcome carries it so the report can say how long to hold off
        # (SAFE-03): the budget is forgotten when this process ends.
        outcome = _with_wait(outcome, status_wait_s if status_wait_s is not None else class_wait_s)
        if not outcome.data_trustworthy:
            raise ExchangeReadError(operation, outcome)
        if decoded is _UNDECODABLE:
            raise ExchangeReadError(
                operation,
                ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_BAD_JSON, HTTP_OK),
            )
        return decoded

    def _apply_status_consequences(
        self, budget: WeightBudget, response: HttpResponse
    ) -> int | None:
        """Back-off and ban that the HTTP status alone decides (before any header or body).

        Returns the wait in seconds that the answer's ``Retry-After`` asked for, as the budget
        bounded it, or None when the answer carried none (or needed no back-off).
        """
        if response.status not in STATUS_BACK_OFF:
            return None
        retry_after = _retry_after_seconds(response)
        if response.status == HTTP_TEAPOT_BAN:
            applied = budget.record_throttle(HTTP_TEAPOT_BAN, retry_after)
            for other in self._budgets.values():
                if other is not budget:
                    other.ban(retry_after)
        else:
            applied = budget.record_throttle(HTTP_TOO_MANY_REQUESTS, retry_after)
        return None if retry_after is None else applied

    def _apply_class_consequences(
        self, budget: WeightBudget, response: HttpResponse, outcome: ClassifiedOutcome
    ) -> int | None:
        """Side effects that need the body: a rate-limit CODE on another status, a clock refusal.

        Returns the wait the ``Retry-After`` of a rate-limit code asked for (see
        ``_apply_status_consequences``), or None.
        """
        waited: int | None = None
        status_handled = response.status in STATUS_BACK_OFF
        if outcome.outcome_class is OutcomeClass.RATE_LIMITED and not status_handled:
            retry_after = _retry_after_seconds(response)
            applied = budget.record_throttle(HTTP_TOO_MANY_REQUESTS, retry_after)
            waited = None if retry_after is None else applied
        if outcome.clock_resync_required:
            self._on_clock_refused()
        return waited


# Defining-module originals only: these references issue no read or authority.
_PAPER_FUNDING_READ_METHODS = tuple(
    (name, vars(ReadClient)[name])
    for name in (
        "__init__",
        "require_clock_binding",
        "get_observed",
        "_request",
        "_origin",
        "_cap",
        "_signed",
        "_admit",
        "_send",
        "_interpret",
        "_apply_status_consequences",
        "_apply_class_consequences",
    )
)
