"""Fakes, builders and a command runner shared by the ctl and preflight tests.

Every exchange value is SYNTHETIC: it reuses the hand-typed builders of
``tests.unit.exchange_core.support`` (shaped after research/binance.md, no number captured from an
exchange). Nothing here talks to a network, a Vault of the user or the host clock.
"""

import io
import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from tests.unit.exchange_core.support import (
    AS_OF_NS,
    SYNTHETIC_TIME_MS,
    account_config_fields,
    account_fields,
    make_balance,
    make_book,
    make_coin_m_holdings,
    make_indicator,
    make_instrument,
    make_trading_status,
    restrictions_fields,
    symbol_config_fields,
)
from tests.unit.vault.support import STEP_1B_NS, FakeConsole
from trader.adapters.base.capabilities import AdapterCapabilities
from trader.admin.ctl import app
from trader.admin.ctl.wiring import KeyNotReadyError, ReadKeyInfo
from trader.admin.vault.commands import CommandContext
from trader.admin.vault.memory import InMemoryVault
from trader.admin.vault.vault import Vault
from trader.store.grade import SqliteGrade, SqliteGradeRecord
from trader.sys.preflight.facts import ExchangeFacts, ReadFailure
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetEstimator,
    ClockOffsetState,
    FakeAsyncTimeSource,
    FakeProbe,
    FakeTimeSource,
    ManualClock,
    OffsetEstimate,
)
from trader_domain.exchange_models import (
    AccountConfig,
    AccountSnapshot,
    AlgoOrder,
    ApiRestrictions,
    ApiTradingStatus,
    Balance,
    BookTickers,
    CoinMHoldings,
    ExchangeInfo,
    Order,
    Position,
    SymbolConfig,
    WorkingOrders,
)
from trader_domain.key_model import ExchangeKeyModel

LABEL = "binance_read"
FINGERPRINT = "ab" * 32
NO_READ_IN_PHASE_2: frozenset[str] = frozenset()
"""The mandatory checks of BX-DC-13 that Phase 2 has no read for: none is left. ``apiTradingStatus``
and the COIN-M side were such checks until their reads existed (``BX-DC-13.api_trading_status``,
``BX-DC-13.coinm_flat``); the name stays so that a test says "nothing is unread" in one place."""
LEVERAGE_CHECK = "BX-DC-13.leverage_cap"
"""Judged against the limit set's caps by ``exchange status`` (Phase 4 plan R13), or against
``--max-leverage``; UNKNOWN only in a report built with neither (``StatusOptions()`` alone)."""
COIN_M_CHECK = "BX-DC-13.coinm_flat"
"""The COIN-M side is flat (two signed reads on the COIN-M host, BX-ACC-01)."""
_UNKNOWN_LINE = re.compile(r"^\s*\[UNKNOWN\]\s+(\S+)", re.MULTILINE)
PROBE_MS = 5
"""One-way latency of a scripted time probe, in milliseconds (SYNTHETIC)."""
MONOTONIC_START_NS = NS_PER_S


def unknown_check_ids(report_text: str) -> frozenset[str]:
    """The ids of the checks that a printed report shows as ``[UNKNOWN]``."""
    return frozenset(_UNKNOWN_LINE.findall(report_text))


def sqlite_record(grade: SqliteGrade = SqliteGrade.PASS) -> SqliteGradeRecord:
    """A synthetic SQLite grade record."""
    return SqliteGradeRecord(
        version="3.51.3",
        grade=grade,
        label=None if grade is SqliteGrade.PASS else "WAL_RESET_EXPOSURE",
        fixed_release=grade is SqliteGrade.PASS,
        planned_writers_per_file=1,
        invariants=(),
        reasons=(f"synthetic grade {grade.value}",),
        ts_utc_ns=STEP_1B_NS,
    )


