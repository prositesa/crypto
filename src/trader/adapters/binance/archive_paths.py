"""BT2 exact public FUTURES archive names, never a URL or a network client.

P12 PLAN BT2 and retained hist-data S3 inventories: um, daily/monthly, the named public
dataset directories. Coin-margined (cm) archives are not read (COIN-M-REMOVED-20261127).
Symbol/segment are routing identities; ContractFamily must come from an actual listing
epoch, never the archive folder. Spot/microseconds are not here.
"""

import hashlib
import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import (
    InstrumentKey,
    MarginModel,
    margin_model_of,
    require_binance_segment,
)

DAY_MS = 86_400_000
_MONTHS_PER_YEAR = 12
_CANDLE_COMPONENTS = 8
_PLAIN_COMPONENTS = 7
_EPOCH = date(1970, 1, 1)
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}(?:-[0-9]{2})?")
_CHECKSUM = re.compile(rb"([0-9a-f]{64})  ([^\r\n]+)\n?")


class ArchiveKind(StrEnum):
    KLINES = "klines"
    MARK_KLINES = "markPriceKlines"
    INDEX_KLINES = "indexPriceKlines"
    FUNDING_RATE = "fundingRate"
    AGG_TRADES = "aggTrades"
    METRICS = "metrics"
    BOOK_DEPTH = "bookDepth"


class ArchiveFrequency(StrEnum):
    DAILY = "daily"
    MONTHLY = "monthly"


_KLINE_KINDS = (ArchiveKind.KLINES, ArchiveKind.MARK_KLINES, ArchiveKind.INDEX_KLINES)
_SEGMENTS = {"um": ContractVenue.USD_M}


@dataclass(frozen=True, slots=True)
class ArchivePath:
    key: InstrumentKey
    kind: ArchiveKind
    frequency: ArchiveFrequency
    period: date
    timeframe: Timeframe | None
    checksum: bool = False

    def __post_init__(self) -> None:
        if type(self.key) is not InstrumentKey or type(self.kind) is not ArchiveKind:
            raise TypeError("archive path requires native key and dataset kind")
        segment = require_binance_segment(self.key.segment)
        if margin_model_of(segment) is not MarginModel.BINANCE_USDM:
            raise ValueError("lab archive paths are Binance USD-M only (COIN-M-REMOVED-20261127)")
        object.__setattr__(self, "key", InstrumentKey(self.key.segment, self.key.symbol))
        if self.key.symbol == "__HIVE_DEFAULT_PARTITION__":
            raise ValueError("archive partition marker is not an instrument symbol")
        if (
            type(self.frequency) is not ArchiveFrequency
            or type(self.period) is not date
            or type(self.checksum) is not bool
        ):
            raise TypeError("archive frequency, date and checksum flag are exact native types")
        if self.period < _EPOCH or (
            self.frequency is ArchiveFrequency.MONTHLY and self.period.day != 1
        ):
            raise ValueError("archive period is a nonnegative UTC day or first day of a month")
        if (self.kind in _KLINE_KINDS and type(self.timeframe) is not Timeframe) or (
            self.kind not in _KLINE_KINDS and self.timeframe is not None
        ):
            raise ValueError("only candle archive kinds carry a supported timeframe")
        if self.kind is ArchiveKind.FUNDING_RATE and self.frequency is not ArchiveFrequency.MONTHLY:
            raise ValueError("P12 funding archive route is monthly")
        if (
            self.kind in (ArchiveKind.METRICS, ArchiveKind.BOOK_DEPTH)
            and self.frequency is not ArchiveFrequency.DAILY
        ):
            raise ValueError("P12 metrics/bookDepth archive routes are daily")
        self.period_bounds_ms()

    def period_bounds_ms(self) -> tuple[int, int]:
        start = (self.period - _EPOCH).days * DAY_MS
        if self.frequency is ArchiveFrequency.DAILY:
            return start, start + DAY_MS
        year = self.period.year + int(self.period.month == _MONTHS_PER_YEAR)
        month = self.period.month % _MONTHS_PER_YEAR + 1
        end = (date(year, month, 1) - _EPOCH).days * DAY_MS
        return start, end

    @property
    def filename(self) -> str:
        period = (
            self.period.isoformat()
            if self.frequency is ArchiveFrequency.DAILY
            else self.period.isoformat()[:7]
        )
        part = self.timeframe.value if self.timeframe is not None else self.kind.value
        suffix = ".CHECKSUM" if self.checksum else ""
        return f"{self.key.symbol}-{part}-{period}.zip{suffix}"

    @property
    def relative_path(self) -> str:
        parts = ["data", "futures", "um", self.frequency.value, self.kind.value, self.key.symbol]
        if self.timeframe is not None:
            parts.append(self.timeframe.value)
        return "/".join((*parts, self.filename))


def parse_archive_path(name: str) -> ArchivePath:
    if type(name) is not str or "\\" in name or any(ord(char) < ord(" ") for char in name):
        raise ValueError("not a canonical public futures archive path")
    parts = name.split("/")
    if (
        len(parts) not in (_PLAIN_COMPONENTS, _CANDLE_COMPONENTS)
        or parts[:2] != ["data", "futures"]
        or parts[2] not in _SEGMENTS
    ):
        raise ValueError("not an allowed public futures archive route")
    try:
        parsed = _parse_identity(parts)
    except (ValueError, IndexError):
        raise ValueError("not an allowed public futures archive identity") from None
    if parsed.relative_path != name:
        raise ValueError("archive path must be its exact canonical spelling")
    return parsed


def _parse_identity(parts: list[str]) -> ArchivePath:
    kind = ArchiveKind(parts[4])
    timeframe = Timeframe(parts[6]) if len(parts) == _CANDLE_COMPONENTS else None
    checksum = parts[-1].endswith(".CHECKSUM")
    filename = parts[-1].removesuffix(".CHECKSUM")
    if not filename.endswith(".zip"):
        raise ValueError("archive suffix must be .zip or .zip.CHECKSUM")
    prefix = f"{parts[5]}-{timeframe.value if timeframe is not None else kind.value}-"
    text = filename.removeprefix(prefix).removesuffix(".zip")
    if not filename.startswith(prefix) or _DATE.fullmatch(text) is None:
        raise ValueError("archive filename must bind its symbol, dataset and calendar period")
    frequency = ArchiveFrequency(parts[3])
    if (frequency is ArchiveFrequency.DAILY) != (len(text) == len("2000-01-01")):
        raise ValueError("archive calendar precision must match its frequency")
    period = date.fromisoformat(text if frequency is ArchiveFrequency.DAILY else text + "-01")
    return ArchivePath(
        InstrumentKey(_SEGMENTS[parts[2]], parts[5]),
        kind,
        frequency,
        period,
        timeframe,
        checksum,
    )


def verify_checksum(archive: ArchivePath, checksum: bytes, data: bytes) -> bool:
    """Hash supplied bytes and bind the exact basename; never fetch or open anything."""
    if archive.checksum or type(checksum) is not bytes or type(data) is not bytes:
        return False
    match = _CHECKSUM.fullmatch(checksum)
    return (
        match is not None
        and match[2] == archive.filename.encode("utf-8")
        and match[1].decode("ascii") == hashlib.sha256(data).hexdigest()
    )
