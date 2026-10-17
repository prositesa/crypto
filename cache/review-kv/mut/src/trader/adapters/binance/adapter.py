"""The Binance USD-M Futures adapter, READ SIDE ONLY (Phase 2).

Owner document: EXECUTION.md 10 (the adapter interface, the "Rules and reads" group) and 12,
ARCHITECTURE.md AR-D-04 (the live lock), AR-D-06 (the transport seam), AR-P-02, research/binance.md
(each method names the facts it rests on), SECURITY.md 3 and 4 (the key and the signer come from
the Vault; this module never sees a secret value).
Filled in: Phase 2 (AR-P-02), read side. The write side arrives with Phase 5 (AR-P-05) as another
class, so that a holder of this one provably cannot write.

What this class is: ``trader.adapters.base.ExchangeAdapter`` for Binance, over the
``HttpTransport`` seam. Every public method is a GET (the transport has no other method) and the
complete list of paths is ``endpoints.READ_ENDPOINTS``. There is NO method that places, cancels or
modifies an order, changes leverage, margin type, position mode or asset mode, moves funds, or
opens a user stream, and no constant for any such path exists in this package. The live lock stays
shut: nothing here can send an order.

How a read goes: the budget (EXECUTION 12) admits it, the signer signs it with the exchange
clock corrected by the measured offset (BX-DC-10), the transport sends it once, the answer is
classified by the table of BX 7.2, and only an ACCEPTED answer is parsed into the Decimal models.
Anything else, a parse failure included, raises ``ExchangeReadError``: a failed read is never an
empty result (BX-DC-06). Unknown enumeration values become ``UNKNOWN`` in the models and are
listed by ``read_diagnostics`` (BX-DC-18); ``diagnostics`` hands them, with the age of the listing
and the skipped symbols, to the commands through the optional ``DiagnosticsSource`` protocol.

The public surface is part of the contract: a test pins it to the Protocol plus the extras named
here and runs ``prove_read_only`` on it.

Ownership: the adapter owns the transport it is given and closes it in ``close``. It owns no
secret: the signing key and the API key arrive in ``ReadCredentials`` (objects that print ``***``).
Not thread safe: one owner, the asyncio loop of ``core`` (AR-E-01).
"""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pydantic import TypeAdapter, ValidationError

from trader.adapters.base.capabilities import AdapterCapabilities
from trader.adapters.base.interface import ReadDiagnostics, UnknownValue
from trader.adapters.base.transport import (
    HttpTransport,
    RequestSigner,
    Secret,
    SigningKey,
)
from trader.adapters.binance.budget import BudgetSnapshot, WeightBudget
from trader.adapters.binance.client import ReadClient, local_outcome
from trader.adapters.binance.endpoints import (
    ACCOUNT,
    ACCOUNT_CONFIG,
    API_RESTRICTIONS,
    BALANCE,
    COMMISSION_RATE,
    EXCHANGE_INFO,
    MULTI_ASSETS_MODE,
    POSITION_MODE,
    POSITION_RISK,
    SERVER_TIME,
    SYMBOL_CONFIG,
    SYMBOL_PARAM,
    WORKING_ALGO_ORDERS,
    WORKING_ORDERS,
    HostKind,
    ReadEndpoint,
)
from trader.adapters.binance.models import (
    CommissionRate,
    ExchangeInfoReport,
    MultiAssetsMode,
    PositionMode,
    UnknownEnumValue,
)
from trader.adapters.binance.parse_account import (
    parse_account,
    parse_account_config,
    parse_api_restrictions,
    parse_balances,
    parse_commission_rate,
    parse_multi_assets_mode,
    parse_position_mode,
    parse_positions,
    parse_symbol_configs,
)
from trader.adapters.binance.parse_market import parse_exchange_info, parse_server_time
from trader.adapters.binance.parse_orders import (
    combine_working_orders,
    parse_algo_orders,
    parse_orders,
)
from trader.adapters.binance.parsing import ParseContext, ParseFailure
from trader.adapters.binance.settings import BinanceReadSettings
from trader_domain.clock import (
    NS_PER_MS,
    Clock,
    ClockOffsetEstimator,
    ClockOffsetUnavailableError,
    OffsetEstimate,
    TimeSourceError,
)
from trader_domain.exchange_models import (
    AccountConfig,
    AccountSnapshot,
    ApiRestrictions,
    Balance,
    ExchangeInfo,
    Position,
    RateLimitInterval,
    RateLimitType,
    Symbol,
    SymbolConfig,
    WorkingOrders,
)
from trader_domain.outcomes import (
    ClassifiedOutcome,
    ExchangeReadError,
    OutcomeClass,
)