class ScenarioAdapter:
    """A synthetic ``ExchangeAdapter``: a clean read-only account, failure injection, a call log.

    ``errors`` maps a method name to the exception that every call of it raises. ``calls`` lists
    every method that was entered, in order. The defaults describe an account that passes every
    check: one-way, single-asset, isolated on BTCUSDT and ETHUSDT, no position, no working order,
    a read key with every transfer and trading flag explicitly false.
    """

    def __init__(self, clock: ManualClock, *, true_offset_ns: int = 0) -> None:
        """Create the adapter around a manual clock and a scripted exchange clock."""
        self.clock = clock
        probe = FakeProbe(uplink_ns=PROBE_MS * NS_PER_MS, downlink_ns=PROBE_MS * NS_PER_MS)
        self._time = FakeTimeSource(clock, true_offset_ns=true_offset_ns, probes=(probe,))
        self._estimator = ClockOffsetEstimator(clock)
        self.calls: list[str] = []
        self.errors: dict[str, BaseException] = {}
        self.offset_override: OffsetEstimate | None = None
        self.config = AccountConfig(**account_config_fields())
        self.account = AccountSnapshot(**account_fields())
        self.balance_rows: tuple[Balance, ...] = (make_balance(),)
        self.position_rows: tuple[Position, ...] = ()
        self.normal_orders: tuple[Order, ...] = ()
        self.algo_orders: tuple[AlgoOrder, ...] = ()
        self.symbol_rows: tuple[SymbolConfig, ...] = (
            SymbolConfig(**symbol_config_fields(symbol="BTCUSDT")),
            SymbolConfig(**symbol_config_fields(symbol="ETHUSDT")),
        )
        self.restrictions = ApiRestrictions(**restrictions_fields(enable_futures=False))
        self.trading_status = make_trading_status(
            make_indicator(scope="BTCUSDT"), make_indicator(scope="ACCOUNT", indicator="TMV")
        )
        self.trading_status_symbols: list[str | None] = []
        """The ``symbol`` of every ``api_trading_status`` call (None: the whole account)."""
        self.coin_m = make_coin_m_holdings()
        """What ``coin_m_holdings`` returns: a flat COIN-M side by default."""
        self.info = ExchangeInfo(
            server_time_ms=SYNTHETIC_TIME_MS, symbols=(make_instrument(),), as_of_utc_ns=AS_OF_NS
        )
        self.book = make_book("BTCUSDT")

    def _enter(self, name: str) -> None:
        self.calls.append(name)
        error = self.errors.get(name)
        if error is not None:
            raise error

    @property
    def capabilities(self) -> AdapterCapabilities:
        """Capabilities of the synthetic venue."""
        return AdapterCapabilities(
            venue="SYNTHETIC",
            algo_orders=True,
            separate_conditional_store=True,
            permission_read=True,
        )

    async def connect(self) -> None:
        """Count a connect."""
        self._enter("connect")

    async def close(self) -> None:
        """Count a close."""
        self._enter("close")

    async def server_time_ms(self) -> int:
        """The scripted exchange clock."""
        self._enter("server_time_ms")
        return self._time.server_time_ms()

    async def server_time_offset(self) -> OffsetEstimate:
        """A real estimator round over the scripted clock, or the override."""
        self._enter("server_time_offset")
        if self.offset_override is not None:
            return self.offset_override
        report = await self._estimator.measure_round_async(FakeAsyncTimeSource(self._time))
        return report.estimate

    async def exchange_info(self) -> ExchangeInfo:
        """One synthetic instrument."""
        self._enter("exchange_info")
        return self.info

    async def book_tickers(self) -> BookTickers:
        """The live book: one row for the one synthetic instrument."""
        self._enter("book_tickers")
        return self.book

    async def account_snapshot(self) -> AccountSnapshot:
        """The synthetic account."""
        self._enter("account_snapshot")
        return self.account

    async def balances(self) -> tuple[Balance, ...]:
        """The synthetic balances."""
        self._enter("balances")
        return self.balance_rows

    async def positions(self) -> tuple[Position, ...]:
        """The synthetic positions."""
        self._enter("positions")
        return self.position_rows

    async def open_orders(self, symbol: str | None = None) -> WorkingOrders:
        """Both stores, optionally narrowed to one symbol."""
        self._enter("open_orders")
        normal = tuple(o for o in self.normal_orders if symbol in {None, o.symbol})
        algo = tuple(a for a in self.algo_orders if symbol in {None, a.symbol})
        return WorkingOrders(normal=normal, algo=algo, symbol_scope=symbol, as_of_utc_ns=AS_OF_NS)

    async def account_config(self) -> AccountConfig:
        """The synthetic account configuration."""
        self._enter("account_config")
        return self.config

    async def symbol_config(self, symbol: str | None = None) -> tuple[SymbolConfig, ...]:
        """The synthetic symbol configurations."""
        self._enter("symbol_config")
        return tuple(c for c in self.symbol_rows if symbol in {None, c.symbol})

    async def api_permissions(self) -> ApiRestrictions:
        """The synthetic key restrictions."""
        self._enter("api_permissions")
        return self.restrictions

    async def api_trading_status(self, symbol: str | None = None) -> ApiTradingStatus:
        """The synthetic trading status: two indicators, neither locked."""
        self._enter("api_trading_status")
        self.trading_status_symbols.append(symbol)
        return self.trading_status

    async def coin_m_holdings(self) -> CoinMHoldings:
        """The synthetic COIN-M side (the ``CoinMSource`` read): flat by default."""
        self._enter("coin_m_holdings")
        return self.coin_m


def key_info(api_key_id: str, *, label: str = LABEL) -> ReadKeyInfo:
    """Public facts of a read key; ``api_key_id`` is the value that must never be printed."""
    return ReadKeyInfo(
        label=label, algorithm="ed25519", fingerprint_sha256=FINGERPRINT, api_key_id=api_key_id
    )


