"""Shared strict record base for the learning (LE1/LE2) and lab records (pure L0).

Explicit caller facts describe reproducibility, never authentication or permission to trade.
No configuration defaults, host clocks, entropy, storage or strategy grammar live here.
This is the subset of Codex PR #28's BT1 module that LE1/LE2 import; the Phase 12 result
labels and contexts arrive with their own task and only append to this module.
The Phase 12 BT1 result labels and contexts (S6/S8) are appended at the end. Model
calibration labels are declarations; actual calibration evidence belongs to BT19.
"""

import hashlib
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    model_validator,
)

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import to_decimal
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import ExactDecimal, Sha256Hex, plain_object

UINT64_MAX = (1 << 64) - 1
INT64_MAX = (1 << 63) - 1
MAX_REF_CHARS = 160
Ref = Annotated[StrictStr, Field(min_length=1, max_length=MAX_REF_CHARS)]
Nanoseconds = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]
Seed = Annotated[StrictInt, Field(ge=0, le=UINT64_MAX)]
RawDecimal = Annotated[ExactDecimal, AfterValidator(to_decimal)]
MAX_DECIMAL_TEXT_CHARS = 4096
"""Engineering allocation bound for one derived numeric text, not a money/value limit."""


def _record_decimal(value: Decimal) -> Decimal:
    if value == 0:
        return value
    sign, digits, exponent = value.as_tuple()
    if not isinstance(exponent, int):
        raise TypeError("record decimal must be finite")
    if exponent >= 0:
        size = sign + len(digits) + exponent
    elif len(digits) + exponent > 0:
        size = sign + len(digits) + 1
    else:
        size = sign + 2 - exponent
    if size > MAX_DECIMAL_TEXT_CHARS:
        raise ValueError("derived decimal text exceeds its allocation bound")
    return value


RecordDecimal = Annotated[ExactDecimal, AfterValidator(_record_decimal)]


class LabModel(BaseModel):
    """Strict frozen data, revalidated when reused; one existing canonical JSON encoder."""

    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        validate_default=True,
        revalidate_instances="always",
        allow_inf_nan=False,
    )

    def canonical_bytes(self) -> bytes:
        """No serializer repair of a corrupt native model; Decimal stays exact text."""
        checked = type(self).model_validate(self)
        return canonical_bytes(plain_object(checked.model_dump(mode="python", warnings="error")))

    def digest(self) -> str:
        """Content identity only, not an authenticated source proof."""
        return hashlib.sha256(self.canonical_bytes()).hexdigest()

    @classmethod
    def from_bytes(cls, data: bytes) -> Self:
        """Reject duplicate keys/fractional JSON numbers before the typed JSON reader."""
        loads_strict(data)
        return cls.model_validate_json(data, strict=True)


class LabLabel(StrEnum):
    """P12 S8 labels, appended in the plan's order."""

    ESTIMATE = "ESTIMATE"
    APPROX = "APPROX"
    ASSUMES_ARMING = "ASSUMES_ARMING"
    LIQUIDITY_PROXY = "LIQUIDITY_PROXY"
    FILTERS_CURRENT = "FILTERS_CURRENT"
    VIRTUAL_WALLET = "VIRTUAL_WALLET"
    SURVIVORSHIP_RISK = "SURVIVORSHIP_RISK"
    SAMPLE = "SAMPLE"
    DATA_WINDOW_LIMITED = "DATA_WINDOW_LIMITED"
    FORWARD_ONLY = "FORWARD_ONLY"


class Origin(StrEnum):
    LAB = "LAB"
    RESEARCH_SCRIPT = "RESEARCH_SCRIPT"
    KNOWLEDGE = "KNOWLEDGE"
    AI_PROPOSAL = "AI_PROPOSAL"
    USER = "USER"


class DataTier(StrEnum):
    T0 = "T0"
    T1 = "T1"
    T2 = "T2"


class CalibrationLabel(StrEnum):
    UNCALIBRATED = "UNCALIBRATED"
    CALIBRATED_PRELIVE = "CALIBRATED_PRELIVE"
    CALIBRATED_LIVE = "CALIBRATED_LIVE"


class ModelVersions(LabModel):
    fill_model_version: Ref
    cost_model_version: Ref
    latency_model_version: Ref


class CodeVersion(LabModel):
    src_tree_sha256: Sha256Hex
    lock_sha256: Sha256Hex
    cpython_version: Annotated[StrictStr, Field(pattern=r"^3\.14\.[0-9]+$")]
    libmpdec_version: Ref


class ResultContext(LabModel):
    """S8 provenance required on every result; no manufactured versions or seeds."""

    models: ModelVersions
    data_tier: DataTier
    data_manifest_hash: Sha256Hex
    limit_set_hash: Sha256Hex
    code_version: CodeVersion
    seed: Seed
    book: RiskBook
    calibration: CalibrationLabel
    calibration_ref: Ref | None
    hypothetical: StrictBool
    labels: tuple[LabLabel, ...]

    @model_validator(mode="after")
    def _labels_and_book(self) -> Self:
        if self.book is RiskBook.LIVE or not self.hypothetical:
            raise ValueError("lab results are HYPOTHETICAL and never the LIVE account")
        if (self.calibration is CalibrationLabel.UNCALIBRATED) != (self.calibration_ref is None):
            raise ValueError("a calibrated label requires its explicit evidence reference")
        expected = tuple(label for label in LabLabel if label in self.labels)
        if expected != self.labels:
            raise ValueError("result labels occur once in S8 catalogue order")
        return self
