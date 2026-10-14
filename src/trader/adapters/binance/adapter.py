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
listed by ``read_diagnostics`` (BX-DC-18); ``diagnostics`` hands them, with the stamp age of the
listing, the skipped symbols and the skipped book rows, to the commands through the optional
``DiagnosticsSource`` protocol.

One read goes to another host of the same exchange: ``coin_m_holdings`` asks the COIN-M host
(``/dapi/``) for the positions and working orders of the COIN-M side, because position mode is
shared with USD-M and the preflight needs that side flat (``BX-DC-13.coinm_flat``). It is signed
with the same key and charged to the same weight pool (USD-M and COIN-M share one, binance.md fact
9); it writes nothing and the program does not trade COIN-M. The budgets can be made outside and
handed in (``default_budgets``, the ``budgets`` argument): since Phase 3 the composition root shares
the very same objects with the market client (``BinanceMarketClient``), so one pool pays for every
read of the program.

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
    HttpSession,
    HttpTransport,
    RequestRefusedError,
    RequestSigner,
    Secret,
    SessionTransport,
    SigningKey,
)
from trader.adapters.binance.budget import BudgetSnapshot, WeightBudget
from trader.adapters.binance.client import ReadClient, local_outcome
from trader.adapters.binance.endpoints import (
    ACCOUNT,
    ACCOUNT_CONFIG,
    API_RESTRICTIONS,
    API_TRADING_STATUS,
    BALANCE,
    BOOK_TICKER,
    COIN_M_OPEN_ORDERS,
    COIN_M_POSITION_RISK,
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
    parse_api_trading_status,
    parse_balances,
    parse_commission_rate,
    parse_multi_assets_mode,
    parse_position_mode,
    parse_positions,
    parse_symbol_configs,
)
from trader.adapters.binance.parse_coin_m import parse_coin_m_holdings
from trader.adapters.binance.parse_market import (
    parse_book_tickers,
    parse_exchange_info,
    parse_server_time,
)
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
    ApiTradingStatus,
    Balance,
    BookTickers,
    CoinMHoldings,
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
OP_BOOK_TICKERS: Final = BOOK_TICKER.name
OP_ACCOUNT: Final = "account_snapshot"
OP_BALANCES: Final = "balances"
OP_POSITIONS: Final = "positions"
OP_WORKING_ORDERS: Final = "open_orders"
OP_ACCOUNT_CONFIG: Final = ACCOUNT_CONFIG.name
OP_SYMBOL_CONFIG: Final = SYMBOL_CONFIG.name
OP_PERMISSIONS: Final = "api_permissions"
OP_TRADING_STATUS: Final = API_TRADING_STATUS.name
OP_POSITION_MODE: Final = POSITION_MODE.name
OP_MULTI_ASSETS_MODE: Final = MULTI_ASSETS_MODE.name
OP_COMMISSION_RATE: Final = COMMISSION_RATE.name
OP_COIN_M_HOLDINGS: Final = "coin_m_holdings"

SYMBOL_EXTRA_CHARS: Final = "_-"
"""Besides letters and digits, a symbol sent in a request may hold these (BX-ENV-07)."""
_SYMBOL: Final = TypeAdapter(Symbol)


def default_budgets(settings: BinanceReadSettings, clock: Clock) -> Mapping[HostKind, WeightBudget]:
    """The weight budgets of a read adapter: one per pool, USD-M and COIN-M sharing ONE object.

    USD-M and COIN-M share ONE IP weight pool (binance.md fact 9, V): the COIN-M host gets the very
    same budget object as the futures host, so a request to either is charged to the same window,
    and a 429, a ban or a used-weight header seen on one is seen by both. The composition root
    builds this mapping once and hands the SAME objects to the ``BinanceAdapter`` and to the market
    client (``BinanceMarketClient``), so that every read of the program is paid from one pool
    (Phase 3, decision D11 and task T8).
    """
    futures_budget = WeightBudget(
        clock,
        limit_per_minute=settings.ip_weight_limit_per_minute,
        non_protect_fraction=settings.ip_weight_fraction,
    )
    return MappingProxyType(
        {
            HostKind.FUTURES: futures_budget,
            HostKind.SPOT: WeightBudget(
                clock,
                limit_per_minute=settings.spot_weight_limit_per_minute,
                non_protect_fraction=settings.ip_weight_fraction,
            ),
            HostKind.COIN_M: futures_budget,
        }
    )


