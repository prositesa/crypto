"""The universe tracker: what is listed, what changed, what is watched, the reference symbols.

"Which contracts exist right now, which of them did the hub choose to keep a book for, and did
anything change since the last read?" The tracker consumes the ``Listing`` of each host (``fapi``
for USD-M, ``dapi`` for COIN-M), keeps the latest of each, and turns the difference between two
readings into ``UniverseChange`` events: a new symbol, a removed one, a status change and a relabel
(the quarterly rollover makes the NEXT_QUARTER contract the CURRENT_QUARTER one). It owns the WATCH
SET, the symbols that get a local order book and per-symbol streams, and it unwatches a symbol the
moment its listing disappears. It answers when the next listing read is due, and whether a listing
is too old to admit anything (rule MD-16). It implements the ``ListingSource`` port of
``trader_domain.market_ports``.

Owner document: MARKET_INTELLIGENCE.md section 4 (the universe, the refresh of ``exchangeInfo``) and
    section 11 (MD-16: only TRADING is scored; a listing older than three refreshes admits nothing);
    research/binance.md BX-DC-16 and BX-FLT-04 (only TRADING allows an entry); the Phase 3 design of
    2026-10-10 (decisions D15, D18, D22 and D23, task T10).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

Facts the rules rest on (LIVE 2026-10-10, 08:10 UTC): 954 symbols, 819 TRADING (789 USD-M and 30
COIN-M); 17 symbols were listed in the last 14 days; the delivery contract of a quarter leaves the
listing at its delivery time (08:00 UTC on the last Friday of March, June, September and December)
and the NEXT_QUARTER contract is relabelled; the relabel time is inferred from the onboard dates and
is UNVERIFIED. The first listing of a host is the BASELINE and produces no ADDED events (954 events
at start would be noise); only a later reading is compared with the one before.

``reference_symbols`` finds the symbols that the check and the canaries use by ROLE (base asset,
quote asset, family, contract type), never by the spelling of a symbol: the CURRENT_QUARTER contract
of BTC is found as ``BTCUSDT_261225`` today and as whatever name the exchange gives the next one.
A role that matches nothing, or more than one TRADING symbol, is reported as missing or ambiguous
and is not guessed at. Not thread safe: one owner, the asyncio loop of the hub.
"""

from collections import deque
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader.marketdata.settings import MarketSettings
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.contract_family import (
    ContractFamily,
    ContractRecord,
    ContractVenue,
    UnderlyingKind,
)
from trader_domain.exchange_models import ContractType
from trader_domain.market_models import Listing
from trader_domain.market_quality import Admission, evaluate_admission
from trader_domain.market_source import MarketControlKind, _SourceFamily, _SourceOperations

ROLLOVER_WINDOW_MS: Final = 600_000
"""Phase 3 task T10: a quarterly delivery date within plus or minus 10 minutes of now is a rollover:
the CURRENT_QUARTER contract leaves the listing and the NEXT_QUARTER one is relabelled."""

ROLLOVER_REFRESH_S: Final = 60
"""Phase 3 task T10: during a rollover the listing is read every 60 s (never slower than the base
interval ``data.exchange_info.refresh_s`` when that is shorter)."""

LISTING_MAX_AGE_FACTOR: Final = 3
"""Phase 3 rule MD-16: a listing older than three times ``data.exchange_info.refresh_s`` admits no
symbol (its admission is UNKNOWN)."""

MAX_CHANGE_LOG: Final = 200
"""Engineering bound, no document id: universe changes the tracker keeps for the display; older ones
fall out of the log (the counts by kind keep growing)."""


# ---------------------------------------------------------------------------------------------
# Changes
# ---------------------------------------------------------------------------------------------


class UniverseChangeKind(StrEnum):
    """What changed between two readings of one host's listing."""

    ADDED = "ADDED"
    REMOVED = "REMOVED"
    STATUS_CHANGED = "STATUS_CHANGED"
    RELABELED = "RELABELED"


