"""The arguments of the ``market`` commands: parsed, checked, and never echoed back.

Owner document: the Phase 3 design of 2026-10-10 (tasks T16 and T17: the words of each command),
    DEPLOYMENT_DESKTOP.md 8.3 (a usage error prints the usage and nothing that was typed),
    research/binance.md BX-ENV-07 (a symbol may hold any character; five TRADING symbols are
    Chinese), MARKET_INTELLIGENCE.md section 5.1 (the eight timeframes).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

Every parser takes the words after the command name and returns a frozen value or raises
``MarketUsageError``. The error carries no text: the person typed something wrong, and echoing it
could put a control sequence or a secret on the console. A flag may be given once, as
``--name value`` or ``--name=value``; a switch has no value; anything else is a usage error.
Nothing here reads a clock, the network or a setting of this PC.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from trader.admin.ctl.marketcheck import CheckPlan
from trader.admin.ctl.marketcheck.runner import MAX_WINDOW_S
from trader.admin.ctl.render import MAX_ROWS
from trader_domain.candles import PAGE_LIMIT, HistoryScope, Timeframe, parse_timeframe
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import SYMBOL_MAX_LENGTH
from trader_domain.market_models import StreamHost

FLAG_FAMILY: Final = "--family"
FLAG_FAMILIES: Final = "--families"
FLAG_SECONDS: Final = "--seconds"
FLAG_SYMBOLS: Final = "--symbols"
FLAG_ALL: Final = "--all"
FLAG_INTERVAL: Final = "--interval-s"
FLAG_LEVELS: Final = "--levels"
FLAG_HOST: Final = "--host"
FLAG_TIMEFRAME: Final = "--tf"
FLAG_LIMIT: Final = "--limit"
FLAG_VERIFY: Final = "--verify"
FLAG_SCOPE: Final = "--scope"
FLAG_FRAMES: Final = "--frames"
FLAG_RUN: Final = "--run"

DEFAULT_CHECK_SECONDS: Final = 60
"""Seconds the market check watches when ``--seconds`` is not given (the plan of the task T16)."""
DEFAULT_WATCH_SECONDS: Final = 300
"""Seconds ``market watch`` runs when ``--seconds`` is not given (Ctrl+C ends it earlier)."""
MAX_WATCH_SECONDS: Final = 86_400
"""Engineering bound, no document id: the longest ``market watch`` (one day)."""
DEFAULT_INTERVAL_S: Final = 5
"""Seconds between two blocks of ``market watch`` (the plan of the task T17)."""
MAX_INTERVAL_S: Final = 3_600
"""Engineering bound, no document id: the longest interval between two blocks of the watch."""
DEFAULT_BOOK_SECONDS: Final = 30
"""Seconds ``market book`` follows the book when ``--seconds`` is not given."""
DEFAULT_BOOK_LEVELS: Final = 5
"""Levels per side ``market book`` lists when ``--levels`` is not given (plan of the task T17)."""
MAX_BOOK_LEVELS: Final = MAX_ROWS
"""The most levels per side ``market book`` lists (the rows of any table of a report)."""
DEFAULT_CANDLE_LIMIT: Final = 100
"""Bars ``market candles`` reads when ``--limit`` is not given (the plan of the task T17)."""
MAX_CANDLE_LIMIT: Final = PAGE_LIMIT
"""The most bars one ``market candles`` read asks for: one page of 499 (decision D1)."""
DEFAULT_TIMEFRAME: Final = Timeframe.H1
DEFAULT_VERIFY_SECONDS: Final = 150
"""Seconds ``market candles --verify`` follows the 1m stream: at least two minutes close."""

_SECONDS_DIGITS: Final = 5
_NUMBER_DIGITS: Final = 4
_LIST_SEPARATOR: Final = ","
_SYMBOL_EXTRA_CHARS: Final = "_-"
FAMILY_WORDS: Final = MappingProxyType(
    {
        "perp": frozenset({ContractFamily.CRYPTO_PERPETUAL}),
        "quarterly": frozenset({ContractFamily.QUARTERLY_DELIVERY}),
        "tradfi": frozenset({ContractFamily.TRADIFI_PERPETUAL}),
        "coinm": frozenset({ContractFamily.COIN_M_PERPETUAL, ContractFamily.COIN_M_DELIVERY}),
    }
)
"""The four words of ``--family`` and ``--families`` and the contract families each one names."""
FAMILY_CHOICES: Final = "|".join(FAMILY_WORDS)
HOST_WORDS: Final = MappingProxyType({host.value: host for host in StreamHost})
"""The two words of ``--host`` and the stream host each one names."""
HOST_CHOICES: Final = "|".join(HOST_WORDS)
TIMEFRAME_CHOICES: Final = "|".join(frame.value for frame in Timeframe)
SCOPE_WORDS: Final = MappingProxyType({scope.value: scope for scope in HistoryScope})
SCOPE_CHOICES: Final = "|".join(SCOPE_WORDS)


class MarketUsageError(Exception):
    """The arguments do not fit the command. Carries no text: nothing typed is echoed."""


@dataclass(frozen=True, slots=True)
class UniverseArguments:
    """The parsed arguments of ``market universe``. Empty ``families`` means all four."""

    families: frozenset[ContractFamily]


@dataclass(frozen=True, slots=True)
class CheckArguments:
    """The parsed arguments of ``market check``.

    ``symbols`` and ``families`` choose the watch set (at most one of them is given; empty for
    both means the reference symbols); ``show_all`` prints every scored symbol.
    """

    seconds: int
    symbols: tuple[str, ...]
    families: frozenset[ContractFamily]
    show_all: bool


@dataclass(frozen=True, slots=True)
class WatchArguments:
    """The parsed arguments of ``market watch``: the watch set, the window and the interval."""

    seconds: int
    interval_s: int
    symbols: tuple[str, ...]
    families: frozenset[ContractFamily]
    show_all: bool


@dataclass(frozen=True, slots=True)
class BookArguments:
    """The parsed arguments of ``market book``. ``host`` None keeps ``stream.coinm_host``."""

    symbol: str
    seconds: int
    levels: int
    host: StreamHost | None


@dataclass(frozen=True, slots=True)
class CandlesArguments:
    """The parsed arguments of ``market candles``. ``seconds`` is the window of ``--verify``."""

    symbol: str
    timeframe: Timeframe
    limit: int
    verify: bool
    seconds: int


@dataclass(frozen=True, slots=True)
class BootstrapArguments:
    """The parsed arguments of ``market bootstrap``.

    ``scope`` None means "not chosen": the plan of all three scopes is printed, and ``--run``
    reads the watch scope. ``frames`` empty means the frames of the scope.
    """

    scope: HistoryScope | None
    frames: tuple[Timeframe, ...]
    run: bool


# --- the pieces --------------------------------------------------------------------------------


def flag_values(
    args: Sequence[str], valued: frozenset[str], switches: frozenset[str] = frozenset()
) -> tuple[dict[str, str], frozenset[str]]:
    """``--name value`` or ``--name=value`` pairs and the switches given.

    Raises:
        MarketUsageError: anything else, a repeated flag, a missing value or a value given to a
            switch.
    """
    found: dict[str, str] = {}
    given: set[str] = set()
    index = 0
    while index < len(args):
        name, equals, inline = args[index].partition("=")
        if name in switches and not equals and name not in given:
            given.add(name)
        elif name in valued and name not in found:
            if equals:
                found[name] = inline
            else:
                index += 1
                if index >= len(args):
                    raise MarketUsageError
                found[name] = args[index]
        else:
            raise MarketUsageError
        index += 1
    return found, frozenset(given)


def family_set(text: str) -> frozenset[ContractFamily]:
    """The families named by comma-separated words of ``FAMILY_WORDS``."""
    words = [part.strip().lower() for part in text.split(_LIST_SEPARATOR)]
    if not words or any(word not in FAMILY_WORDS for word in words):
        raise MarketUsageError
    return frozenset().union(*(FAMILY_WORDS[word] for word in words))


def _ascii_upper(text: str) -> str:
    """Upper case for the ASCII letters only (a symbol may hold other characters, BX-ENV-07)."""
    return "".join(char.upper() if char.isascii() else char for char in text)


def symbol_name(text: str) -> str:
    """One symbol as the exchange spells it: ASCII letters upper case, other characters kept."""
    name = _ascii_upper(text.strip())
    if (
        not 0 < len(name) <= SYMBOL_MAX_LENGTH
        or not name.isprintable()
        or not all(char.isalnum() or char in _SYMBOL_EXTRA_CHARS for char in name)
    ):
        raise MarketUsageError
    return name


def _bounded(text: str, low: int, high: int, digits: int) -> int:
    """A plain decimal number of ASCII digits from ``low`` to ``high``."""
    word = text.strip()
    if not word.isascii() or not word.isdigit() or len(word) > digits:
        raise MarketUsageError
    number = int(word)
    if not low <= number <= high:
        raise MarketUsageError
    return number


def window_seconds(text: str, high: int = MAX_WINDOW_S) -> int:
    """A window in whole seconds from 1 to ``high`` (default: the longest check, one hour)."""
    return _bounded(text, 1, high, _SECONDS_DIGITS)


def _symbol_list(text: str) -> tuple[str, ...]:
    return tuple(symbol_name(part) for part in text.split(_LIST_SEPARATOR))


def _watch_choice(
    values: dict[str, str],
) -> tuple[tuple[str, ...], frozenset[ContractFamily]]:
    """The symbols or the families a watching command was told to look at (at most one kind)."""
    if FLAG_SYMBOLS in values and FLAG_FAMILIES in values:
        raise MarketUsageError
    symbols = _symbol_list(values[FLAG_SYMBOLS]) if FLAG_SYMBOLS in values else ()
    families = family_set(values[FLAG_FAMILIES]) if FLAG_FAMILIES in values else frozenset()
    try:
        CheckPlan(symbols=symbols, families=families)
    except ValueError:
        raise MarketUsageError from None
    return symbols, families


def _symbol_first(args: Sequence[str]) -> tuple[str, Sequence[str]]:
    """The symbol that opens a command line (``market book SYMBOL ...``) and the words after it."""
    if not args or args[0].startswith("-"):
        raise MarketUsageError
    return symbol_name(args[0]), args[1:]


# --- the commands -----------------------------------------------------------------------------


def parse_universe_arguments(args: Sequence[str]) -> UniverseArguments:
    """Parse the arguments of ``market universe``. Nothing typed is ever echoed back.

    Raises:
        MarketUsageError: an unknown or repeated flag, a missing value, an unknown family word.
    """
    values, _ = flag_values(args, frozenset({FLAG_FAMILY}))
    families = family_set(values[FLAG_FAMILY]) if FLAG_FAMILY in values else frozenset()
    return UniverseArguments(families=families)


def parse_check_arguments(args: Sequence[str]) -> CheckArguments:
    """Parse the arguments of ``market check``. Nothing typed is ever echoed back.

    Raises:
        MarketUsageError: an unknown or repeated flag, a missing value, seconds outside 1 to
            ``MAX_WINDOW_S``, a bad or repeated symbol, an unknown family word, or both
            ``--symbols`` and ``--families`` (families narrow the default set, so with symbols
            they would mean nothing).
    """
    values, switches = flag_values(
        args, frozenset({FLAG_SECONDS, FLAG_SYMBOLS, FLAG_FAMILIES}), frozenset({FLAG_ALL})
    )
    seconds = (
        window_seconds(values[FLAG_SECONDS]) if FLAG_SECONDS in values else DEFAULT_CHECK_SECONDS
    )
    symbols, families = _watch_choice(values)
    return CheckArguments(
        seconds=seconds, symbols=symbols, families=families, show_all=FLAG_ALL in switches
    )


def parse_watch_arguments(args: Sequence[str]) -> WatchArguments:
    """Parse the arguments of ``market watch``. Nothing typed is ever echoed back.

    Raises:
        MarketUsageError: an unknown or repeated flag, a missing value, seconds outside 1 to
            ``MAX_WATCH_SECONDS``, an interval outside 1 to ``MAX_INTERVAL_S``, a bad or repeated
            symbol, an unknown family word, or both ``--symbols`` and ``--families``.
    """
    values, switches = flag_values(
        args,
        frozenset({FLAG_SECONDS, FLAG_INTERVAL, FLAG_SYMBOLS, FLAG_FAMILIES}),
        frozenset({FLAG_ALL}),
    )
    seconds = (
        window_seconds(values[FLAG_SECONDS], MAX_WATCH_SECONDS)
        if FLAG_SECONDS in values
        else DEFAULT_WATCH_SECONDS
    )
    interval = (
        _bounded(values[FLAG_INTERVAL], 1, MAX_INTERVAL_S, _SECONDS_DIGITS)
        if FLAG_INTERVAL in values
        else DEFAULT_INTERVAL_S
    )
    symbols, families = _watch_choice(values)
    return WatchArguments(
        seconds=seconds,
        interval_s=interval,
        symbols=symbols,
        families=families,
        show_all=FLAG_ALL in switches,
    )


def parse_book_arguments(args: Sequence[str]) -> BookArguments:
    """Parse the arguments of ``market book SYMBOL``. Nothing typed is ever echoed back.

    Raises:
        MarketUsageError: no symbol first, a bad symbol, an unknown or repeated flag, a missing
            value, seconds outside 1 to ``MAX_WINDOW_S``, levels outside 1 to ``MAX_BOOK_LEVELS``
            or a host word other than ``fstream`` and ``dstream``.
    """
    symbol, rest = _symbol_first(args)
    values, _ = flag_values(rest, frozenset({FLAG_SECONDS, FLAG_LEVELS, FLAG_HOST}))
    seconds = (
        window_seconds(values[FLAG_SECONDS]) if FLAG_SECONDS in values else DEFAULT_BOOK_SECONDS
    )
    levels = (
        _bounded(values[FLAG_LEVELS], 1, MAX_BOOK_LEVELS, _NUMBER_DIGITS)
        if FLAG_LEVELS in values
        else DEFAULT_BOOK_LEVELS
    )
    host = None
    if FLAG_HOST in values:
        word = values[FLAG_HOST].strip().lower()
        if word not in HOST_WORDS:
            raise MarketUsageError
        host = HOST_WORDS[word]
    return BookArguments(symbol=symbol, seconds=seconds, levels=levels, host=host)


def parse_candles_arguments(args: Sequence[str]) -> CandlesArguments:
    """Parse the arguments of ``market candles SYMBOL``. Nothing typed is ever echoed back.

    Raises:
        MarketUsageError: no symbol first, a bad symbol, an unknown or repeated flag, a missing
            value, a timeframe other than the eight of GL 0.5, a limit outside 1 to 499, seconds
            outside 1 to ``MAX_WINDOW_S``, or ``--seconds`` without ``--verify`` (it is the window
            of the verification and means nothing otherwise).
    """
    symbol, rest = _symbol_first(args)
    values, switches = flag_values(
        rest, frozenset({FLAG_TIMEFRAME, FLAG_LIMIT, FLAG_SECONDS}), frozenset({FLAG_VERIFY})
    )
    verify = FLAG_VERIFY in switches
    if FLAG_SECONDS in values and not verify:
        raise MarketUsageError
    timeframe = DEFAULT_TIMEFRAME
    if FLAG_TIMEFRAME in values:
        parsed = parse_timeframe(values[FLAG_TIMEFRAME].strip())
        if parsed is None:
            raise MarketUsageError
        timeframe = parsed
    limit = (
        _bounded(values[FLAG_LIMIT], 1, MAX_CANDLE_LIMIT, _NUMBER_DIGITS)
        if FLAG_LIMIT in values
        else DEFAULT_CANDLE_LIMIT
    )
    seconds = (
        window_seconds(values[FLAG_SECONDS]) if FLAG_SECONDS in values else DEFAULT_VERIFY_SECONDS
    )
    return CandlesArguments(
        symbol=symbol, timeframe=timeframe, limit=limit, verify=verify, seconds=seconds
    )


def parse_bootstrap_arguments(args: Sequence[str]) -> BootstrapArguments:
    """Parse the arguments of ``market bootstrap``. Nothing typed is ever echoed back.

    Raises:
        MarketUsageError: an unknown or repeated flag, a missing value, a scope other than
            ``watch``, ``universe`` and ``universe-full``, or a frame list that is empty, has an
            unknown timeframe or names one twice.
    """
    values, switches = flag_values(
        args, frozenset({FLAG_SCOPE, FLAG_FRAMES}), frozenset({FLAG_RUN})
    )
    scope = None
    if FLAG_SCOPE in values:
        word = values[FLAG_SCOPE].strip().lower()
        if word not in SCOPE_WORDS:
            raise MarketUsageError
        scope = SCOPE_WORDS[word]
    frames: tuple[Timeframe, ...] = ()
    if FLAG_FRAMES in values:
        parsed = [parse_timeframe(part.strip()) for part in values[FLAG_FRAMES].split(",")]
        chosen = [frame for frame in parsed if frame is not None]
        if len(chosen) != len(parsed) or len(set(chosen)) != len(chosen):
            raise MarketUsageError
        frames = tuple(chosen)
    return BootstrapArguments(scope=scope, frames=frames, run=FLAG_RUN in switches)
