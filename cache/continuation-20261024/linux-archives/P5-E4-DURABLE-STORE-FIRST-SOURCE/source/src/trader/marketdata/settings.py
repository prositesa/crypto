"""The settings of the market data hub: what the composition root hands in, with no default here.

"Which numbers does the hub run on, and where do they come from?" They come from the registry
(``trader.config.keys``), and the hub is not allowed to read the registry (contract AR-D-08-MD keeps
``trader.marketdata`` off ``trader.config``). So the composition root reads the keys, builds a
``MarketSettings`` with ``from_values`` and passes it in, next to the ``QualityPolicy`` of
``trader_domain.market_quality`` that it builds the same way from the ``data.*`` keys. A value that
is missing is refused, never defaulted: the one place a default exists is the registry.

Owner document: MARKET_INTELLIGENCE.md section 4 and section 11 (the universe refresh, the
    ``data.*`` keys); research/binance.md BX-CFG-09 (the 23 hour rotation), BX-CFG-17 (the refresh
    of ``exchangeInfo``) and BX-RL-06 (reconnects and the IP ban); GLOSSARY.md 2.14 (the ``data.``,
    ``stream.`` and ``book.`` namespaces: class H, AI reach NEVER); the Phase 3 design of
    2026-10-10 (decisions D5 to D9, D15 and tasks T10, T11 and T12).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The keys of this class today: ``data.exchange_info.refresh_s`` (task T10), the nine ``stream.*``
keys of the connection supervisor (task T11) and the eight ``book.*`` keys of the local order books
(task T12). The three ENUM keys (``stream.markprice_speed_s`` ``"1"``/``"3"``,
``stream.depth_speed_ms`` ``"100"``/``"250"``/``"500"`` and ``book.snapshot_limit`` ``"5"`` to
``"1000"``) are the numbers they name here, and ``book.watch_symbols`` (comma separated text in the
registry) is a tuple of symbols; an empty tuple means "the reference set", which the composition
root resolves by role (``trader.marketdata.universe.reference_symbols``).
"""

from collections.abc import Mapping
from enum import Enum
from types import MappingProxyType
from typing import Annotated, Final, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from trader_domain.exchange_models import SYMBOL_MAX_LENGTH
from trader_domain.market_models import StreamHost
from trader_domain.market_quality import BookPolicy

_PositiveInt = Annotated[int, Field(strict=True, gt=0)]
_MAX_ROTATE_AFTER_H: Final = 24
_MAX_BOOK_SYMBOLS: Final = 100
_MAX_BOOK_LEVELS: Final = 1000
MARK_PRICE_SPEEDS_S: Final = frozenset({1, 3})
"""The seconds between two mark price pushes that the exchange offers (LIVE 2026-10-10)."""
DEPTH_SPEEDS_MS: Final = frozenset({100, 250, 500})
"""The milliseconds between two diff depth pushes that the exchange offers (LIVE 2026-10-10)."""
DEPTH_SNAPSHOT_LIMITS: Final = frozenset({5, 10, 20, 50, 100, 500, 1000})
"""The ``limit`` values that ``/fapi/v1/depth`` and ``/dapi/v1/depth`` accept (the document and LIVE
2026-10-10 agree; any other value is refused by the exchange)."""
MIN_LEVELS_FACTOR: Final = 2
"""Chunk A hand-off H2-F5: a snapshot holds at least this many times ``book.min_levels`` levels per
side (the registry has the same rule between the two keys)."""

SETTINGS_KEYS: Final = MappingProxyType(
    {
        "data.exchange_info.refresh_s": "exchange_info_refresh_s",
        "stream.coinm_host": "coinm_host",
        "stream.markprice_speed_s": "markprice_speed_s",
        "stream.depth_speed_ms": "depth_speed_ms",
        "stream.compression": "compression",
        "stream.rotate_after_h": "rotate_after_h",
        "stream.reconnect.backoff_initial_ms": "backoff_initial_ms",
        "stream.reconnect.backoff_max_ms": "backoff_max_ms",
        "stream.reconnect.max_per_h": "reconnect_max_per_h",
        "stream.silence_abort_s": "silence_abort_s",
        "book.snapshot_limit": "book_snapshot_limit",
        "book.max_symbols": "book_max_symbols",
        "book.max_resyncs_per_hour": "book_max_resyncs_per_hour",
        "book.resync_cooloff_s": "book_resync_cooloff_s",
        "book.align_deadline_s": "book_align_deadline_s",
        "book.verify_max_age_s": "book_verify_max_age_s",
        "book.min_levels": "book_min_levels",
        "book.watch_symbols": "book_watch_symbols",
    }
)
"""Registry key name -> ``MarketSettings`` field, for every key the hub reads."""

_NUMBER_KEYS: Final = frozenset(
    {"stream.markprice_speed_s", "stream.depth_speed_ms", "book.snapshot_limit"}
)
"""The enum keys whose member is the text of a number (see ``_as_number``)."""


def _as_number(value: object) -> object:
    """The number named by an enum member such as ``MarkPriceSpeed.THREE_SECONDS`` (value ``"3"``).

    Anything else is returned as it is, so that the strict model refuses it with its own message.
    """
    raw = value.value if isinstance(value, Enum) else value
    if isinstance(raw, str) and raw.isascii() and raw.isdigit():
        return int(raw)
    return raw


def parse_symbol_list(value: object) -> object:
    """The symbols of a comma separated text (``book.watch_symbols``) as a tuple, repeats dropped.

    Blank parts are skipped; a symbol is checked by the model, not here. Anything that is not a
    text is returned as it is, so that the strict model refuses it with its own message.
    """
    if not isinstance(value, str):
        return value
    parts = (part.strip() for part in value.split(","))
    return tuple(dict.fromkeys(part for part in parts if part))