@dataclass(frozen=True, slots=True, kw_only=True)
class UniverseChange:
    """One change of one symbol. ``old`` and ``new`` are the raw texts of the field that changed.

    ADDED: ``old`` None, ``new`` the status. REMOVED: ``old`` the last status, ``new`` None.
    STATUS_CHANGED: the raw status before and after. RELABELED: the raw contract type before and
    after (``NEXT_QUARTER`` to ``CURRENT_QUARTER`` at a rollover). ``was_watched`` is True when the
    symbol was in the watch set at the time.
    """

    kind: UniverseChangeKind
    venue: ContractVenue
    symbol: str
    old: str | None
    new: str | None
    at_mono_ns: int
    was_watched: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class UniverseUpdate:
    """The result of one ``update``: the changes found and the symbols that were unwatched.

    ``initial`` is True when the host had no earlier reading (the baseline): no changes are
    reported then. ``unwatched`` are the watched symbols whose listing disappeared.
    """

    venue: ContractVenue
    initial: bool
    changes: tuple[UniverseChange, ...]
    unwatched: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class WatchResult:
    """What ``watch`` did with the symbols it was given (each is in exactly one tuple)."""

    added: tuple[str, ...]
    already: tuple[str, ...]
    unknown: tuple[str, ...]
    not_trading: tuple[str, ...]
    over_limit: tuple[str, ...]


# ---------------------------------------------------------------------------------------------
# Reference symbols, by role
# ---------------------------------------------------------------------------------------------


class ReferenceRole(StrEnum):
    """The roles the market check, the canaries and the default watch set need a symbol for."""

    BTC_PERPETUAL = "BTC_PERPETUAL"
    ETH_PERPETUAL = "ETH_PERPETUAL"
    GOLD_TRADIFI = "GOLD_TRADIFI"
    BTC_CURRENT_QUARTER = "BTC_CURRENT_QUARTER"
    COIN_M_BTC_PERPETUAL = "COIN_M_BTC_PERPETUAL"
    BTC_USDC_PERPETUAL = "BTC_USDC_PERPETUAL"


@dataclass(frozen=True, slots=True, kw_only=True)
class _RoleSpec:
    """What a record must be to fill a role: family, base and quote asset, and optionally more."""

    family: ContractFamily
    base_asset: str
    quote_asset: str
    contract_type: ContractType | None = None
    underlying: UnderlyingKind | None = None

    def matches(self, record: ContractRecord) -> bool:
        """True for a TRADING record of the family, base and quote asset (and type) of the role."""
        return (
            record.is_trading
            and record.family is self.family
            and record.base_asset == self.base_asset
            and record.quote_asset == self.quote_asset
            and (self.contract_type is None or record.contract_type is self.contract_type)
            and (self.underlying is None or record.underlying is self.underlying)
        )


