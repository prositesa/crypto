"""The read-only guard: a typed capability that proves a surface has no write method.

Owner document: EXECUTION.md 10 ("Absent by design": transfers, withdrawals, margin type, position
mode, asset mode), SECURITY.md (INV-14, INV-15), ARCHITECTURE.md AR-D-04 (the live lock).
Filled in: Phase 2 (AR-P-02).

Phase 2 is READ SIDE ONLY. This module turns that into something that can fail a test and, at run
time, a refusal:

* ``public_surface`` lists every public name of a class or object.
* ``is_write_name`` says whether a name reads like a write: it contains ``place``, ``cancel``,
  ``modify``, ``withdraw``, ``transfer``, ``listen`` or ``submit`` anywhere, has a whole word such
  as ``set``, ``amend``, ``send``, ``post``, ``put``, ``update``, ``write``, ``delete``, ``create``
  or ``subscribe``, or pairs ``close``, ``enter``, ``exit`` or ``new`` with an order, position,
  trade, leverage or margin word. Matching is by whole words (``offset`` is not ``set``); the
  long stems also match inside a longer word (``placeorder``).
* ``prove_read_only`` returns a ``ReadOnlyCapability`` or raises ``WriteSurfaceError``. The
  capability model cannot be built with a write name in it: its own validator re-derives the
  verdict and the hash of the surface.
* ``ReadOnlyAdapterView`` wraps any ``ExchangeAdapter`` and exposes exactly the read methods by
  explicit delegation, so that a consumer that must not write (``ctl`` preflight, the dashboard)
  receives an object whose surface is proven even when the wrapped adapter will one day have
  more (Phase 5).

Limits, stated plainly: the proof covers PUBLIC NAMES of the subject, one level deep. It does not
prove what a method does, it does not look inside objects an attribute returns, and Python can
always be bypassed by code that reaches a private attribute. A class that defines
``__getattr__`` or ``__getattribute__`` cannot be enumerated and is refused. The real barrier at the
exchange is the key itself (a read-only key, SECURITY 4) and the live lock.
"""

import hashlib
import re
from itertools import pairwise
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict, StrictStr, model_validator

from trader.adapters.base.capabilities import AdapterCapabilities
from trader.adapters.base.interface import (
    CoinMSource,
    DiagnosticsSource,
    ExchangeAdapter,
    ReadDiagnostics,
)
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
    SymbolConfig,
    WorkingOrders,
)
from trader_domain.outcomes import ClassifiedOutcome, ExchangeReadError, OutcomeClass

FORBIDDEN_STEMS: Final = (
    "place",
    "cancel",
    "modify",
    "withdraw",
    "transfer",
    "listen",
    "submit",
)
"""Matched anywhere inside a name (lower case), so ``placeorder`` and ``cancelall`` are caught."""
FORBIDDEN_WORDS: Final = frozenset(
    {
        "amend", "replace", "set", "sets", "send", "post", "put", "update", "write", "delete",
        "remove", "create", "subscribe", "enable", "disable", "change", "adjust", "flatten",
        "liquidate", "withdrawal", "withdrawals",
    }
)  # fmt: skip
"""Whole words (split at ``_`` and camel case): ``offset`` and ``settle`` do not match ``set``."""
WRITE_VERBS: Final = frozenset({"close", "enter", "exit", "new"})
WRITE_OBJECTS: Final = frozenset(
    {
        "order", "orders", "position", "positions", "trade", "trades", "intent", "intents",
        "leverage", "margin",
    }
)  # fmt: skip
"""A verb that is harmless alone (``close`` the session) but a write next to one of these."""

COIN_M_OPERATION: Final = "coin_m_holdings"
RULE_COIN_M_UNSUPPORTED: Final = "local:coin_m_read_not_supported"
"""What the view reports when the adapter it wraps has no COIN-M read (see ``CoinMSource``)."""

