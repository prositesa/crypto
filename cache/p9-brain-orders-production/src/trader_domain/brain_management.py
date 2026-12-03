"""Sparse recovered-position MANAGEMENT facts and immutable request scope (L0).

This is supplied DATA, never proof of account ownership or permission to execute.
Unlike the complete P11 MANAGE profile, unavailable recovery history is explicitly
UNKNOWN. Current facts and timestamps are supplied by the existing P6 owner.
The mpk_ content-id convention and review nucleus come from internal P11
eef5a6b87c88; no manager, provider queue or scheduling policy is introduced here.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import TYPE_CHECKING, Annotated, Final, Literal, Self, cast

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from trader_domain.brain_ids import (
    MAX_INT64,
    EpisodeId,
    EvidenceRef,
    ManagementPackRef,
    ManagementReviewId,
    Sha256Hex,
    management_episode_id_of,
)
from trader_domain.canonical_json import canonical_bytes, content_id, loads_strict
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_review import ManagementPackedPosition
from trader_domain.management_horizon import ManagementTime as _ManagementTime
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey

UNKNOWN: Final = "UNKNOWN"
MAX_MANAGEMENT_DECIMAL_CHARS: Final = 40
MAX_MANAGEMENT_POSITIONS: Final = 64
if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
ManagementUnknown = Literal["UNKNOWN"]
ManagementVersion = Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
ManagementTime = _ManagementTime
ManagementTradeRef = Annotated[StrictStr, Field(pattern=r"^trd_[0-9A-HJKMNP-TV-Z]{26}$")]


def _positive(value: object) -> Decimal:
    if type(value) not in (Decimal, str):
        raise ValueError("management price/quantity must be decimal text")
    if len(str(value)) > MAX_MANAGEMENT_DECIMAL_CHARS:
        raise ValueError("management decimal is too long")
    try:
        result = Decimal(cast("Decimal | str", value))
    except ArithmeticError:
        raise ValueError("invalid management decimal") from None
    if not result.is_finite() or result <= 0:
        raise ValueError("positive finite management decimal required")
    return result


ManagementDecimal = Annotated[Decimal, BeforeValidator(_positive)]


def _nonnegative(value: object) -> Decimal:
    if type(value) not in (Decimal, str) or len(str(value)) > MAX_MANAGEMENT_DECIMAL_CHARS:
        raise ValueError("management loss must be bounded decimal text")
    try:
        result = Decimal(cast("Decimal | str", value))
    except ArithmeticError:
        raise ValueError("invalid management loss") from None
    if not result.is_finite() or result < 0:
        raise ValueError("finite nonnegative management loss required")
    return result


ManagementLoss = Annotated[Decimal, BeforeValidator(_nonnegative)]


class ManagementModel(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", hide_input_in_errors=True)


class ManagementHistoryV1(ManagementModel):
    """Unknown original facts stay unknown; none is derived from current settings."""

    profile_ref: EvidenceRef | ManagementUnknown
    entry_price: ManagementDecimal | ManagementUnknown
    initial_stop: ManagementDecimal | ManagementUnknown
    initial_quantity: ManagementDecimal | ManagementUnknown
    initial_r: ManagementDecimal | ManagementUnknown
    fill_ns: ManagementTime | ManagementUnknown
    hard_deadline_ns: ManagementTime | ManagementUnknown
    best_mark: ManagementDecimal | ManagementUnknown
    best_at_ns: ManagementTime | ManagementUnknown
    worst_mark: ManagementDecimal | ManagementUnknown
    worst_at_ns: ManagementTime | ManagementUnknown


def unknown_management_history() -> ManagementHistoryV1:
    return ManagementHistoryV1.model_validate(
        dict.fromkeys(ManagementHistoryV1.model_fields, UNKNOWN), strict=True
    )


class ManagementProtectionV1(ManagementModel):
    """Actual protection facts; whole scope never supplies an unreported quantity."""

    status: Literal["CONFIRMED", "MISSING", "UNCERTAIN"]
    evidence_ref: EvidenceRef
    order_ref: EvidenceRef | ManagementUnknown
    stop_price: ManagementDecimal | ManagementUnknown
    quantity: ManagementDecimal | ManagementUnknown
    observed_ns: ManagementTime
    whole: StrictBool | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def _confirmed(self) -> Self:
        fields = (self.order_ref, self.stop_price, self.quantity)
        required = fields[:2] if self.whole is True else fields
        if self.status == "CONFIRMED" and UNKNOWN in required:
            raise ValueError("confirmed protection needs order/stop and quantity or whole scope")
        if self.status == "MISSING" and fields != (UNKNOWN, UNKNOWN, UNKNOWN):
            raise ValueError("missing protection cannot assert an existing order")
        return self


class ManagementInstrumentTermsV1(ManagementModel):
    evidence_ref: EvidenceRef
    tick_size: ManagementDecimal
    quantity_step: ManagementDecimal
    min_quantity: ManagementLoss
    max_quantity: ManagementDecimal
    min_notional: ManagementLoss

    @model_validator(mode="after")
    def _quantity(self) -> Self:
        if self.max_quantity < self.min_quantity:
            raise ValueError("management quantity bounds differ")
        return self


class ManagementRiskV1(ManagementModel):
    """Original-fill loss knowledge, separately from average entry and temporary stop."""

    evidence_ref: EvidenceRef
    average_entry: ManagementDecimal | ManagementUnknown
    original_fill_loss_sum: ManagementLoss | ManagementUnknown
    original_fill_loss_complete: StrictBool
    loss_lower_bound: ManagementLoss | ManagementUnknown
    approved_loss_limit: ManagementLoss | ManagementUnknown
    fit: Literal["UNKNOWN", "WITHIN", "OVER"]

    @model_validator(mode="after")
    def _fit(self) -> Self:
        total, bound, limit = (
            self.original_fill_loss_sum,
            self.loss_lower_bound,
            self.approved_loss_limit,
        )
        if self.original_fill_loss_complete and total == UNKNOWN:
            raise ValueError("complete original loss requires its actual sum")
        if (
            isinstance(total, Decimal)
            and isinstance(bound, Decimal)
            and self.original_fill_loss_complete
            and bound > total
        ):
            raise ValueError("original loss lower bound exceeds complete sum")
        expected = "UNKNOWN"
        if isinstance(limit, Decimal):
            if (isinstance(total, Decimal) and total > limit) or (
                isinstance(bound, Decimal) and bound > limit
            ):
                expected = "OVER"
            elif self.original_fill_loss_complete and isinstance(total, Decimal):
                expected = "WITHIN"
        if self.fit != expected:
            raise ValueError("management loss fit is not proven by the supplied facts")
        return self


class ManagementPresentV1(ManagementModel):
    mark_price: ManagementDecimal | ManagementUnknown
    mark_observed_ns: ManagementTime | ManagementUnknown
    protection: ManagementProtectionV1 | ManagementUnknown
    instrument_terms: ManagementInstrumentTermsV1 | ManagementUnknown
    risk: ManagementRiskV1 | ManagementUnknown

    @model_validator(mode="after")
    def _mark(self) -> Self:
        if (self.mark_price == UNKNOWN) != (self.mark_observed_ns == UNKNOWN):
            raise ValueError("management mark and its observation must be supplied together")
        return self

    @property
    def actionable(self) -> bool:
        return (
            self.mark_price != UNKNOWN
            and type(self.protection) is ManagementProtectionV1
            and type(self.instrument_terms) is ManagementInstrumentTermsV1
            and type(self.risk) is ManagementRiskV1
        )


def unknown_management_present() -> ManagementPresentV1:
    return ManagementPresentV1.model_validate(
        dict.fromkeys(ManagementPresentV1.model_fields, UNKNOWN), strict=True
    )


class ManagementPositionV1(ManagementModel):
    trade_ref: ManagementTradeRef
    state_ver: ManagementVersion
    instrument: InstrumentKey
    side: PositionDirection
    quantity: ManagementDecimal
    current_stop: ManagementDecimal | ManagementUnknown
    history: ManagementHistoryV1
    present: ManagementPresentV1

    @model_validator(mode="after")
    def _open(self) -> Self:
        if self.side not in {PositionDirection.LONG, PositionDirection.SHORT}:
            raise ValueError("management requires an open position side")
        protection = self.present.protection
        if (
            type(protection) is ManagementProtectionV1
            and protection.status == "CONFIRMED"
            and self.current_stop not in {UNKNOWN, protection.stop_price}
        ):
            raise ValueError("management current stop and confirmed protection differ")
        return self


class ManagementPackDocumentV1(ManagementModel):
    schema_id: Literal["management.pack.v1"] = Field(alias="schema")
    book: RiskBook
    producer_ref: EvidenceRef
    evidence_ref: EvidenceRef
    as_of_ns: ManagementTime
    positions: tuple[ManagementPositionV1, ...]

    @model_validator(mode="after")
    def _positions(self) -> Self:
        refs = tuple(row.trade_ref for row in self.positions)
        if self.book not in {RiskBook.PAPER, RiskBook.LIVE}:
            raise ValueError("recovered management requires PAPER or LIVE")
        if not 1 <= len(refs) <= MAX_MANAGEMENT_POSITIONS or tuple(sorted(set(refs))) != refs:
            raise ValueError("management positions must be unique and sorted")
        for row in self.positions:
            mark_time = row.present.mark_observed_ns
            if mark_time != UNKNOWN and mark_time > self.as_of_ns:
                raise ValueError("management mark observation follows its exchange snapshot")
            protection = row.present.protection
            if (
                type(protection) is ManagementProtectionV1
                and protection.observed_ns > self.as_of_ns
            ):
                raise ValueError("protection observation follows its exchange snapshot")
        return self


@dataclass(frozen=True, slots=True)
class ManagementPack:
    """Factory-owned canonical bytes; the index is reconstructed from those bytes."""

    document: bytes
    pack_ref: str
    pack_sha256: str

    @property
    def payload(self) -> bytes:
        return self.document

    def native_document(self) -> ManagementPackDocumentV1:
        return _document(self.document)

    @property
    def index(self) -> Mapping[str, ManagementPackedPosition]:
        return MappingProxyType(
            {
                row.trade_ref: ManagementPackedPosition(
                    row.state_ver,
                    row.side,
                    None if row.current_stop == UNKNOWN else row.current_stop,
                )
                for row in self.native_document().positions
            }
        )


def _document(data: bytes) -> ManagementPackDocumentV1:
    if type(data) is not bytes:
        raise ValueError("native management document bytes required")
    tree = loads_strict(data)
    if canonical_bytes(tree) != data:
        raise ValueError("canonical management document required")
    native = ManagementPackDocumentV1.model_validate_json(data)
    if canonical_bytes(native.model_dump(mode="python", by_alias=True)) != data:
        raise ValueError("exact management document required")
    return native


def management_pack_from_bytes(document: bytes) -> ManagementPack:
    _document(document)
    return ManagementPack(
        document,
        content_id("mpk_", loads_strict(document)),
        hashlib.sha256(document).hexdigest(),
    )


def management_pack_of(
    *,
    book: RiskBook,
    producer_ref: str,
    evidence_ref: str,
    as_of_ns: int,
    positions: Iterable[ManagementPositionV1],
) -> ManagementPack:
    held = tuple(positions)
    if any(type(row) is not ManagementPositionV1 for row in held):
        raise ValueError("native management position required")
    rows = tuple(
        ManagementPositionV1.model_validate_json(row.model_dump_json(warnings="error"))
        for row in held
    )
    native = ManagementPackDocumentV1(
        schema="management.pack.v1",
        book=book,
        producer_ref=producer_ref,
        evidence_ref=evidence_ref,
        as_of_ns=as_of_ns,
        positions=tuple(sorted(rows, key=lambda row: row.trade_ref)),
    )
    return management_pack_from_bytes(
        canonical_bytes(native.model_dump(mode="python", by_alias=True))
    )


class ManagementPositionVersionV1(ManagementModel):
    trade_ref: ManagementTradeRef
    state_ver: ManagementVersion


class ManagementScopeV1(ManagementModel):
    v: Literal[1]
    scope_kind: Literal["MANAGEMENT"]
    review_id: ManagementReviewId
    episode_id: EpisodeId
    producer_ref: EvidenceRef
    evidence_ref: EvidenceRef
    original_request_ref: EvidenceRef
    pack_ref: ManagementPackRef
    pack_sha256: Sha256Hex
    positions: tuple[ManagementPositionVersionV1, ...]
    deadline_utc_ns: ManagementTime

    @field_validator("v", mode="before")
    @classmethod
    def _version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("native management scope version required")
        return value

    @model_validator(mode="after")
    def _identity(self) -> Self:
        refs = tuple(row.trade_ref for row in self.positions)
        if not 1 <= len(refs) <= MAX_MANAGEMENT_POSITIONS or tuple(sorted(set(refs))) != refs:
            raise ValueError("management scope needs exact sorted positions")
        body = self.model_dump(mode="python", exclude={"review_id", "episode_id"})
        if self.review_id != content_id("mrv_", body):
            raise ValueError("management review identity differs")
        if self.episode_id != management_episode_id_of(self.review_id):
            raise ValueError("management episode identity differs")
        return self


def management_scope_of(
    pack: ManagementPack, *, original_request_ref: str, deadline_utc_ns: int
) -> ManagementScopeV1:
    held = native_management_pack(pack)
    document = held.native_document()
    positions = tuple(
        ManagementPositionVersionV1(trade_ref=row.trade_ref, state_ver=row.state_ver)
        for row in document.positions
    )
    body: dict[str, object] = {
        "v": 1,
        "scope_kind": "MANAGEMENT",
        "producer_ref": document.producer_ref,
        "evidence_ref": document.evidence_ref,
        "original_request_ref": original_request_ref,
        "pack_ref": held.pack_ref,
        "pack_sha256": held.pack_sha256,
        "positions": positions,
        "deadline_utc_ns": deadline_utc_ns,
    }
    identity_body = {
        **body,
        "positions": tuple(row.model_dump(mode="python") for row in positions),
    }
    review_id = content_id("mrv_", identity_body)
    return ManagementScopeV1.model_validate(
        {
            **body,
            "review_id": review_id,
            "episode_id": management_episode_id_of(review_id),
        },
        strict=True,
    )


def native_management_pack(value: object) -> ManagementPack:
    if type(value) is not ManagementPack:
        raise ValueError("native management pack required")
    held = management_pack_from_bytes(value.document)
    if held.pack_ref != value.pack_ref or held.pack_sha256 != value.pack_sha256:
        raise ValueError("management pack identity differs")
    return held


def check_management_scope(scope: ManagementScopeV1, pack: ManagementPack) -> None:
    if type(scope) is not ManagementScopeV1:
        raise ValueError("native management scope required")
    held = ManagementScopeV1.model_validate_json(scope.model_dump_json(warnings="error"))
    expected = management_scope_of(
        pack,
        original_request_ref=held.original_request_ref,
        deadline_utc_ns=held.deadline_utc_ns,
    )
    if held != expected:
        raise ValueError("management scope and original pack differ")
