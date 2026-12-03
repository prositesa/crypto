"""Selected PAPER display facts; no execution input or financial arithmetic.

The Store keeps original FinancialCut/ResultBatch objects private to Core. This
shape alone crosses the display boundary. Cash is an exact original scalar or
an explicit unavailable value, always beside its original asset coordinate.
"""

from codecs import iterencode
from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields
from hashlib import sha256
from typing import Literal, cast

from pydantic import StrictBool, TypeAdapter

from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import JsonObject, Sha256Hex, plain_object
from trader_domain.venue_models import NativeTime, Text, VenueScope
from trader_domain.venues import VenueId


@dataclass(frozen=True, slots=True)
class PaperAmountView:
    value: str | None
    status: Literal["KNOWN", "UNKNOWN", "SCALAR_UNAVAILABLE"]


@dataclass(frozen=True, slots=True)
class PaperAccountSourceRef:
    sequence: int
    event_id: str
    kind: str
    audit_sequence: int
    audit_sha256: str
    payload_sha256: str
    revision: int | None
    transition_sha256: str | None


@dataclass(frozen=True, slots=True)
class PaperAccountReadCut:
    venue_id: str
    segment: str
    source_sequence: int
    financial_revision: int | None
    financial_sha256: str | None
    financial_as_of_utc_ns: int | None
    scope_head: PaperAccountSourceRef | None
    financial_source: PaperAccountSourceRef | None
    coverage_complete: bool
    audit_database: str
    audit_sequence: int
    audit_sha256: str

    def source_identity(self) -> tuple[object, ...]:
        """Delivery ACKs can advance the audit head without changing display facts."""
        return (
            self.venue_id,
            self.segment,
            self.source_sequence,
            self.financial_revision,
            self.financial_sha256,
            self.scope_head,
            self.financial_source,
            self.coverage_complete,
        )


@dataclass(frozen=True, slots=True)
class PaperBalanceView:
    venue_id: str
    segment: str
    pool_id: str
    asset: str
    wallet: PaperAmountView
    available_cash: PaperAmountView
    margin: PaperAmountView
    realized_pnl: PaperAmountView
    unrealized_pnl: PaperAmountView
    commissions: PaperAmountView
    funding: PaperAmountView


@dataclass(frozen=True, slots=True)
class PaperPositionView:
    key: str
    quantity_unit: str
    signed_quantity: PaperAmountView
    entry_price: PaperAmountView
    stored_mark: PaperAmountView
    stored_mark_utc_ns: int | None
    leverage: int
    source: PaperAccountSourceRef


@dataclass(frozen=True, slots=True)
class PaperOrderView:
    key: str
    kind: Literal["ORDER", "ALGO"]
    order_id: str
    client_id: str | None
    side: str
    quantity_unit: str | None
    margin_asset: str | None
    order_type: str
    status: str
    quantity: PaperAmountView
    executed_quantity: PaperAmountView
    price: PaperAmountView
    trigger_price: PaperAmountView
    update_time_ms: int | None
    source: PaperAccountSourceRef


@dataclass(frozen=True, slots=True)
class PaperFillView:
    key: str
    trade_id: str
    order_id: str
    client_id: str | None
    side: str
    quantity_unit: str | None
    quantity: PaperAmountView
    price: PaperAmountView
    commission: PaperAmountView
    commission_asset: str | None
    realized_pnl: PaperAmountView
    realized_pnl_asset: str | None
    event_time_ms: int
    gap_replay: bool
    source: PaperAccountSourceRef


@dataclass(frozen=True, slots=True)
class PaperGapView:
    key: str
    saved_event_id: str
    saved_sequence: int
    saved_revision: int
    processed_utc_ns: int
    restart_utc_ns: int


@dataclass(frozen=True, slots=True)
class PaperResultView:
    source: PaperAccountSourceRef
    from_utc_ns: int
    through_utc_ns: int
    quality: str
    coverage_complete: bool
    unreplayed_gaps: tuple[PaperGapView, ...]