VENUE: Final = "BINANCE_USDM"
CLIENT_ID_RULE: Final = r"^[\.A-Z\:/a-z0-9_-]{1,36}$"
"""BX-ORD-03: the regex of ``newClientOrderId`` and ``clientAlgoId`` (declared, not used here)."""

RULE_ADAPTER_CLOSED: Final = "local:adapter_closed"
RULE_NO_USABLE_OFFSET: Final = "local:no_usable_clock_offset"
RULE_PARSE_PREFIX: Final = "parse:"

OP_SERVER_TIME: Final = SERVER_TIME.name
OP_EXCHANGE_INFO: Final = EXCHANGE_INFO.name
OP_ACCOUNT: Final = "account_snapshot"
OP_BALANCES: Final = "balances"
OP_POSITIONS: Final = "positions"
OP_WORKING_ORDERS: Final = "open_orders"
OP_ACCOUNT_CONFIG: Final = ACCOUNT_CONFIG.name
OP_SYMBOL_CONFIG: Final = SYMBOL_CONFIG.name
OP_PERMISSIONS: Final = "api_permissions"
OP_POSITION_MODE: Final = POSITION_MODE.name
OP_MULTI_ASSETS_MODE: Final = MULTI_ASSETS_MODE.name
OP_COMMISSION_RATE: Final = COMMISSION_RATE.name

SYMBOL_EXTRA_CHARS: Final = "_-"
"""Besides letters and digits, a symbol sent in a request may hold these (BX-ENV-07)."""
_SYMBOL: Final = TypeAdapter(Symbol)


@dataclass(frozen=True, slots=True, repr=False)
class ReadCredentials:
    """The key material of a read adapter: a signing key and the API key, both opaque.

    The signing key signs and never shows the key (``SigningKey``); the API key is a ``Secret``
    that prints as ``***``. Build them from the Vault: ``Base64SigningKey(vault_signer)`` and
    ``Secret.from_bytes(vault_secret.reveal())`` (docs of ``trader.adapters.base.transport``).
    """

    signing_key: SigningKey
    api_key: Secret

    def __repr__(self) -> str:
        """No key material, not even the type of the key."""
        return "ReadCredentials(***)"


def _checked_symbol(symbol: str) -> str:
    """``symbol`` if it is a valid exchange symbol; nothing is sent for an invalid one.

    Stricter than the response models: a symbol sent to the exchange is letters, digits (also
    non-ASCII ones, BX-ENV-07), ``_`` or ``-``, so that no character with a meaning in a query
    string ever travels, whatever the percent-encoding does with it.

    Raises:
        ValueError: the text is not such a symbol of at most 64 characters.
    """
    try:
        checked = _SYMBOL.validate_python(symbol, strict=True)
    except ValidationError:
        raise ValueError("not a valid exchange symbol") from None
    if not all(char.isalnum() or char in SYMBOL_EXTRA_CHARS for char in checked):
        raise ValueError("not a valid exchange symbol")
    return checked


class _TimeProbe:
    """The ``AsyncTimeSource`` the estimator measures: one unsigned ``GET /fapi/v1/time``."""

    def __init__(self, read_time: Callable[[], Awaitable[int]]) -> None:
        self._read_time = read_time
        self.last_error: ExchangeReadError | None = None

    async def server_time_ms(self) -> int:
        """One raw reading of the exchange clock (BX-TIME-03)."""
        try:
            return await self._read_time()
        except ExchangeReadError as error:
            self.last_error = error
            # A rate limit or a ban asks the round to stop; other failures let it try again.
            raise TimeSourceError(
                str(error), abort_round=error.outcome.outcome_class is OutcomeClass.RATE_LIMITED
            ) from None


