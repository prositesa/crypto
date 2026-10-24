"""What one preflight run read from the exchange, and the options that shape the run.

Owner document: research/binance.md BX-DC-13 (the facts the preflight needs), BX-DC-06 (a failed
    read is UNKNOWN, never "nothing there"), EXECUTION.md 10 (the read operations).
Filled in: Phase 2 (AR-P-02).

``ExchangeFacts`` keeps every answer or, when a read failed, the reason it failed. An absent
answer is ``None`` and always has an entry in ``failures``; a checker that finds ``None`` without
a failure entry has a bug, and reports UNKNOWN. Nothing here holds a response body, a header, a
key or an account identifier.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from trader.adapters.base.interface import ReadDiagnostics
from trader_domain.clock import OffsetEstimate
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
    Symbol,
    SymbolConfig,
    WorkingOrders,
)
from trader_domain.outcomes import (
    HTTP_TEAPOT_BAN,
    HTTP_TOO_MANY_REQUESTS,
    ClassifiedOutcome,
    OutcomeClass,
)

REFUSAL_HINTS: Final = MappingProxyType(
    {
        -1002: "not authorized: the key cannot be used for this call",
        -1021: "the timestamp is outside the receive window: the clock; sync the router's clock "
        "(RouterOS /system/ntp/client), repeat (BX-TIME-02, BX-TIME-04)",
        -1022: "invalid signature: the exchange does not accept this signature scheme for this "
        "endpoint, or the signature does not match the registered public key",
        -2014: "the API key id has the wrong format: store it again with: key set-id",
        -2015: "invalid API key, IP or permissions: the key id is wrong, an IP allow-list does "
        "not include this PC, or the key lacks the reading permission",
        -4056: "invalid API key type for this endpoint",
        -4057: "invalid API public key: the exchange did not accept the pasted public key format",
    }
)
"""BX-SEC-07 (research/binance.md): what the key and signature error codes mean. Shown to the user
with a refused signed read; the text is a pointer, not a diagnosis (the cause is for the user to
confirm)."""

HTTP_UNAUTHORIZED: Final = 401
HTTP_FORBIDDEN: Final = 403
KEY_REFUSAL_STATUSES: Final = frozenset({HTTP_UNAUTHORIZED, HTTP_FORBIDDEN})
"""The HTTP statuses that the COIN-M host answers with when it does not accept the key, with no
error code in the body. A 403 can also be the exchange's WAF limit (BX-ERR-01), which a read cannot
tell apart from a permission refusal; the texts that use this set say so."""

MAX_SYMBOLS_IN_SCOPE: Final = 64
"""Most symbols one run may name. Each costs nothing extra (one symbolConfig read serves all), the
bound only keeps a typo from turning into a wall of output. Engineering bound, no document id."""


class StatusOptions(BaseModel):
    """What the user asked for.

    ``symbols`` are the symbols the program is going to trade (BX-DC-13: "traded symbols"). Empty
    means the universe is not narrowed yet (``universe.active_set`` unset means every admissible
    symbol, GL 2.14): then every position and order of the account counts as foreign, and the
    margin type is read for the symbols the account is using. ``max_leverage`` is the user's
    ``--max-leverage`` (BX-DC-13): one cap for every family that wins over the limit set's caps,
    which ``exchange status`` hands in with ``report.ConfiguredStatusOptions`` (Phase 4 plan R13).
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    symbols: tuple[Symbol, ...] = Field(default=(), max_length=MAX_SYMBOLS_IN_SCOPE)
    max_leverage: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _symbols_are_distinct(self) -> Self:
        if len(set(self.symbols)) != len(self.symbols):
            raise ValueError("a symbol is named twice")
        return self


@dataclass(frozen=True, slots=True)
class ReadFailure:
    """Why a read has no answer. ``summary`` is safe to print: a class, a rule id, status, code."""

    operation: str
    attempted: bool
    summary: str
    outcome: ClassifiedOutcome | None = None

    @property
    def exchange_code(self) -> int | None:
        """The Binance error code of the failure, if the exchange sent one."""
        return None if self.outcome is None else self.outcome.exchange_code

    @property
    def retry_after_s(self) -> int | None:
        """The wait in seconds that the exchange asked for (``Retry-After``), if it sent one."""
        return None if self.outcome is None else self.outcome.retry_after_s

    @property
    def must_hold_off(self) -> bool:
        """True when the exchange limited or banned this IP address: the person must wait.

        A rate-limit class, an HTTP 429 or 418, or any answer that carried a ``Retry-After``. A new
        process starts with no memory of the ban (SAFE-03), so the report has to say it.
        """
        outcome = self.outcome
        if outcome is None:
            return False
        return (
            outcome.outcome_class is OutcomeClass.RATE_LIMITED
            or outcome.http_status in {HTTP_TOO_MANY_REQUESTS, HTTP_TEAPOT_BAN}
            or outcome.retry_after_s is not None
        )