@dataclass(frozen=True, slots=True)
class PaperAccountFrame:
    cut: PaperAccountReadCut
    initialized: bool
    after_sequence: int
    next_sequence: int
    has_more: bool
    balances: tuple[PaperBalanceView, ...]
    positions: tuple[PaperPositionView, ...]
    orders: tuple[PaperOrderView, ...]
    fills: tuple[PaperFillView, ...]
    results: tuple[PaperResultView, ...]
    source_bytes: int
    source_budget_basis: Literal["ORIGINAL_REPLAY_PAYLOAD_PREFIX"]
    schema: Literal["paper.account.page.v1"] = "paper.account.page.v1"
    book: Literal["PAPER"] = "PAPER"

    def payload(self) -> JsonObject:
        """Only these selected fields are transportable, never a FinancialCut dump."""
        return plain_object(asdict(self))


_CUT_FIELDS = frozenset(item.name for item in fields(PaperAccountReadCut))
_REF_FIELDS = frozenset(item.name for item in fields(PaperAccountSourceRef))
_CUT_HASH: TypeAdapter[str] = TypeAdapter(Sha256Hex)
_CUT_TEXT: TypeAdapter[str] = TypeAdapter(Text)
_CUT_UINT: TypeAdapter[int] = TypeAdapter(NativeTime)
_CUT_BOOL: TypeAdapter[bool] = TypeAdapter(StrictBool)


def paper_account_cut_sha256(cut: PaperAccountReadCut) -> str:
    """SHA-256 of ONLY the existing semantic source_identity, in canonical JSON.

    The exact array is [venue_id, segment, source_sequence, financial_revision,
    financial_sha256, scope_head, financial_source, coverage_complete]. Only
    its two existing reference dataclasses become their existing asdict/Frame
    wire objects; tuples/primitives/None use the original canonical encoder.
    The informational outer audit head and financial_as_of_utc_ns are excluded
    by source_identity itself. This digest is DATA, never source authority.
    """
    identity = tuple(
        plain_object(asdict(value)) if isinstance(value, PaperAccountSourceRef) else value
        for value in cut.source_identity()
    )
    return sha256(canonical_bytes(identity)).hexdigest()


def _cut_object(value: object, expected: frozenset[str]) -> Mapping[str, object]:
    if not isinstance(value, Mapping) or set(value) != expected:
        raise ValueError("PAPER_ACCOUNT_CUT_CLOSED_FIELDS_REQUIRED")
    # Exact existing field names above establish string keys; values remain untrusted.
    return cast("Mapping[str, object]", value)


def _cut_integer(value: object, *, positive: bool = False) -> int:
    result = _CUT_UINT.validate_python(value, strict=True)
    if positive and result == 0:
        raise ValueError("PAPER_ACCOUNT_CUT_POSITIVE_INTEGER_REQUIRED")
    return result


def _cut_optional_integer(value: object, *, positive: bool = False) -> int | None:
    return None if value is None else _cut_integer(value, positive=positive)


def _cut_optional_hash(value: object) -> str | None:
    return None if value is None else _CUT_HASH.validate_python(value, strict=True)


def _cut_reference(value: object) -> PaperAccountSourceRef | None:
    if value is None:
        return None
    source = _cut_object(value, _REF_FIELDS)
    return PaperAccountSourceRef(
        sequence=_cut_integer(source["sequence"], positive=True),
        event_id=_CUT_HASH.validate_python(source["event_id"], strict=True),
        kind=_CUT_TEXT.validate_python(source["kind"], strict=True),
        audit_sequence=_cut_integer(source["audit_sequence"], positive=True),
        audit_sha256=_CUT_HASH.validate_python(source["audit_sha256"], strict=True),
        payload_sha256=_CUT_HASH.validate_python(source["payload_sha256"], strict=True),
        revision=_cut_optional_integer(source["revision"], positive=True),
        transition_sha256=_cut_optional_hash(source["transition_sha256"]),
    )