_CAMEL_BOUNDARY: Final = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


class WriteSurfaceError(Exception):
    """A subject has a name that reads like a write, or a surface that cannot be enumerated."""

    def __init__(self, subject: str, names: tuple[str, ...], reason: str) -> None:
        """Create the error; ``names`` are the offending public names (possibly empty)."""
        listed = ", ".join(names) if names else "-"
        super().__init__(f"{subject} is not provably read-only ({reason}): {listed}")
        self.subject = subject
        self.names = names
        self.reason = reason


def name_words(name: str) -> tuple[str, ...]:
    """Lower-case words of a snake_case or camelCase name."""
    spaced = _CAMEL_BOUNDARY.sub("_", name)
    return tuple(word for word in spaced.lower().split("_") if word)


def is_write_name(name: str) -> bool:
    """True if ``name`` reads like a write (see the module docstring)."""
    lowered = name.lower()
    if any(stem in lowered for stem in FORBIDDEN_STEMS):
        return True
    words = name_words(name)
    if FORBIDDEN_WORDS.intersection(words):
        return True
    return any(
        first in WRITE_VERBS and second in WRITE_OBJECTS for first, second in pairwise(words)
    )


def _qualified_name(subject: object) -> str:
    cls = subject if isinstance(subject, type) else type(subject)
    return f"{cls.__module__}.{cls.__qualname__}"


def _refuse_dynamic_attributes(subject: object) -> None:
    cls = subject if isinstance(subject, type) else type(subject)
    for klass in cls.__mro__:
        if klass is object:
            continue
        if "__getattr__" in vars(klass) or "__getattribute__" in vars(klass):
            raise WriteSurfaceError(
                _qualified_name(subject), (), "dynamic attribute access hides the surface"
            )


def public_surface(subject: object) -> tuple[str, ...]:
    """Sorted public (no leading underscore) names of a class or of an object.

    Raises:
        WriteSurfaceError: the class defines ``__getattr__`` or ``__getattribute__``.
    """
    _refuse_dynamic_attributes(subject)
    return tuple(sorted(name for name in dir(subject) if not name.startswith("_")))


def write_names(names: tuple[str, ...]) -> tuple[str, ...]:
    """The names among ``names`` that read like a write."""
    return tuple(name for name in names if is_write_name(name))


def _surface_hash(names: tuple[str, ...]) -> str:
    return hashlib.sha256("\n".join(names).encode("utf-8")).hexdigest()


