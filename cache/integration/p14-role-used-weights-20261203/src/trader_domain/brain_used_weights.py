"""Original per-horizon USED-weights artifact DATA, without financial authority.

This is the ONE typed representation retained before ENTRY and later consumed
by learning. Snapshot input weights and recorded PoolView provider shares have
different meanings. Both native types and all independent horizons survive.
No absent pool member implies a zero weight; original excluded/local_capped
flags remain in the original WeightSnapshot. Discussion roles have no numeric
weight: their actual quorum/veto evidence is explicitly NOT_APPLICABLE.
"""

from hashlib import sha256
from typing import Annotated, Literal

from pydantic import Field, StrictBool, StrictInt

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import (
    MAX_INT64,
    AccountId,
    CycleId,
    DecisionId,
    EpisodeId,
    ModelId,
    PackRef,
    RequestId,
    Sha256Hex,
)
from trader_domain.brain_records import PoolView, RecordModel
from trader_domain.brain_weights import WeightSnapshot
from trader_domain.canonical_json import canonical_bytes
from trader_domain.risk_intent import RiskBook


class UsedRecordRefV1(RecordModel):
    """Specific physical record and zero-based original replay position."""

    position: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    prev_hash: Sha256Hex
    record_hash: Sha256Hex


class ForecastUsedWeightsV1(RecordModel):
    """Exact native snapshot inputs and recorded output shares, never re-fitted.

    recorded_pool.members[].weight is the grid-rounded provider share AFTER
    voter renormalisation/local caps. It is not the base snapshot weight or a
    newly inferred post-climatology coefficient. The original w_clim,
    unweighted and clim_share are retained in PoolView without new arithmetic.
    candidate_pool identifies which horizon's pool was supplied to FINAL.
    """

    horizon_s: StrictInt
    candidate_pool: StrictBool
    weight_record: UsedRecordRefV1
    weight_snapshot_sha256: Sha256Hex
    weight_snapshot: WeightSnapshot
    # Reference/hash of the ORIGINAL full calibration publication, not a subset hash.
    # Its unrelated historical cells are not duplicated in this weights artifact.
    calibration_record: UsedRecordRefV1
    calibration_snapshot_sha256: Sha256Hex
    pool_record: UsedRecordRefV1
    pool_sha256: Sha256Hex
    recorded_pool: PoolView


class UsedRoleEvidenceV1(RecordModel):
    """Actual original completion references; no substitute advisory weight."""

    role: Role
    provider: ProviderId
    account_id: AccountId
    model_id: ModelId
    request_id: RequestId
    numeric_weight_semantics: Literal["PER_HORIZON_FORECAST_POOL", "NOT_APPLICABLE"]
    selected_in_outcome: StrictBool
    plan: UsedRecordRefV1
    dispatch: UsedRecordRefV1
    invocation: UsedRecordRefV1
    call: UsedRecordRefV1


class UsedWeightsBundleV1(RecordModel):
    """A new canonical artifact of the original cut, not an accepted-entry receipt.

    The ENTRY owner must persist canonical() and sha256() together in its SAME
    PRIMARY FULL. A hash alone does not prove retention, native custody or that
    the financial owner accepted this decision. No later/current snapshot can
    replace this pre-entry artifact during close/recovery/learning.
    """

    schema_id: Literal["brain.used_weights.v1"] = "brain.used_weights.v1"
    decision_id: DecisionId
    cycle_id: CycleId
    episode_id: EpisodeId
    original_book: RiskBook | None
    journal_cut: UsedRecordRefV1
    decision: UsedRecordRefV1
    final_call: UsedRecordRefV1
    started: UsedRecordRefV1
    opening: UsedRecordRefV1
    candidate: UsedRecordRefV1
    pack_ref: PackRef
    pack_sha256: Sha256Hex
    snapshot_cut_exch_ms: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    horizons: tuple[ForecastUsedWeightsV1, ...]
    roles: tuple[UsedRoleEvidenceV1, ...]

    def canonical(self) -> bytes:
        return canonical_bytes(self.model_dump(mode="python"))

    def sha256(self) -> str:
        return sha256(self.canonical()).hexdigest()