def _cut_raw_bytes(value: bytes | str, *, max_bytes: int | None) -> bytes:
    """Bound raw input before JSON parsing or a combined UTF-8 allocation."""
    if type(max_bytes) is not int or max_bytes <= 0:
        raise ValueError("PAPER_ACCOUNT_CUT_RAW_BYTE_BOUND_REQUIRED")
    if isinstance(value, bytes):
        if len(value) > max_bytes:
            raise ValueError("PAPER_ACCOUNT_CUT_RAW_BYTES_EXCEEDED")
        return value
    text = str.__str__(value)
    if len(text) > max_bytes:  # UTF-8 cannot contain fewer bytes than Unicode characters.
        raise ValueError("PAPER_ACCOUNT_CUT_RAW_BYTES_EXCEEDED")
    size = 0
    try:
        # The original UTF-8 support emits one bounded character at a time.
        for part in iterencode(text, "utf-8", errors="strict"):
            size += len(part)
            if size > max_bytes:
                raise ValueError("PAPER_ACCOUNT_CUT_RAW_BYTES_EXCEEDED")
    except UnicodeEncodeError:
        # Same public canonical JSON error/policy as its original text encoder.
        raise CanonicalJsonError("text holds a lone surrogate: it is not Unicode") from None
    return text.encode("utf-8")  # The measured combined allocation is now <= the caller bound.


def decode_paper_account_cut(
    value: object, *, expected_sha256: str | None = None, max_bytes: int | None = None
) -> PaperAccountReadCut:
    """Decode the existing closed cut shape and optionally bind envelope to body.

    Raw bytes/text require an explicit positive caller max_bytes before the
    original strict JSON reader runs. The caller supplies its native frame
    admission, never an allowance inferred from this payload's own length.
    Mapping copies have already crossed the caller's bounded wire parser and
    remain unchanged; no creator/identity evidence or database lookup exists.
    Digest mismatch is invalid transport DATA (ValueError). It is separate from
    a repository's verified-current-cut/request comparison and its 409 outcome.
    Optional source facts remain None; decoding invents no missing facts.
    """
    if isinstance(value, bytes | str):
        value = loads_strict(_cut_raw_bytes(value, max_bytes=max_bytes))
    data = _cut_object(value, _CUT_FIELDS)
    venue = VenueId(_CUT_TEXT.validate_python(data["venue_id"], strict=True))
    segment = ContractVenue(_CUT_TEXT.validate_python(data["segment"], strict=True))
    scope = VenueScope(book=RiskBook.PAPER, venue_id=venue, segment=segment)
    database = _CUT_TEXT.validate_python(data["audit_database"], strict=True)
    if database != "paper.db":
        raise ValueError("PAPER_ACCOUNT_CUT_PAPER_DATABASE_REQUIRED")
    result = PaperAccountReadCut(
        venue_id=scope.venue_id.value,
        segment=scope.segment.value,
        source_sequence=_cut_integer(data["source_sequence"]),
        financial_revision=_cut_optional_integer(data["financial_revision"], positive=True),
        financial_sha256=_cut_optional_hash(data["financial_sha256"]),
        financial_as_of_utc_ns=_cut_optional_integer(data["financial_as_of_utc_ns"]),
        scope_head=_cut_reference(data["scope_head"]),
        financial_source=_cut_reference(data["financial_source"]),
        coverage_complete=_CUT_BOOL.validate_python(data["coverage_complete"], strict=True),
        audit_database=database,
        audit_sequence=_cut_integer(data["audit_sequence"]),
        audit_sha256=_CUT_HASH.validate_python(data["audit_sha256"], strict=True),
    )
    if expected_sha256 is not None:
        expected = _CUT_HASH.validate_python(expected_sha256, strict=True)
        if paper_account_cut_sha256(result) != expected:
            raise ValueError("PAPER_ACCOUNT_CUT_ENVELOPE_BODY_HASH_MISMATCH")
    return result