class ReadOnlyCapability(BaseModel):
    """Proof, as data, that a surface listed no write name when it was examined.

    Build one with ``prove_read_only``. The validator refuses a capability whose names include a
    write name or whose hash does not match its names, so the object cannot claim more than the
    names it carries show.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    access: Literal["READ_ONLY"] = "READ_ONLY"
    subject: StrictStr
    public_names: tuple[StrictStr, ...]
    surface_sha256: StrictStr

    @model_validator(mode="after")
    def _surface_is_clean_and_hashed(self) -> Self:
        offending = write_names(self.public_names)
        if offending:
            raise ValueError("a read-only capability cannot list a write name: " + str(offending))
        if self.surface_sha256 != _surface_hash(self.public_names):
            raise ValueError("surface hash does not match the listed names")
        return self

    def matches(self, subject: object) -> bool:
        """True if ``subject`` still has exactly the surface this capability was issued for."""
        try:
            return public_surface(subject) == self.public_names
        except WriteSurfaceError:
            return False


def prove_read_only(subject: object) -> ReadOnlyCapability:
    """Examine a class or object and return its capability, or refuse.

    Raises:
        WriteSurfaceError: a public name reads like a write, or the surface cannot be listed.
    """
    names = public_surface(subject)
    offending = write_names(names)
    if offending:
        raise WriteSurfaceError(_qualified_name(subject), offending, "write-like public names")
    return ReadOnlyCapability(
        subject=_qualified_name(subject), public_names=names, surface_sha256=_surface_hash(names)
    )


class ReadOnlyAdapterView:
    """An ``ExchangeAdapter`` that can only read, whatever it wraps.

    Every method is an explicit one-line delegation to the wrapped adapter; there is no
    ``__getattr__``, so nothing else of the wrapped object is reachable through the view's public
    surface. ``read_only_proof`` is proven for THIS class when the view is built.
    """

    def __init__(self, adapter: ExchangeAdapter) -> None:
        """Wrap ``adapter``; refuses if this class itself were ever given a write-like name."""
        self._adapter = adapter
        self._proof = prove_read_only(type(self))

    @property
    def read_only_proof(self) -> ReadOnlyCapability:
        """The capability issued for this view's class."""
        return self._proof

    @property
    def capabilities(self) -> AdapterCapabilities:
        """The wrapped adapter's capabilities."""
        return self._adapter.capabilities

    async def connect(self) -> None:
        """Delegate to the wrapped adapter."""
        await self._adapter.connect()

    async def close(self) -> None:
        """Delegate to the wrapped adapter."""
        await self._adapter.close()

    async def server_time_ms(self) -> int:
        """Delegate to the wrapped adapter."""
        return await self._adapter.server_time_ms()

    async def server_time_offset(self) -> OffsetEstimate:
        """Delegate to the wrapped adapter."""
        return await self._adapter.server_time_offset()

    async def exchange_info(self) -> ExchangeInfo:
        """Delegate to the wrapped adapter."""
        return await self._adapter.exchange_info()

    async def book_tickers(self) -> BookTickers:
        """Delegate to the wrapped adapter."""
        return await self._adapter.book_tickers()

    async def account_snapshot(self) -> AccountSnapshot:
        """Delegate to the wrapped adapter."""
        return await self._adapter.account_snapshot()

    async def balances(self) -> tuple[Balance, ...]:
        """Delegate to the wrapped adapter."""
        return await self._adapter.balances()

    async def positions(self) -> tuple[Position, ...]:
        """Delegate to the wrapped adapter."""
        return await self._adapter.positions()

    async def open_orders(self, symbol: str | None = None) -> WorkingOrders:
        """Delegate to the wrapped adapter."""
        return await self._adapter.open_orders(symbol)

    async def account_config(self) -> AccountConfig:
        """Delegate to the wrapped adapter."""
        return await self._adapter.account_config()

    async def symbol_config(self, symbol: str | None = None) -> tuple[SymbolConfig, ...]:
        """Delegate to the wrapped adapter."""
        return await self._adapter.symbol_config(symbol)

    async def api_permissions(self) -> ApiRestrictions:
        """Delegate to the wrapped adapter."""
        return await self._adapter.api_permissions()

    async def api_trading_status(self, symbol: str | None = None) -> ApiTradingStatus:
        """Delegate to the wrapped adapter."""
        return await self._adapter.api_trading_status(symbol)

    async def coin_m_holdings(self) -> CoinMHoldings:
        """Delegate to the wrapped adapter; one without a COIN-M read raises ``ExchangeReadError``.

        The raise is the answer "not read" (REJECTED, ``local:coin_m_read_not_supported``): it is
        never an empty ``CoinMHoldings``, which would read as "flat" (BX-DC-06).
        """
        if isinstance(self._adapter, CoinMSource):
            return await self._adapter.coin_m_holdings()
        raise ExchangeReadError(
            COIN_M_OPERATION, ClassifiedOutcome(OutcomeClass.REJECTED, RULE_COIN_M_UNSUPPORTED)
        )

    def diagnostics(self) -> ReadDiagnostics:
        """What the wrapped adapter's reads noticed; nothing noticed if it keeps no such record."""
        if isinstance(self._adapter, DiagnosticsSource):
            return self._adapter.diagnostics()
        return ReadDiagnostics()