class BinanceAdapter:
    """``ExchangeAdapter`` for Binance USD-M Futures, read side. See the module docstring."""

    def __init__(
        self,
        settings: BinanceReadSettings,
        transport: HttpTransport,
        clock: Clock,
        *,
        credentials: ReadCredentials | None = None,
        estimator: ClockOffsetEstimator | None = None,
    ) -> None:
        """Create the adapter. It makes no request until a method is called.

        ``credentials`` None builds a PUBLIC adapter: time, offset and exchange info work; every
        signed read raises ``ExchangeReadError`` (AUTH_OR_CLOCK) without sending anything.
        ``estimator`` lets the caller share the clock estimator (for example with ``Sys``); the
        adapter then signs with the same offset the rest of the program uses.
        """
        self._settings = settings
        self._transport = transport
        self._clock = clock
        self._estimator = (
            estimator
            if estimator is not None
            else ClockOffsetEstimator(clock, settings.clock_policy)
        )
        self._signer = (
            None
            if credentials is None
            else RequestSigner(
                credentials.signing_key,
                credentials.api_key,
                self._estimator,
                settings.recv_window_ms,
            )
        )
        self._budgets: Mapping[HostKind, WeightBudget] = MappingProxyType(
            {
                HostKind.FUTURES: WeightBudget(
                    clock,
                    limit_per_minute=settings.ip_weight_limit_per_minute,
                    non_protect_fraction=settings.ip_weight_fraction,
                ),
                HostKind.SPOT: WeightBudget(
                    clock,
                    limit_per_minute=settings.spot_weight_limit_per_minute,
                    non_protect_fraction=settings.ip_weight_fraction,
                ),
            }
        )
        self._client = ReadClient(
            settings=settings,
            transport=transport,
            budgets=self._budgets,
            signer=self._signer,
            on_clock_refused=self._estimator.invalidate,
        )
        self._connected = False
        self._closed = False
        self._info_report: ExchangeInfoReport | None = None
        self._diagnostics: dict[str, tuple[UnknownEnumValue, ...]] = {}

    # -- session -----------------------------------------------------------------------------

    @property
    def capabilities(self) -> AdapterCapabilities:
        """Binance USD-M, read only: Algo Service, separate conditional store (BX-ALG-01)."""
        return AdapterCapabilities(
            venue=VENUE,
            algo_orders=True,
            separate_conditional_store=True,
            permission_read=self._settings.spot_origin is not None,
            client_id_rule=CLIENT_ID_RULE,
        )

    async def connect(self) -> None:
        """Measure the clock offset once (BX-DC-10) when ``sync_clock_on_connect`` is set.

        Idempotent: after one success a second call does nothing. No order, no stream.

        Raises:
            ExchangeReadError: the exchange clock could not be read, or no usable offset came out.
        """
        self._require_open(OP_SERVER_TIME)
        if self._connected:
            return
        if self._settings.sync_clock_on_connect:
            estimate = await self.server_time_offset()
            if not estimate.usable_for_signing:
                raise ExchangeReadError(
                    OP_SERVER_TIME,
                    local_outcome(OutcomeClass.AUTH_OR_CLOCK, RULE_NO_USABLE_OFFSET),
                )
        self._connected = True

    async def close(self) -> None:
        """Close the transport. Idempotent. Later reads raise ``ExchangeReadError``."""
        self._closed = True
        self._connected = False
        await self._transport.aclose()

    # -- public reads ------------------------------------------------------------------------

    async def server_time_ms(self) -> int:
        """The raw exchange time in milliseconds (``GET /fapi/v1/time``, weight 1, BX-TIME-03)."""
        payload = await self._get(SERVER_TIME)
        return self._parse(OP_SERVER_TIME, lambda: parse_server_time(payload))

    async def server_time_offset(self) -> OffsetEstimate:
        """Measure a round against the exchange clock and return the estimate (BX-DC-10).

        The estimator probes ``GET /fapi/v1/time`` ``sample_count`` times and keeps the sample
        with the smallest round trip. If no probe succeeded and a reason is known, the last
        ``ExchangeReadError`` is raised (a failed read is not an empty estimate).

        The transport opens a new connection for every request (AR-D-06), so each measured round
        trip contains DNS, TCP and TLS set-up that happens BEFORE the exchange reads its clock.
        That biases the offset toward "exchange ahead" by half the set-up time and widens the
        uncertainty, which is why the estimator judges the alarm on offset plus uncertainty
        (``OffsetReason.OFFSET_UNRESOLVED``). Timing only the request, once the transport reports
        when the request was written, would shrink both (open: review finding F1, part 1).

        Raises:
            ExchangeReadError: no probe produced a sample and the exchange could not be read.
        """
        self._require_open(OP_SERVER_TIME)
        probe = _TimeProbe(self._raw_server_time)
        report = await self._estimator.measure_round_async(probe)
        if report.accepted == 0 and probe.last_error is not None:
            raise probe.last_error
        return report.estimate

    async def exchange_info(self) -> ExchangeInfo:
        """Instruments, filters and rate limits (``GET /fapi/v1/exchangeInfo``, weight 1).

        Symbols that cannot be parsed and are not TRADING are skipped and reported by
        ``exchange_info_report``; a TRADING symbol that cannot be parsed fails the whole read.
        The REQUEST_WEIGHT limit per minute of the answer becomes the budget's pool size.
        """
        payload = await self._get(EXCHANGE_INFO)
        ctx = self._context()
        parsed = self._parse(OP_EXCHANGE_INFO, lambda: parse_exchange_info(payload, ctx))
        adopted = self._adopt_weight_limit(parsed.info)
        self._info_report = ExchangeInfoReport(
            symbol_count=len(parsed.info.symbols),
            skipped=parsed.skipped,
            unknown_values=tuple(ctx.unknown),
            info_lag_ms=self._info_lag_ms(parsed.info),
            weight_limit_adopted=adopted,
        )
        self._diagnostics[OP_EXCHANGE_INFO] = tuple(ctx.unknown)
        return parsed.info

    # -- signed reads ------------------------------------------------------------------------

    async def account_snapshot(self) -> AccountSnapshot:
        """Totals and assets (``GET /fapi/v3/account``, weight 5, BX-ACC-07)."""
        payload = await self._get(ACCOUNT)
        ctx = self._context()
        return self._parsed_with(OP_ACCOUNT, ctx, lambda: parse_account(payload, ctx))

    async def balances(self) -> tuple[Balance, ...]:
        """Per-asset balances (``GET /fapi/v3/balance``, weight 5, BX-ACC-07)."""
        payload = await self._get(BALANCE)
        return self._parse(OP_BALANCES, lambda: parse_balances(payload))

    async def positions(self) -> tuple[Position, ...]:
        """Positions (``GET /fapi/v3/positionRisk``, weight 5, BX-ACC-06).

        Rows with a zero quantity are symbols that have only an open order; ``is_open`` tells them
        apart. An empty tuple is what the exchange reported; a failed read raises.
        """
        payload = await self._get(POSITION_RISK)
        ctx = self._context()
        return self._parsed_with(OP_POSITIONS, ctx, lambda: parse_positions(payload, ctx))

    async def open_orders(self, symbol: str | None = None) -> WorkingOrders:
        """Working orders of BOTH stores, merged (BX-DC-06, BX-ALG-11).

        Reads ``GET /fapi/v1/openAlgoOrders`` FIRST and then ``GET /fapi/v1/openOrders``, one after
        the other (each over its own connection, so some time passes between them), so that a
        refusal of the first stops the second. Weight 1 per store with a symbol, 40 per store
        without (BX section 4.2, BX-DC-12: not for loops). If either store cannot be read or
        parsed the call raises; it never returns one store alone.

        Why the algo store comes first (F3): a conditional order that triggers becomes an ordinary
        order (BX-ALG-10), so it MOVES from the algo store to the normal store. If a stop triggers
        between the two reads, reading the normal store first and the algo store second sees it in
        NEITHER (the normal store before it arrived, the algo store after it left) and a protection
        check would call a protected position unprotected at the very moment the stop fires. In
        this order the same race gives the order in BOTH stores, never in neither. The two lists
        are separate sets keyed by ``(kind, id)`` (EX-RV-03) and are not deduplicated across kinds:
        an order seen in both is reconciled by ``actual_order_id`` and ``client_algo_id`` when the
        algo snapshot carries them, and is never dropped.

        Raises:
            ValueError: ``symbol`` is not a valid exchange symbol (nothing is sent).
            ExchangeReadError: a store could not be read.
        """
        params = self._symbol_params(symbol)
        algo_payload = await self._get(WORKING_ALGO_ORDERS, params)
        normal_payload = await self._get(WORKING_ORDERS, params)
        ctx = self._context()

        def combine() -> WorkingOrders:
            return combine_working_orders(
                parse_orders(normal_payload, ctx),
                parse_algo_orders(algo_payload, ctx),
                symbol_scope=symbol,
                ctx=ctx,
            )

        return self._parsed_with(OP_WORKING_ORDERS, ctx, combine)

    async def account_config(self) -> AccountConfig:
        """Account flags and modes (``GET /fapi/v1/accountConfig``, weight 5, BX-ACC-10).

        ``can_withdraw`` is carried but proves nothing about the key (BX-SEC-06).
        """
        payload = await self._get(ACCOUNT_CONFIG)
        return self._parse(OP_ACCOUNT_CONFIG, lambda: parse_account_config(payload))

    async def symbol_config(self, symbol: str | None = None) -> tuple[SymbolConfig, ...]:
        """Margin type and leverage (``GET /fapi/v1/symbolConfig``, weight 5, BX-ACC-03)."""
        payload = await self._get(SYMBOL_CONFIG, self._symbol_params(symbol))
        ctx = self._context()
        return self._parsed_with(OP_SYMBOL_CONFIG, ctx, lambda: parse_symbol_configs(payload, ctx))

    async def api_permissions(self) -> ApiRestrictions:
        """Restrictions of the API key (``GET /sapi/v1/account/apiRestrictions``, BX-SEC-05).

        Spot host, signed, weight 1. Whether a futures-only key may call it, what each flag means
        and which rate pool it uses are REQUIRES_VERIFICATION (BX-PROBE-15): a refusal raises and is
        never read as "no permissions", and an absent flag stays None (not False).
        """
        payload = await self._get(API_RESTRICTIONS)
        return self._parse(OP_PERMISSIONS, lambda: parse_api_restrictions(payload))

    # -- reads beyond the Protocol (preflight, BX-DC-13) --------------------------------------

    async def position_mode(self) -> PositionMode:
        """Hedge or one-way (``GET /fapi/v1/positionSide/dual``, weight 30, BX-ACC-01)."""
        payload = await self._get(POSITION_MODE)
        return self._parse(OP_POSITION_MODE, lambda: parse_position_mode(payload))

    async def multi_assets_mode(self) -> MultiAssetsMode:
        """Asset mode (``GET /fapi/v1/multiAssetsMargin``, weight 30, BX-ACC-02)."""
        payload = await self._get(MULTI_ASSETS_MODE)
        return self._parse(OP_MULTI_ASSETS_MODE, lambda: parse_multi_assets_mode(payload))

    async def commission_rate(self, symbol: str) -> CommissionRate:
        """Maker and taker rates of ``symbol`` (``GET /fapi/v1/commissionRate``, weight 20).

        The response keys are NOT DOCUMENTED in binance.md (BX-ACC-11); see ``parse_account``.

        Raises:
            ValueError: ``symbol`` is not a valid exchange symbol (nothing is sent).
        """
        payload = await self._get(COMMISSION_RATE, self._symbol_params(symbol))
        return self._parse(OP_COMMISSION_RATE, lambda: parse_commission_rate(payload))

    # -- state that needs no request -----------------------------------------------------------

    def clock_estimate(self) -> OffsetEstimate:
        """The clock estimate as of now. No request."""
        return self._estimator.estimate()

    def budget_snapshots(self) -> Mapping[HostKind, BudgetSnapshot]:
        """The weight budget of each host. No request."""
        return {host: budget.snapshot() for host, budget in self._budgets.items()}

    def exchange_info_report(self) -> ExchangeInfoReport | None:
        """How the last ``exchange_info`` read went, or None before the first one."""
        return self._info_report

    def read_diagnostics(self) -> Mapping[str, tuple[UnknownEnumValue, ...]]:
        """Enumeration values this code did not know, per operation, from its latest read."""
        return dict(self._diagnostics)

    def diagnostics(self) -> ReadDiagnostics:
        """What the latest reads noticed, in the venue-neutral form of ``DiagnosticsSource``.

        The unknown values of ``read_diagnostics`` (BX-DC-18) and the age, the skipped symbols of
        the last listing (``exchange_info_report``) in one value that ``ctl`` and the preflight can
        read through the Protocol, so that a stale listing or a changed API is shown to the person
        who runs the command (review finding F5). No request.
        """
        report = self._info_report
        return ReadDiagnostics(
            info_lag_ms=None if report is None else report.info_lag_ms,
            skipped_symbols=() if report is None else tuple(item.symbol for item in report.skipped),
            unknown_values=tuple(
                UnknownValue(operation, item.field, item.value)
                for operation, items in sorted(self._diagnostics.items())
                for item in items
            ),
        )

    # -- internals ---------------------------------------------------------------------------

    def _require_open(self, operation: str) -> None:
        if self._closed:
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.RETRYABLE_FAILURE, RULE_ADAPTER_CLOSED)
            )

    async def _get(
        self, endpoint: ReadEndpoint, params: tuple[tuple[str, str], ...] = ()
    ) -> object:
        self._require_open(endpoint.name)
        return await self._client.get(endpoint, params)

    async def _raw_server_time(self) -> int:
        return await self.server_time_ms()

    @staticmethod
    def _symbol_params(symbol: str | None) -> tuple[tuple[str, str], ...]:
        if symbol is None:
            return ()
        return ((SYMBOL_PARAM, _checked_symbol(symbol)),)

    def _as_of_ns(self) -> int:
        """Host UTC corrected by the measured offset; plain host UTC when none is known (GL 0.5)."""
        try:
            return self._estimator.corrected_utc_ns()
        except ClockOffsetUnavailableError:
            return self._clock.now_utc_ns()

    def _context(self) -> ParseContext:
        return ParseContext(as_of_utc_ns=self._as_of_ns())

    def _parse[T](self, operation: str, build: Callable[[], T]) -> T:
        try:
            return build()
        except ParseFailure as failure:
            raise ExchangeReadError(
                operation,
                ClassifiedOutcome(OutcomeClass.INDETERMINATE, f"{RULE_PARSE_PREFIX}{failure}", 200),
            ) from None

    def _parsed_with[T](self, operation: str, ctx: ParseContext, build: Callable[[], T]) -> T:
        result = self._parse(operation, build)
        self._diagnostics[operation] = tuple(ctx.unknown)
        return result

    def _adopt_weight_limit(self, info: ExchangeInfo) -> int | None:
        for limit in info.rate_limits:
            if (
                limit.rate_limit_type is RateLimitType.REQUEST_WEIGHT
                and limit.interval is RateLimitInterval.MINUTE
                and limit.interval_num == 1
            ):
                self._budgets[HostKind.FUTURES].adopt_limit(limit.limit)
                return limit.limit
        return None

    def _info_lag_ms(self, info: ExchangeInfo) -> int | None:
        """Exchange time now minus ``exchangeInfo.serverTime``; None without a usable offset."""
        if info.server_time_ms is None:
            return None
        try:
            now_ms = self._estimator.corrected_utc_ns() // NS_PER_MS
        except ClockOffsetUnavailableError:
            return None
        return now_ms - info.server_time_ms
