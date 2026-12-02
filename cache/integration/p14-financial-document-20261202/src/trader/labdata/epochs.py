"""BT6 epoch construction: InstrumentEpoch rows from supplied bar summaries and listing facts.

Owner document: .cache/p12-design/PLAN.md section 4.7 Survivorship and BT6. The plan names
``labdata/universe.py`` for this work; it lives in this sibling module so the reviewed BT1/BT6
lookup file stays untouched, and its output is the existing ``InstrumentEpoch`` that
``universe.UniverseIndex`` already consumes through ``DataManifest``.

Rules (section 4.7):

* An epoch runs from the first bar with volume > 0 (or, when no bar is supplied, onboardDate)
  to the KNOWN deliveryDate or the close of the last bar with volume > 0, whichever is earlier.
  Dead bars (volume 0) after that end are never inside an epoch; a folder of dead bars only
  yields no epoch; traded bars after a known delivery are post-delist and never tradable.
* A deliveryDate is KNOWN only when it is not later than the exchangeInfo snapshot that reported
  it (``observed_ns``). A later date (a scheduled quarter, the far-future perpetual sentinel) is
  not an end: no exclusion ever comes from a future delist date.
* Status, today's volume and the price path are never consulted for membership. Status is checked
  only for consistency (a SETTLING listing reports its settlement date).
* Every archive folder is its own instrument key, exactly as the venue names it: a
  ``...SETTLED`` folder is its own epoch and is never merged into the live symbol's epoch.
  Names are never classified by their look (contract_family doctrine).
* Output is deterministic: independent of folder, fact and bar input order.

All inputs are caller-supplied DATA, not authenticated archive or venue proofs. No network,
file, SQL, clock read or trading authority. Timestamps are integer UTC nanoseconds.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily
from trader_domain.data_manifest import InstrumentEpoch
from trader_domain.exchange_models import SymbolStatus
from trader_domain.lab_vocab import INT64_MAX, MAX_REF_CHARS
from trader_domain.learn_stats import native_decimal
from trader_domain.venues import InstrumentKey

MAX_FOLDERS: Final = 100_000
MAX_FACTS: Final = 100_000
MAX_BARS_PER_FOLDER: Final = 10_000_000
"""Engineering allocation bounds (about 1,400 folders; one 1m folder of 15 years is ~7.9 M bars)."""
_SHA256_HEX_CHARS: Final = 64
_HEX: Final = frozenset("0123456789abcdef")


class EpochError(ValueError):
    """Supplied bars or listing facts refused as inconsistent or out of contract."""


def _ns(value: int, what: str) -> int:
    if type(value) is not int or not 0 <= value <= INT64_MAX:
        raise EpochError(f"{what} is a native bounded nonnegative integer timestamp")
    return value


def _ref(value: str) -> str:
    if type(value) is not str or not 0 < len(value) <= MAX_REF_CHARS:
        raise EpochError("source reference is a bounded nonempty native string")
    return value


def _sha(value: str) -> str:
    if type(value) is not str or len(value) != _SHA256_HEX_CHARS or not set(value) <= _HEX:
        raise EpochError("source digest is lower-case sha256 hex")
    return value


def _key(value: InstrumentKey) -> InstrumentKey:
    if type(value) is not InstrumentKey:
        raise EpochError("instrument is the existing native InstrumentKey")
    return InstrumentKey(value.segment, value.symbol)


def _family(value: ContractFamily) -> ContractFamily:
    if type(value) is not ContractFamily:
        raise EpochError("contract family is the existing closed enum")
    return value


def _multiplier(value: Decimal) -> Decimal:
    number = native_decimal(value)
    if number <= 0:
        raise EpochError("contract multiplier is positive")
    return number


@dataclass(frozen=True, slots=True)
class BarSummary:
    """One supplied kline summary. ``close`` is carried DATA, never a membership input."""

    open_time_ns: int
    volume: Decimal
    trades: int
    close: Decimal

    def __post_init__(self) -> None:
        _ns(self.open_time_ns, "bar open time")
        if native_decimal(self.volume) < 0:
            raise EpochError("bar volume is nonnegative")
        if type(self.trades) is not int or not 0 <= self.trades <= INT64_MAX:
            raise EpochError("bar trade count is a bounded nonnegative integer")
        if self.volume == 0 and self.trades != 0:
            raise EpochError("a zero-volume bar with trades is inconsistent supplied data")
        if native_decimal(self.close) < 0:
            raise EpochError("bar close is nonnegative")


@dataclass(frozen=True, slots=True)
class FolderBars:
    """The bar summaries of one archive symbol folder, keyed exactly as the venue names it."""

    key: InstrumentKey
    family: ContractFamily
    contract_multiplier: Decimal
    bar_interval_ns: int
    bars: tuple[BarSummary, ...]
    source_ref: str
    source_sha256: str

    def __post_init__(self) -> None:
        _key(self.key)
        _family(self.family)
        _multiplier(self.contract_multiplier)
        if _ns(self.bar_interval_ns, "bar interval") == 0:
            raise EpochError("bar interval is positive")
        if type(self.bars) is not tuple or len(self.bars) > MAX_BARS_PER_FOLDER:
            raise EpochError("folder bars are a bounded immutable tuple")
        if any(type(bar) is not BarSummary for bar in self.bars):
            raise EpochError("folder bars are BarSummary rows")
        if len({bar.open_time_ns for bar in self.bars}) != len(self.bars):
            raise EpochError("folder bars have distinct open times")
        _ref(self.source_ref)
        _sha(self.source_sha256)


@dataclass(frozen=True, slots=True)
class ListingFacts:
    """One exchangeInfo row as observed at ``observed_ns`` (onboard/delivery converted to ns)."""

    key: InstrumentKey
    family: ContractFamily
    contract_multiplier: Decimal
    status: SymbolStatus
    observed_ns: int
    onboard_ns: int | None
    delivery_ns: int | None
    source_ref: str
    source_sha256: str

    def __post_init__(self) -> None:
        _key(self.key)
        _family(self.family)
        _multiplier(self.contract_multiplier)
        if type(self.status) is not SymbolStatus:
            raise EpochError("listing status is the existing closed enum")
        _ns(self.observed_ns, "snapshot time")
        if self.onboard_ns is not None:
            _ns(self.onboard_ns, "onboard date")
            if self.onboard_ns > self.observed_ns:
                raise EpochError("a snapshot cannot report an onboard date after itself")
        if self.delivery_ns is not None:
            _ns(self.delivery_ns, "delivery date")
        if self.status is SymbolStatus.SETTLING and self.delivery_ns is None:
            raise EpochError("a SETTLING listing reports its settlement date")
        _ref(self.source_ref)
        _sha(self.source_sha256)


def _instrument(key: InstrumentKey) -> InstrumentKey:
    """Each folder is its own key exactly as named: a ``...SETTLED`` folder is never merged."""
    return _key(key)


def _traded(bar: BarSummary) -> bool:
    """A bar is live only when something traded in it; price and status are not consulted."""
    return bar.volume > 0


def _known_delivery(facts: ListingFacts | None) -> int | None:
    """A delivery date is an end only once the snapshot that reports it is not before it."""
    if facts is None or facts.delivery_ns is None or facts.delivery_ns > facts.observed_ns:
        return None
    return facts.delivery_ns


def _clip(end: int | None, delivery: int | None) -> int | None:
    """The earlier of the traded end and the known delivery; post-delist bars stay outside."""
    if delivery is None:
        return end
    return delivery if end is None else min(end, delivery)


def _bounds(folder: FolderBars | None, facts: ListingFacts | None) -> tuple[int, int | None] | None:
    delivery = _known_delivery(facts)
    if folder is not None and folder.bars:
        traded = sorted(bar.open_time_ns for bar in folder.bars if _traded(bar))
        if not traded:
            return None  # a folder of dead bars only is never tradable
        last_close = traded[-1] + folder.bar_interval_ns
        if last_close > INT64_MAX:
            raise EpochError("last traded bar closes beyond the timestamp domain")
        return traded[0], _clip(last_close, delivery)
    if facts is None or facts.onboard_ns is None:
        return None
    return facts.onboard_ns, _clip(None, delivery)


def _source(folder: FolderBars, facts: ListingFacts | None) -> tuple[str, str]:
    if facts is None:
        return folder.source_ref, folder.source_sha256
    # Derivation identity of both supplied inputs; not an authenticated archive hash.
    digest = canonical_sha256(
        [
            "epoch-sources-v1",
            folder.source_ref,
            folder.source_sha256,
            facts.source_ref,
            facts.source_sha256,
        ]
    )
    return folder.source_ref, digest


def _epoch_of(
    key: InstrumentKey, folder: FolderBars | None, facts: ListingFacts | None
) -> InstrumentEpoch | None:
    if (
        folder is not None
        and facts is not None
        and (
            folder.family is not facts.family
            or folder.contract_multiplier != facts.contract_multiplier
        )
    ):
        raise EpochError("archive folder and listing facts disagree on the contract")
    bounds = _bounds(folder, facts)
    if bounds is None:
        return None
    start, end = bounds
    if end is not None and end <= start:
        raise EpochError("known delivery precedes the first traded bar: inconsistent inputs")
    origin: FolderBars | ListingFacts
    if folder is not None:
        origin = folder
        source_ref, source_sha256 = _source(folder, facts)
    elif facts is not None:
        origin = facts
        source_ref, source_sha256 = facts.source_ref, facts.source_sha256
    else:
        return None
    return InstrumentEpoch(
        key=key,
        family=origin.family,
        epoch_id=f"{key.text}@{start}",
        listed_from_ns=start,
        listed_to_ns=end,
        contract_multiplier=origin.contract_multiplier,
        source_ref=source_ref,
        source_sha256=source_sha256,
    )


def build_epochs(
    folders: tuple[FolderBars, ...], facts: tuple[ListingFacts, ...]
) -> tuple[InstrumentEpoch, ...]:
    """Union of archive folders and exchangeInfo rows, one epoch per key, in epoch-id order."""
    if type(folders) is not tuple or len(folders) > MAX_FOLDERS:
        raise EpochError("archive folders are a bounded immutable tuple")
    if type(facts) is not tuple or len(facts) > MAX_FACTS:
        raise EpochError("listing facts are a bounded immutable tuple")
    if any(type(x) is not FolderBars for x in folders) or any(
        type(x) is not ListingFacts for x in facts
    ):
        raise EpochError("inputs are FolderBars and ListingFacts rows")
    by_folder = {_instrument(x.key): x for x in folders}
    by_facts = {_instrument(x.key): x for x in facts}
    if len(by_folder) != len(folders) or len(by_facts) != len(facts):
        raise EpochError("one folder and one listing row per instrument key")
    epochs = (
        _epoch_of(key, by_folder.get(key), by_facts.get(key))
        for key in sorted(by_folder.keys() | by_facts.keys(), key=lambda x: x.text)
    )
    return tuple(sorted((x for x in epochs if x is not None), key=lambda x: x.epoch_id))