def _checked_budgets(budgets: Mapping[HostKind, WeightBudget]) -> Mapping[HostKind, WeightBudget]:
    """``budgets`` as an immutable mapping if it holds a budget for every host and one pool.

    Raises:
        ValueError: a host has no budget, or the COIN-M host does not share the futures budget.
    """
    if set(budgets) != set(HostKind):
        raise ValueError("budgets must hold exactly one budget for every host kind")
    if budgets[HostKind.COIN_M] is not budgets[HostKind.FUTURES]:
        raise ValueError("USD-M and COIN-M share one weight pool: use the same budget object")
    return MappingProxyType(dict(budgets))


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

    async def warm_up(self) -> None:
        """Take one reading and throw it away: it is never a sample (BX-DC-10).

        It opens the connection of the probe session, so that the connection set-up is not inside
        the round trip of any sample. A rate limit ends the round with its real cause. Any other
        failure is left to the round: the session opens a new connection for the next request, and
        that probe is simply a wider sample.
        """
        try:
            await self._read_time()
        except ExchangeReadError as error:
            self.last_error = error
            if error.outcome.outcome_class is OutcomeClass.RATE_LIMITED:
                raise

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
        budgets: Mapping[HostKind, WeightBudget] | None = None,
    ) -> None:
        """Create the adapter. It makes no request until a method is called.

        ``credentials`` None builds a PUBLIC adapter: time, offset and exchange info work; every
        signed read raises ``ExchangeReadError`` (AUTH_OR_CLOCK) without sending anything.
        ``estimator`` lets the caller share the clock estimator (for example with ``Sys``); the
        adapter then signs with the same offset the rest of the program uses. ``budgets`` lets the
        composition root share the weight budgets (``default_budgets``) with the market client, so
        that one pool pays for every read; None makes the adapter's own, as before.

        Raises:
            ValueError: ``budgets`` lacks a host, or its COIN-M budget is not the futures budget.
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
        self._budgets: Mapping[HostKind, WeightBudget] = (
            default_budgets(settings, clock) if budgets is None else _checked_budgets(budgets)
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
        self._skipped_book_rows: tuple[str, ...] = ()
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
        return await self._read_server_time(None)

    async def server_time_offset(self) -> OffsetEstimate:
        """Measure a round against the exchange clock and return the estimate (BX-DC-10).

        The estimator probes ``GET /fapi/v1/time`` ``sample_count`` times and keeps the sample
        with the smallest round trip. If no probe succeeded and a reason is known, the last
        ``ExchangeReadError`` is raised (a failed read is not an empty estimate).

        The probes share ONE kept connection when the transport can give one (an ``HttpSession``,
        AR-D-06): a throw-away warm-up request opens it, and the samples are taken on it, so no
        sample round trip contains DNS, TCP and TLS set-up (from the user's PC that was about
        45 ms of a 291 ms round trip). Each sample is still timed by the estimator around the whole
        request, from before the request is built to after the answer is parsed, so the interval
        of a sample contains the moment the exchange read its clock whatever the connection did:
        a connection that drops in the round is replaced for the next request, and that probe is a
        cold sample, simply a wider one. A transport without sessions probes as before, one new
        connection per request, and the alarm is judged on offset plus uncertainty either way
        (``OffsetReason.OFFSET_UNRESOLVED``). What remains is the round trip itself, the distance
        to the exchange.

        Raises:
            ExchangeReadError: no probe produced a sample and the exchange could not be read.
        """
        self._require_open(OP_SERVER_TIME)
        session = self._open_probe_session()
        try:
            probe = _TimeProbe(lambda: self._read_server_time(session))
            if session is not None:
                await probe.warm_up()
            report = await self._estimator.measure_round_async(probe)
        finally:
            if session is not None:
                await session.aclose()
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

    async def book_tickers(self) -> BookTickers:
        """Best bid and ask of every symbol (``GET /fapi/v1/ticker/bookTicker``, weight 5).

        Public, no symbol: one row per symbol the exchange is matching now. It is the live side
        of the cross-check of the listing (``exchangeInfo`` can be a copy). A row that cannot be
        parsed is left out and named in ``diagnostics``; an answer with no usable row, or that is
        not an array, raises. The weight (5) is charged to the same futures budget as every read;
        the used-weight header of this endpoint is documented as inaccurate and is not adopted.
        """
        self._skipped_book_rows = ()
        payload = await self._get(BOOK_TICKER)
        parsed = self._parse(OP_BOOK_TICKERS, lambda: parse_book_tickers(payload, self._as_of_ns()))
        self._skipped_book_rows = parsed.skipped
        return parsed.book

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

    async def api_trading_status(self, symbol: str | None = None) -> ApiTradingStatus:
        """Trading locks and cooling-offs (``GET /fapi/v1/apiTradingStatus``, BX-ACC-10).

        Signed, weight 1 with a symbol and 10 without (every symbol and ``ACCOUNT``). The model
        says which entries are locked or have a recovery still ahead; an empty result is what the
        exchange reported, and a refusal or an answer of another shape raises: a failed read is
        never "no lock".

        Raises:
            ValueError: ``symbol`` is not a valid exchange symbol (nothing is sent).
            ExchangeReadError: the read was refused, failed, or has a shape this code does not know.
        """
        payload = await self._get(API_TRADING_STATUS, self._symbol_params(symbol))
        ctx = self._context()
        return self._parsed_with(
            OP_TRADING_STATUS, ctx, lambda: parse_api_trading_status(payload, ctx)
        )

    # -- reads beyond the Protocol (preflight, BX-DC-13) --------------------------------------
    #
    # ``position_mode``, ``multi_assets_mode`` and ``commission_rate`` are extras of this class.
    # ``coin_m_holdings`` is the one extra the preflight uses: it is the ``CoinMSource`` Protocol
    # of ``trader.adapters.base.interface`` (COIN-M is a Binance concept, so it is not part of the
    # venue-neutral ``ExchangeAdapter``).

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

    async def coin_m_holdings(self) -> CoinMHoldings:
        """Positions and working orders of the COIN-M side (BX-ACC-01, BX-DC-13): two signed GETs.

        ``GET /dapi/v1/openOrders`` without a symbol (weight 40) and then ``GET
        /dapi/v1/positionRisk`` without a margin asset or a pair (weight 5, measured), 45 in all,
        charged to the ONE weight pool that USD-M and COIN-M share (fact 9 of binance.md). The
        same key signs; the host is ``settings.coin_m_origin``. It is the only COIN-M code in the
        program and it only reads.

        Why the orders come first (the reasoning of ``open_orders`` again): an order that fills
        between the two reads is then seen as an order in the first and as a position in the
        second, never in neither. In the other order the same race would show an empty side at the
        very moment it is not. A refusal of the first call also stops the second, so a key that
        may not read COIN-M costs 40 and not 45.

        Whether the key may read COIN-M at all (does "Enable Futures" cover it?) is answered by
        this read (BX-PROBE-23): a refusal raises, and is never an empty result.

        Raises:
            ExchangeReadError: the COIN-M host is not configured, a call was refused or failed, or
                an answer is not the array of rows described in ``parse_coin_m``.
        """
        orders_payload = await self._get(COIN_M_OPEN_ORDERS)
        positions_payload = await self._get(COIN_M_POSITION_RISK)
        ctx = self._context()
        return self._parsed_with(
            OP_COIN_M_HOLDINGS,
            ctx,
            lambda: parse_coin_m_holdings(positions_payload, orders_payload, ctx),
        )

    # -- state that needs no request -----------------------------------------------------------

    def clock_estimate(self) -> OffsetEstimate:
        """The clock estimate as of now. No request."""
        return self._estimator.estimate()

    def budget_snapshots(self) -> Mapping[HostKind, BudgetSnapshot]:
        """The weight budget of each host. No request.

        ``COIN_M`` and ``FUTURES`` show the same snapshot: they are one pool.
        """
        return {host: budget.snapshot() for host, budget in self._budgets.items()}

    def exchange_info_report(self) -> ExchangeInfoReport | None:
        """How the last ``exchange_info`` read went, or None before the first one."""
        return self._info_report

    def read_diagnostics(self) -> Mapping[str, tuple[UnknownEnumValue, ...]]:
        """Enumeration values this code did not know, per operation, from its latest read."""
        return dict(self._diagnostics)

    def diagnostics(self) -> ReadDiagnostics:
        """What the latest reads noticed, in the venue-neutral form of ``DiagnosticsSource``.

        The unknown values of ``read_diagnostics`` (BX-DC-18), the stamp age and the skipped symbols
        of the last listing (``exchange_info_report``) and the book rows that were left out, in one
        value that ``ctl`` and the preflight can read through the Protocol, so that a changed API
        is shown to the person who runs the command (review finding F5). No request.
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
            skipped_book_rows=self._skipped_book_rows,
        )

    # -- internals ---------------------------------------------------------------------------

    def _require_open(self, operation: str) -> None:
        if self._closed:
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.RETRYABLE_FAILURE, RULE_ADAPTER_CLOSED)
            )

    async def _get(
        self,
        endpoint: ReadEndpoint,
        params: tuple[tuple[str, str], ...] = (),
        *,
        via: HttpSession | None = None,
    ) -> object:
        self._require_open(endpoint.name)
        return await self._client.get(endpoint, params, via=via)

    async def _read_server_time(self, session: HttpSession | None) -> int:
        payload = await self._get(SERVER_TIME, via=session)
        return self._parse(OP_SERVER_TIME, lambda: parse_server_time(payload))

    def _open_probe_session(self) -> HttpSession | None:
        """A session to the futures host for the clock probes, or None if the transport has none.

        None is not an error: the probes then use one connection each, which is slower and
        sound. A refused origin is left to the first probe, which is refused the same way.
        """
        if not isinstance(self._transport, SessionTransport):
            return None
        try:
            return self._transport.open_session(self._settings.futures_origin)
        except RequestRefusedError:
            return None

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