def _symbol_is_valid(symbol: str) -> bool:
    return (
        0 < len(symbol) <= SYMBOL_MAX_LENGTH
        and symbol.isprintable()
        and not any(char.isspace() for char in symbol)
    )


class MarketSettings(BaseModel):
    """The numbers of the hub, NO defaults (see the module docstring).

    ``exchange_info_refresh_s`` is ``data.exchange_info.refresh_s``: how often the listing of each
    host is read (decision D15). A listing older than three times this value makes the admission of
    its symbols UNKNOWN; while a quarterly delivery date is near, the universe tracker reads the
    listing faster (``trader.marketdata.universe``).

    The stream fields are the keys of the connection supervisor: ``coinm_host`` (decision D7) is the
    host that serves the per-symbol COIN-M streams; ``markprice_speed_s`` (1 or 3) and
    ``depth_speed_ms`` (100, 250 or 500) choose the stream names; ``compression`` is the value for
    the transport settings, which the composition root passes on; ``rotate_after_h`` (1 to 24) is
    the age at which a connection is replaced make-before-break; the three ``reconnect`` values are
    the first and the longest wait after a failed connection and the attempts per host per hour;
    ``silence_abort_s`` is the canary silence after which a connection is torn down.

    The book fields are the keys of the local order books: ``book_snapshot_limit`` (one of the
    seven limits of the exchange) is the depth of the snapshot that starts a book,
    ``book_max_symbols`` bounds the watch set, ``book_max_resyncs_per_hour`` and
    ``book_resync_cooloff_s`` ration the rebuilds of one book, ``book_align_deadline_s`` is the time
    a book has to join its snapshot to the stream, ``book_verify_max_age_s`` is how long a book
    counts as verified, ``book_min_levels`` is the fewest levels a side may hold, and
    ``book_watch_symbols`` the symbols chosen by the user (empty: the reference set).
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    exchange_info_refresh_s: _PositiveInt
    coinm_host: StreamHost
    markprice_speed_s: _PositiveInt
    depth_speed_ms: _PositiveInt
    compression: bool
    rotate_after_h: Annotated[int, Field(strict=True, ge=1, le=_MAX_ROTATE_AFTER_H)]
    backoff_initial_ms: _PositiveInt
    backoff_max_ms: _PositiveInt
    reconnect_max_per_h: _PositiveInt
    silence_abort_s: _PositiveInt
    book_snapshot_limit: _PositiveInt
    book_max_symbols: Annotated[int, Field(strict=True, ge=1, le=_MAX_BOOK_SYMBOLS)]
    book_max_resyncs_per_hour: _PositiveInt
    book_resync_cooloff_s: _PositiveInt
    book_align_deadline_s: _PositiveInt
    book_verify_max_age_s: _PositiveInt
    book_min_levels: Annotated[int, Field(strict=True, ge=1, le=_MAX_BOOK_LEVELS)]
    book_watch_symbols: tuple[str, ...]

    @model_validator(mode="after")
    def _values_are_coherent(self) -> Self:
        if self.markprice_speed_s not in MARK_PRICE_SPEEDS_S:
            raise ValueError("markprice_speed_s is 1 or 3")
        if self.depth_speed_ms not in DEPTH_SPEEDS_MS:
            raise ValueError("depth_speed_ms is 100, 250 or 500")
        if self.backoff_initial_ms > self.backoff_max_ms:
            raise ValueError("backoff_initial_ms must not exceed backoff_max_ms")
        if self.book_snapshot_limit not in DEPTH_SNAPSHOT_LIMITS:
            raise ValueError("book_snapshot_limit is one of 5, 10, 20, 50, 100, 500, 1000")
        if self.book_snapshot_limit < MIN_LEVELS_FACTOR * self.book_min_levels:
            raise ValueError("book_snapshot_limit must be at least twice book_min_levels")
        if not all(_symbol_is_valid(symbol) for symbol in self.book_watch_symbols):
            raise ValueError("book_watch_symbols holds a text that is not a symbol")
        if len(set(self.book_watch_symbols)) != len(self.book_watch_symbols):
            raise ValueError("book_watch_symbols names a symbol twice")
        if len(self.book_watch_symbols) > self.book_max_symbols:
            raise ValueError("book_watch_symbols names more symbols than book_max_symbols")
        return self

    def book_policy(self) -> BookPolicy:
        """The two ``book.*`` thresholds that the book verdict reads (``evaluate_book``)."""
        return BookPolicy(
            verify_max_age_s=self.book_verify_max_age_s,
            max_resyncs_per_hour=self.book_max_resyncs_per_hour,
        )

    @classmethod
    def from_values(cls, values: Mapping[str, object]) -> Self:
        """Build the settings from registry values (key name -> value); other keys are ignored.

        Raises:
            ValueError: a key of ``SETTINGS_KEYS`` is missing or has the wrong type. Nothing is
                defaulted.
        """
        missing = [key for key in SETTINGS_KEYS if key not in values]
        if missing:
            raise ValueError("market hub keys missing: " + ", ".join(missing))
        return cls.model_validate(
            {SETTINGS_KEYS[key]: _convert(key, values[key]) for key in SETTINGS_KEYS}
        )


def _convert(key: str, value: object) -> object:
    """The registry value of ``key`` in the form of its field."""
    if key in _NUMBER_KEYS:
        return _as_number(value)
    if key == "book.watch_symbols":
        return parse_symbol_list(value)
    return value
