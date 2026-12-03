"""Bounded source-read facts; none of these records acknowledge financial application."""

from dataclasses import dataclass
from typing import Literal

from trader_domain.data_manifest import ManifestFile
from trader_domain.event_archive import EventArchiveAssociation

type EventOrderKey = tuple[int, int, str, str, int, str]
type EventReadEnd = Literal["OPEN", "EOF", "CLOSED", "FAILED"]


@dataclass(frozen=True, slots=True)
class EventReadPrefix:
    byte_offset: int
    event_count: int
    sha256: str
    first_order_key: EventOrderKey | None
    last_order_key: EventOrderKey | None
    min_exchange_ns: int | None
    max_exchange_ns: int | None
    min_available_ns: int | None
    max_available_ns: int | None


@dataclass(frozen=True, slots=True)
class EventReadReceipt:
    """Original parser and iterator progress, including failures and early closure."""

    manifest_sha256: str
    source: ManifestFile
    association_file: ManifestFile | None
    association: EventArchiveAssociation | None
    verified_bytes: int
    verified_sha256: str
    parsed: EventReadPrefix
    returned: EventReadPrefix
    end: EventReadEnd
    error_type: str | None
    cleanup_error_type: str | None
    local_cleanup_pending: bool
    kind: Literal["SOURCE_READ_ONLY"] = "SOURCE_READ_ONLY"