@dataclass
class ScenarioWiring:
    """A synthetic ``ExchangeWiring``. ``events`` is the order in which the commands used it."""

    adapter: ScenarioAdapter
    api_key_id: str
    public: ScenarioAdapter | None = None
    key_error: BaseException | None = None
    adapter_error: BaseException | None = None
    grade: SqliteGradeRecord | BaseException = field(default_factory=sqlite_record)
    events: list[str] = field(default_factory=list)
    clock_samples: list[int | None] = field(default_factory=list)
    model: ExchangeKeyModel = ExchangeKeyModel.SEPARATE_READ_TRADE
    """The key model in force. The original design is the default here on purpose: it keeps every
    pre-existing command test a regression test of SEPARATE_READ_TRADE; a test of another model
    names it."""

    def key_model(self) -> ExchangeKeyModel:
        """The key model in force."""
        return self.model

    def read_key(self, label: str) -> ReadKeyInfo:
        """The read key's public facts, or the injected refusal."""
        self.events.append(f"read_key:{label}")
        if self.key_error is not None:
            raise self.key_error
        return key_info(self.api_key_id, label=label)

    def public_adapter(self, *, clock_samples: int | None = None) -> ScenarioAdapter:
        """The keyless adapter."""
        self.events.append("public_adapter")
        self.clock_samples.append(clock_samples)
        if self.adapter_error is not None:
            raise self.adapter_error
        return self.public if self.public is not None else self.adapter

    def read_adapter(self, label: str) -> ScenarioAdapter:
        """The keyed adapter."""
        self.events.append(f"read_adapter:{label}")
        if self.adapter_error is not None:
            raise self.adapter_error
        return self.adapter

    def sqlite_grade(self) -> SqliteGradeRecord:
        """The injected grade, or raise the injected error."""
        self.events.append("sqlite_grade")
        if isinstance(self.grade, BaseException):
            raise self.grade
        return self.grade


def not_ready(text: str = "no key pair labelled binance_read") -> KeyNotReadyError:
    """A refusal like the real wiring raises."""
    return KeyNotReadyError(text)


@dataclass
class CtlResult:
    """What one command line produced."""

    code: int
    stdout: str
    stderr: str
    context: CommandContext
    console: FakeConsole

    @property
    def everything(self) -> str:
        """Standard output and standard error together."""
        return self.stdout + "\n" + self.stderr


def run_ctl(
    argv: Sequence[str],
    wiring: ScenarioWiring,
    *,
    vault: Vault | None = None,
    hidden: Sequence[str] = (),
    visible: Sequence[str] = (),
    clock: ManualClock | None = None,
    interactive: bool = True,
) -> CtlResult:
    """Run one command line of the ctl through ``app.run`` with the given wiring."""
    console = FakeConsole(hidden=list(hidden), visible=list(visible), interactive=interactive)
    out, err = io.StringIO(), io.StringIO()
    context = CommandContext.create(
        vault if vault is not None else InMemoryVault(),
        clock if clock is not None else wiring.adapter.clock,
        console,
        out,
        err,
    )
    code = app.run(context, wiring, list(argv))
    return CtlResult(code, out.getvalue(), err.getvalue(), context, console)


def new_clock() -> ManualClock:
    """A manual clock on the day Phase 2 started, with a monotonic reading that is not zero."""
    return ManualClock(STEP_1B_NS, start_monotonic_ns=MONOTONIC_START_NS)


def clean_wiring(api_key_id: str) -> ScenarioWiring:
    """A wiring over a clean account on a fresh clock."""
    return ScenarioWiring(adapter=ScenarioAdapter(new_clock()), api_key_id=api_key_id)


def ok_offset(**overrides: object) -> OffsetEstimate:
    """A usable offset estimate in state OK (SYNTHETIC numbers)."""
    fields: dict[str, object] = {
        "state": ClockOffsetState.OK,
        "reasons": (),
        "offset_ns": NS_PER_MS,
        "uncertainty_ns": 5 * NS_PER_MS,
        "rtt_ns": 10 * NS_PER_MS,
        "sample_age_ns": 0,
        "samples_usable": 8,
        "samples_held": 8,
    }
    fields.update(overrides)
    return OffsetEstimate(**fields)  # type: ignore[arg-type]


def read_failure(
    operation: str, summary: str = "AUTH_OR_CLOCK (test), HTTP 401, code -2015"
) -> ReadFailure:
    """A recorded failure of one read (SYNTHETIC text)."""
    return ReadFailure(operation=operation, attempted=True, summary=summary)


def clean_facts(**overrides: object) -> ExchangeFacts:
    """Facts of a clean account, every read answered. ``overrides`` replace single fields."""
    adapter = ScenarioAdapter(new_clock())
    fields: dict[str, object] = {
        "offset": ok_offset(),
        "account": adapter.account,
        "balances": adapter.balance_rows,
        "positions": adapter.position_rows,
        "working_orders": WorkingOrders(normal=(), algo=(), as_of_utc_ns=AS_OF_NS),
        "account_config": adapter.config,
        "symbol_configs": adapter.symbol_rows,
        "restrictions": adapter.restrictions,
        "trading_status": adapter.trading_status,
        "coin_m": adapter.coin_m,
        "margin_scope": ("BTCUSDT", "ETHUSDT"),
        "server_time_ms": SYNTHETIC_TIME_MS,
        "exchange_info": adapter.info,
        "book_tickers": adapter.book,
        "failures": {},
    }
    fields.update(overrides)
    return ExchangeFacts(**fields)  # type: ignore[arg-type]