def describe_outcome(outcome: ClassifiedOutcome) -> str:
    """One safe line for a classified outcome: class, rule, HTTP status, exchange code, wait."""
    parts = [f"{outcome.outcome_class.value} ({outcome.rule})"]
    if outcome.http_status is not None:
        parts.append(f"HTTP {outcome.http_status}")
    if outcome.exchange_code is not None:
        parts.append(f"code {outcome.exchange_code}")
    if outcome.retry_after_s is not None:
        parts.append(f"Retry-After {outcome.retry_after_s} s")
    return ", ".join(parts)


def _frozen(failures: Mapping[str, ReadFailure]) -> Mapping[str, ReadFailure]:
    return MappingProxyType(dict(failures))


class ListingSource(Protocol):
    """What the listing check reads: the exchange time, the listing and the live book.

    ``PublicFacts`` (``exchange ping``) and ``ExchangeFacts`` (``exchange status``) both have it, so
    that the one cross-check of the listing against the live order books runs in both reports.
    """

    @property
    def server_time_ms(self) -> int | None:
        """The exchange time of ``GET /fapi/v1/time`` read just before the listing."""
        ...

    @property
    def exchange_info(self) -> ExchangeInfo | None:
        """The listing, or None when it was not read (see ``failure("exchange_info")``)."""
        ...

    @property
    def book_tickers(self) -> BookTickers | None:
        """The live book, or None when it was not read (see ``failure("book_tickers")``)."""
        ...

    @property
    def diagnostics(self) -> ReadDiagnostics:
        """What the reads noticed."""
        ...

    def failure(self, operation: str) -> ReadFailure | None:
        """The failure recorded for ``operation``, or None."""
        ...


@dataclass(frozen=True, slots=True)
class ExchangeFacts:
    """Everything the status run read. ``None`` means the read has no answer (see ``failures``)."""

    offset: OffsetEstimate | None
    account: AccountSnapshot | None
    balances: tuple[Balance, ...] | None
    positions: tuple[Position, ...] | None
    working_orders: WorkingOrders | None
    account_config: AccountConfig | None
    symbol_configs: tuple[SymbolConfig, ...] | None
    restrictions: ApiRestrictions | None
    margin_scope: tuple[str, ...]
    failures: Mapping[str, ReadFailure] = field(default_factory=lambda: _frozen({}))
    diagnostics: ReadDiagnostics = field(default_factory=ReadDiagnostics)
    """What the reads noticed (unknown enumeration values, BX-DC-18); empty if nothing was."""
    server_time_ms: int | None = None
    """The exchange time of the raw ``/fapi/v1/time`` read taken just before the listing."""
    exchange_info: ExchangeInfo | None = None
    book_tickers: BookTickers | None = None
    trading_status: ApiTradingStatus | None = None
    """The ``apiTradingStatus`` read (BX-DC-13), or None (then ``failures`` says why). None is
    UNKNOWN to its check, never "no lock"."""
    coin_m: CoinMHoldings | None = None
    """The COIN-M positions and working orders (BX-DC-13), or None (then ``failures`` says why:
    the host refused the key, the read failed, its shape was not understood, or it was not
    attempted). None is UNKNOWN to its check, never "flat"."""

    def __post_init__(self) -> None:
        """Freeze the failure mapping so a report cannot be changed after the fact."""
        object.__setattr__(self, "failures", _frozen(self.failures))

    def failure(self, operation: str) -> ReadFailure | None:
        """The failure recorded for ``operation``, or None."""
        return self.failures.get(operation)


@dataclass(frozen=True, slots=True)
class PublicFacts:
    """What the public probe (``exchange ping``) read. No key is involved."""

    server_time_ms: int | None
    offset: OffsetEstimate | None
    exchange_info: ExchangeInfo | None
    failures: Mapping[str, ReadFailure] = field(default_factory=lambda: _frozen({}))
    diagnostics: ReadDiagnostics = field(default_factory=ReadDiagnostics)
    """What the reads noticed: the stamp age of the listing, symbols and book rows skipped, unknown
    values (F5)."""
    book_tickers: BookTickers | None = None
    """The live book the listing is confirmed against, or None (then ``failures`` says why)."""

    def __post_init__(self) -> None:
        """Freeze the failure mapping."""
        object.__setattr__(self, "failures", _frozen(self.failures))

    def failure(self, operation: str) -> ReadFailure | None:
        """The failure recorded for ``operation``, or None."""
        return self.failures.get(operation)