_ROLES: Final = MappingProxyType(
    {
        ReferenceRole.BTC_PERPETUAL: _RoleSpec(
            family=ContractFamily.CRYPTO_PERPETUAL, base_asset="BTC", quote_asset="USDT"
        ),
        ReferenceRole.ETH_PERPETUAL: _RoleSpec(
            family=ContractFamily.CRYPTO_PERPETUAL, base_asset="ETH", quote_asset="USDT"
        ),
        ReferenceRole.GOLD_TRADIFI: _RoleSpec(
            family=ContractFamily.TRADIFI_PERPETUAL,
            base_asset="XAU",
            quote_asset="USDT",
            underlying=UnderlyingKind.COMMODITY,
        ),
        ReferenceRole.BTC_CURRENT_QUARTER: _RoleSpec(
            family=ContractFamily.QUARTERLY_DELIVERY,
            base_asset="BTC",
            quote_asset="USDT",
            contract_type=ContractType.CURRENT_QUARTER,
        ),
        ReferenceRole.COIN_M_BTC_PERPETUAL: _RoleSpec(
            family=ContractFamily.COIN_M_PERPETUAL, base_asset="BTC", quote_asset="USD"
        ),
        ReferenceRole.BTC_USDC_PERPETUAL: _RoleSpec(
            family=ContractFamily.CRYPTO_PERPETUAL, base_asset="BTC", quote_asset="USDC"
        ),
    }
)
"""Role -> what fills it. BTC, ETH and gold are the market leaders of the three crypto-and-TradFi
families, a quarterly and a COIN-M perpetual stand for the other two (Phase 3 task T10). The base
and quote ASSETS are the role; no symbol spelling is."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ReferenceSymbols:
    """The symbols found for the roles of ``ReferenceRole``, and the roles that found none.

    ``missing`` roles matched no TRADING record; ``ambiguous`` roles matched more than one (none of
    them is chosen). ``symbols`` lists the resolved ones in role order, without repeats.
    """

    resolved: tuple[tuple[ReferenceRole, str], ...]
    missing: tuple[ReferenceRole, ...]
    ambiguous: tuple[ReferenceRole, ...]

    def get(self, role: ReferenceRole) -> str | None:
        """The symbol that fills ``role``, or None."""
        for found_role, symbol in self.resolved:
            if found_role is role:
                return symbol
        return None

    @property
    def symbols(self) -> tuple[str, ...]:
        """Every resolved symbol in role order."""
        return tuple(dict.fromkeys(symbol for _, symbol in self.resolved))


def reference_symbols(listings: Iterable[Listing]) -> ReferenceSymbols:
    """Resolve every role of ``ReferenceRole`` over the records of ``listings`` (both hosts).

    A role is filled by the one TRADING record that matches it. Two matches are an ambiguity and
    fill nothing; no match is a gap. Nothing is chosen by the spelling of a symbol.
    """
    records = [record for listing in listings for record in listing.records]
    resolved: list[tuple[ReferenceRole, str]] = []
    missing: list[ReferenceRole] = []
    ambiguous: list[ReferenceRole] = []
    for role, spec in _ROLES.items():
        matches = sorted(record.symbol for record in records if spec.matches(record))
        if len(matches) == 1:
            resolved.append((role, matches[0]))
        elif matches:
            ambiguous.append(role)
        else:
            missing.append(role)
    return ReferenceSymbols(
        resolved=tuple(resolved), missing=tuple(missing), ambiguous=tuple(ambiguous)
    )


# ---------------------------------------------------------------------------------------------
# The tracker
# ---------------------------------------------------------------------------------------------


class UniverseTracker:
    """The latest listing of each host, the changes between readings, and the watch set.

    ``max_watched`` bounds the watch set (``book.max_symbols``, task T12). The tracker holds no
    clock: every call that needs a moment is given it. It never fetches anything; the hub's listing
    refresher calls ``update`` with what it read and consults ``refresh_due``.
    """

    def __init__(self, settings: MarketSettings, *, max_watched: int) -> None:
        """Create an empty tracker (no host read yet, nothing watched)."""
        self._source_operations = _SourceOperations(self)
        if type(max_watched) is not int or max_watched < 1:
            raise ValueError("max_watched must be an int of at least 1")
        self._settings = settings
        self._max_watched = max_watched
        self._listings: dict[ContractVenue, Listing] = {}
        self._fetched_mono: dict[ContractVenue, int] = {}
        self._by_symbol: dict[str, ContractRecord] = {}
        self._watched: dict[str, None] = {}
        self._delivery_ms: set[int] = set()
        self._log: deque[UniverseChange] = deque(maxlen=MAX_CHANGE_LOG)
        self._counts: dict[UniverseChangeKind, int] = dict.fromkeys(UniverseChangeKind, 0)

    # -- ListingSource ------------------------------------------------------------------------

    def listing(self, venue: ContractVenue) -> Listing | None:
        """The latest listing of a host, or None before the first read."""
        return self._listings.get(venue)

    def record(self, symbol: str) -> ContractRecord | None:
        """The contract record of a symbol listed by either host, or None."""
        return self._by_symbol.get(symbol)

    def fetched_mono_ns(self, venue: ContractVenue) -> int | None:
        """The monotonic reading at which the listing of a host was read, or None."""
        return self._fetched_mono.get(venue)

    # -- listing readings ---------------------------------------------------------------------

    def update(self, listing: Listing, now_mono_ns: int) -> UniverseUpdate:
        """Take a new reading of one host; return what changed since the one before.

        The first reading of a host is the baseline (``initial``, no changes). A watched symbol
        whose record disappeared is removed from the watch set and reported in ``unwatched``.
        """
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.LISTING,
            ("LISTING_READ", listing.venue.value),
            "UniverseTracker.update",
            control=(
                MarketControlKind.LISTING_CHANGED
                if self._listings.get(listing.venue) is None
                or self._listings[listing.venue].records != listing.records
                else None
            ),
        )
        try:
            venue = listing.venue
            previous = self._listings.get(venue)
            old_records = (
                {} if previous is None else {item.symbol: item for item in previous.records}
            )
            new_records = {item.symbol: item for item in listing.records}
            self._listings[venue] = listing
            self._fetched_mono[venue] = now_mono_ns
            for symbol in old_records.keys() - new_records.keys():
                del self._by_symbol[symbol]
            self._by_symbol.update(new_records)
            self._note_deliveries(listing)
            if previous is None:
                return UniverseUpdate(venue=venue, initial=True, changes=(), unwatched=())
            changes = tuple(self._diff(venue, old_records, new_records, now_mono_ns))
            unwatched = tuple(
                change.symbol
                for change in changes
                if change.kind is UniverseChangeKind.REMOVED and change.was_watched
            )
            for symbol in unwatched:
                del self._watched[symbol]
            for change in changes:
                self._log.append(change)
                self._counts[change.kind] += 1
            return UniverseUpdate(venue=venue, initial=False, changes=changes, unwatched=unwatched)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _diff(
        self,
        venue: ContractVenue,
        old: Mapping[str, ContractRecord],
        new: Mapping[str, ContractRecord],
        now_mono_ns: int,
    ) -> list[UniverseChange]:
        """The changes from ``old`` to ``new``: added, removed, then changed, each sorted."""
        found: list[tuple[UniverseChangeKind, str, str | None, str | None]] = [
            (UniverseChangeKind.ADDED, symbol, None, new[symbol].status_raw)
            for symbol in sorted(new.keys() - old.keys())
        ]
        found.extend(
            (UniverseChangeKind.REMOVED, symbol, old[symbol].status_raw, None)
            for symbol in sorted(old.keys() - new.keys())
        )
        for symbol in sorted(old.keys() & new.keys()):
            before, after = old[symbol], new[symbol]
            if before.status_raw != after.status_raw:
                found.append(
                    (UniverseChangeKind.STATUS_CHANGED, symbol, before.status_raw, after.status_raw)
                )
            if before.contract_type_raw != after.contract_type_raw:
                found.append(
                    (
                        UniverseChangeKind.RELABELED,
                        symbol,
                        before.contract_type_raw,
                        after.contract_type_raw,
                    )
                )
        return [
            UniverseChange(
                kind=kind,
                venue=venue,
                symbol=symbol,
                old=before_text,
                new=after_text,
                at_mono_ns=now_mono_ns,
                was_watched=symbol in self._watched,
            )
            for kind, symbol, before_text, after_text in found
        ]

    def recent_changes(self) -> tuple[UniverseChange, ...]:
        """The changes kept for the display (the last ``MAX_CHANGE_LOG``), oldest first."""
        return tuple(self._log)

    def change_counts(self) -> Mapping[UniverseChangeKind, int]:
        """How many changes of each kind were ever found (a read-only copy)."""
        return MappingProxyType(dict(self._counts))

    # -- when to read again, and how old is too old -------------------------------------------

    def _note_deliveries(self, listing: Listing) -> None:
        """Remember the delivery dates of quarterlies and forget the ones long past."""
        fetched_ms = listing.fetched_utc_ns // NS_PER_MS
        self._delivery_ms.update(
            item.delivery_ms
            for item in listing.records
            if item.is_delivery and item.delivery_ms is not None
        )
        self._delivery_ms = {
            moment for moment in self._delivery_ms if moment >= fetched_ms - ROLLOVER_WINDOW_MS
        }

    def rollover_active(self, now_utc_ns: int) -> bool:
        """True while a quarterly delivery date is within ``ROLLOVER_WINDOW_MS`` of now.

        The dates are remembered after the contract leaves the listing, so the window also covers
        the minutes after the delivery, when the NEXT_QUARTER contract is relabelled.
        """
        now_ms = now_utc_ns // NS_PER_MS
        return any(abs(moment - now_ms) <= ROLLOVER_WINDOW_MS for moment in self._delivery_ms)

    def refresh_interval_s(self, now_utc_ns: int) -> int:
        """Seconds between listing reads: the key, or ``ROLLOVER_REFRESH_S`` during a rollover."""
        base = self._settings.exchange_info_refresh_s
        return min(base, ROLLOVER_REFRESH_S) if self.rollover_active(now_utc_ns) else base

    def refresh_due(self, venue: ContractVenue, now_mono_ns: int, now_utc_ns: int) -> bool:
        """True when the listing of ``venue`` was never read, or is older than the interval."""
        fetched = self._fetched_mono.get(venue)
        if fetched is None:
            return True
        return now_mono_ns - fetched >= self.refresh_interval_s(now_utc_ns) * NS_PER_S

    @property
    def listing_max_age_ns(self) -> int:
        """The age beyond which a listing admits nothing: three times the configured refresh."""
        return LISTING_MAX_AGE_FACTOR * self._settings.exchange_info_refresh_s * NS_PER_S

    def listing_age_ns(self, venue: ContractVenue, now_mono_ns: int) -> int | None:
        """How old the listing of ``venue`` is, or None when it was never read."""
        fetched = self._fetched_mono.get(venue)
        return None if fetched is None else max(0, now_mono_ns - fetched)

    def admission(self, record: ContractRecord, now_mono_ns: int) -> Admission:
        """MD-16 for one record: SCORED, EXCLUDED (not TRADING) or LISTING_UNKNOWN (too old)."""
        return evaluate_admission(
            record,
            listing_age_ns=self.listing_age_ns(record.venue, now_mono_ns),
            listing_max_age_ns=self.listing_max_age_ns,
        )

    # -- the watch set ------------------------------------------------------------------------

    @property
    def watched(self) -> tuple[str, ...]:
        """The watched symbols in the order they were added."""
        return tuple(self._watched)

    @property
    def max_watched(self) -> int:
        """The most symbols the watch set holds."""
        return self._max_watched

    def watch(self, symbols: Iterable[str]) -> WatchResult:
        """Add symbols to the watch set. A symbol that is not listed, not TRADING, or would exceed
        the limit is refused (and said so); nothing is added by guessing."""
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.LISTING,
            ("TRACKER_WATCH_ADMISSION",),
            "UniverseTracker.watch",
            control=MarketControlKind.LISTING_CHANGED,
        )
        try:
            added: list[str] = []
            already: list[str] = []
            unknown: list[str] = []
            not_trading: list[str] = []
            over_limit: list[str] = []
            for symbol in dict.fromkeys(symbols):
                record = self._by_symbol.get(symbol)
                if symbol in self._watched:
                    already.append(symbol)
                elif record is None:
                    unknown.append(symbol)
                elif not record.is_trading:
                    not_trading.append(symbol)
                elif len(self._watched) >= self._max_watched:
                    over_limit.append(symbol)
                else:
                    self._watched[symbol] = None
                    added.append(symbol)
            self._source_operations._complete(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            return WatchResult(
                added=tuple(added),
                already=tuple(already),
                unknown=tuple(unknown),
                not_trading=tuple(not_trading),
                over_limit=tuple(over_limit),
            )
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def unwatch(self, symbols: Iterable[str]) -> tuple[str, ...]:
        """Remove symbols from the watch set; return those that were in it."""
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.LISTING,
            ("TRACKER_WATCH_ADMISSION",),
            "UniverseTracker.unwatch",
            control=MarketControlKind.LISTING_CHANGED,
        )
        try:
            removed = [symbol for symbol in dict.fromkeys(symbols) if symbol in self._watched]
            for symbol in removed:
                del self._watched[symbol]
            self._source_operations._complete(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            return tuple(removed)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def reference_symbols(self) -> ReferenceSymbols:
        """The reference symbols of the listings read so far (see ``reference_symbols``)."""
        return reference_symbols(self._listings.values())


def _paper_universe_origin(operation: str) -> tuple[object, ...]:
    import sys  # noqa: PLC0415 -- Fixed own-package defining origin only.
    from types import FunctionType, ModuleType  # noqa: PLC0415 -- Builtin types before module fields.
    from typing import cast  # noqa: PLC0415 -- Typed fixed metadata after original guards.

    from trader import marketdata as parent  # noqa: PLC0415 -- Same-package lower origin; no Core backedge.

    if type(parent) is not ModuleType or sys.modules.get("trader.marketdata") is not parent:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    home = vars(parent)
    rows = home.get("_NATIVE_PAPER_READ_ORIGIN_OPERATIONS")
    definitions = home.get("_NATIVE_PAPER_READ_ORIGIN_DEFINITIONS")
    if type(rows) is not tuple or type(definitions) is not tuple:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    expected = {
        "_declare_native_paper_universe_read_origin",
        "_declare_native_paper_hub_read_origin",
        "_require_native_paper_universe_read_origin",
        "_require_native_paper_hub_read_origin",
    }
    operations: dict[str, FunctionType] = {}
    helpers = set()
    absent = object()
    for table, exported in ((rows, True), (definitions, False)):
        for row in table:
            if (
                type(row) is not tuple
                or len(row) != len(("name", "role"))
                or type(row[0]) is not str
            ):
                raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
            name, role = row
            if type(role) is not tuple or len(role) != len(
                (
                    "function",
                    "code",
                    "namespace",
                    "cells",
                    "values",
                    "defaults",
                    "kwdefaults",
                    "kwitems",
                )
            ):
                raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
            fn, code, namespace, cells, values, defaults, kwdefaults, kwitems = role
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not namespace
                or namespace is not home
                or fn.__closure__ is not cells
                or type(values) is not tuple
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    c.cell_contents is not v
                    for c, v in zip(fn.__closure__ or (), values, strict=True)
                )
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not kwdefaults
                or type(kwitems) is not tuple
                or len(fn.__kwdefaults__ or {}) != len(kwitems)
                or any((fn.__kwdefaults__ or {}).get(n, absent) is not v for n, v in kwitems)
                or home.get(name) is not fn
            ):
                raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
            if exported:
                if name in operations:
                    raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
                operations[name] = cast("FunctionType", fn)
            else:
                if name in helpers:
                    raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
                helpers.add(name)
    if operations.keys() != expected or helpers != {
        "_paper_read_function_role",
        "_paper_read_check_role",
        "_paper_read_parent_current",
        "_paper_read_declare",
        "_paper_read_require",
    }:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    return cast("tuple[object, ...]", operations[operation]())


# Defining-only, fixed MD16 read completion; it grants no financial permission.
from collections.abc import Callable as _PaperReadCallable  # noqa: E402 -- Typed defining EOF cofactor preserves every original prefix byte.


@dataclass(frozen=True, slots=True, eq=False)
class _NativePaperUniverseReads:
    kind: type[UniverseTracker]
    listing: object
    admission: object
    listing_age_ns: object
    listing_max_age_ns: object


def _complete_native_paper_universe_reads() -> tuple[
    _NativePaperUniverseReads,
    _PaperReadCallable[[object, UniverseTracker], _NativePaperUniverseReads],
]:
    from types import FunctionType, GetSetDescriptorType  # noqa: PLC0415 -- Defining EOF metadata preserves the original module prefix.

    namespace = globals()
    kind, holder = UniverseTracker, _NativePaperUniverseReads
    absent = object()
    shapes = tuple(
        (
            owner,
            owner.__mro__,
            tuple(vars(owner).items()),
            tuple(
                (base, name, vars(base).get(name, absent))
                for base in owner.__mro__
                for name in ("__getattribute__", "__getattr__", "__hash__", "__eq__")
            ),
        )
        for owner in (kind, holder, MarketSettings, _SourceOperations)
    )
    storage = vars(kind)["__dict__"]
    operation_storage = vars(_SourceOperations)["__dict__"]
    names = ("listing", "admission", "listing_age_ns")
    functions = tuple((name, vars(kind)[name]) for name in names)
    age = vars(kind)["listing_max_age_ns"]
    if (
        type(age) is not property
        or type(storage) is not GetSetDescriptorType
        or type(operation_storage) is not GetSetDescriptorType
    ):
        raise RuntimeError("PAPER_UNIVERSE_ORIGINAL_READS_REQUIRED")
    methods = (*tuple(fn for _name, fn in functions), age.fget, evaluate_admission)
    roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(c.cell_contents for c in fn.__closure__ or ()),
        )
        for fn in methods
        if type(fn) is FunctionType
    )
    if len(roles) != len(methods):
        raise RuntimeError("PAPER_UNIVERSE_ORIGINAL_READS_REQUIRED")
    bindings = (
        ("UniverseTracker", kind),
        ("_NativePaperUniverseReads", holder),
        ("MarketSettings", MarketSettings),
        ("_SourceOperations", _SourceOperations),
        ("evaluate_admission", evaluate_admission),
        ("LISTING_MAX_AGE_FACTOR", LISTING_MAX_AGE_FACTOR),
    )
    original = holder(kind, functions[0][1], functions[1][1], functions[2][1], age.fget)

    def require(candidate: object, tracker: UniverseTracker) -> _NativePaperUniverseReads:
        """``candidate`` when it is the completed original readers of ``tracker``; else refuse."""
        # Class/descriptor and completed-object identity precede fields/callbacks.
        if any(namespace.get(name) is not value for name, value in bindings):
            raise RuntimeError("PAPER_UNIVERSE_ORIGINAL_READS_REQUIRED")
        if any(
            len(owner.__mro__) != len(mro)
            or any(a is not b for a, b in zip(owner.__mro__, mro, strict=True))
            or len(vars(owner)) != len(image)
            or any(vars(owner).get(name, absent) is not value for name, value in image)
            or any(vars(base).get(name, absent) is not value for base, name, value in access)
            for owner, mro, image, access in shapes
        ):
            raise RuntimeError("PAPER_UNIVERSE_ORIGINAL_READS_REQUIRED")
        if candidate is not original or type(tracker) is not kind:
            raise RuntimeError("PAPER_UNIVERSE_ORIGINAL_READS_REQUIRED")
        if any(
            fn.__code__ is not code
            or fn.__globals__ is not ns
            or fn.__closure__ is not cells
            or len(fn.__closure__ or ()) != len(values)
            or any(
                c.cell_contents is not value
                for c, value in zip(fn.__closure__ or (), values, strict=True)
            )
            for fn, code, ns, cells, values in roles
        ):
            raise RuntimeError("PAPER_UNIVERSE_ORIGINAL_READS_REQUIRED")
        raw = storage.__get__(tracker, kind)
        if (
            type(raw) is not dict
            or any(name in raw for name in (*names, "listing_max_age_ns"))
            or type(raw.get("_settings")) is not MarketSettings
            or type(raw.get("_listings")) is not dict
            or type(raw.get("_fetched_mono")) is not dict
        ):
            raise RuntimeError("PAPER_UNIVERSE_ORIGINAL_READS_REQUIRED")
        operation = raw.get("_source_operations")
        if type(operation) is not _SourceOperations:
            raise RuntimeError("PAPER_UNIVERSE_ORIGINAL_READS_REQUIRED")
        operation_raw = operation_storage.__get__(operation, _SourceOperations)
        if type(operation_raw) is not dict or operation_raw.get("_owner") is not tracker:
            raise RuntimeError("PAPER_UNIVERSE_ORIGINAL_READS_REQUIRED")
        return original

    return original, require


_NATIVE_PAPER_UNIVERSE_READ_COMPLETION, _require_native_paper_universe_reads = (
    _complete_native_paper_universe_reads()
)

_paper_universe_origin("_declare_native_paper_universe_read_origin")
