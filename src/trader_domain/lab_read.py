"""Original stored lab publication strings and flat read coordinates."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr

from trader_domain.health_wire import MAX_FRAME_BYTES
from trader_domain.risk_intent import RiskBook

_Hash = Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
_Ref = Annotated[StrictStr, Field(min_length=1, max_length=160)]
_Index = Annotated[StrictInt, Field(ge=0, le=(1 << 63) - 1)]
_PositiveIndex = Annotated[StrictInt, Field(gt=0, le=(1 << 63) - 1)]
_Text = Annotated[StrictStr, Field(min_length=1, max_length=MAX_FRAME_BYTES)]


class _Closed(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", hide_input_in_errors=True)


class LabPublicationRead(_Closed):
    """Flat read coordinates; a supplied audit coordinate is not a verified prefix."""

    batch_id: _Hash
    trial_ref: _Ref
    cut_sequence: _Index
    cut_hash: _Hash


class LabPublicationRecord(_Closed):
    """Exact stored lab_result_record text and its original sequence."""

    sequence: _Index
    record_json: _Text


class LabPublicationV1(_Closed):
    """A bounded native projection of original facts; JSON text is never remodeled."""

    v: Annotated[StrictInt, Field(ge=1, le=1)] = 1
    batch_id: _Hash
    trial_ref: _Ref
    trial_id: _Hash
    event_id: _Text
    job_sha256: _Hash
    ingest_sequence: _PositiveIndex
    ingest_hash: _Hash
    ingested_utc_ns: _Index
    cut_sequence: _Index
    cut_hash: _Hash
    outcomes_sha256: _Hash
    entry_json: _Text
    outcome_json: _Text | None
    result_json: _Text
    seal_sha256: _Hash | None
    book: RiskBook
    source_kind: _Ref | None
    source_ref: _Ref | None
    source_document_json: _Text | None
    source_sha256: _Hash | None
    records: tuple[LabPublicationRecord, ...]
