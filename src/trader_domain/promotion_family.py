"""A closed forward cohort retains the whole original plan, never a winner export.

This is immutable DATA. Actual issuance joins every member to the one original
Core strategy registrar and returns the original durable audit coordinates.
No PAPER report, score, complete flag or promotion authority is an input.
"""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from trader_domain.canonical_json import canonical_bytes, content_id, loads_strict
from trader_domain.lab_retune_grid import RETUNE_GRID_POLICY
from trader_domain.lab_retune_plan_codec import decode_study_plan
from trader_domain.lab_spec import RegistrationSource
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.risk_intent import StrategyVersionId
from trader_domain.risk_records import Sha256Hex

Sequence = Annotated[int, Field(strict=True, ge=1, le=(1 << 63) - 1)]


class ForwardCohortMember(LabModel):
    candidate_id: Ref
    strategy_version_id: StrategyVersionId


class ForwardCohortRequest(LabModel):
    source: RegistrationSource
    niche_id: Ref
    policy_ref: Ref
    champion_version_id: StrategyVersionId | None
    members: Annotated[
        tuple[ForwardCohortMember, ...],
        Field(min_length=1, max_length=RETUNE_GRID_POLICY.max_candidates),
    ]

    @model_validator(mode="after")
    def _original_roster(self) -> Self:
        if self.source.kind != "RETUNE_STUDY":
            raise ValueError("FORWARD_COHORT_ORIGINAL_PLAN_REQUIRED")
        source = loads_strict(self.source.document_json.encode("ascii"))
        if type(source) is not dict or "plan" not in source or "grid" not in source:
            raise ValueError("FORWARD_COHORT_ORIGINAL_PLAN_REQUIRED")
        plan = decode_study_plan(canonical_bytes(source["plan"]), study_id=self.source.ref)
        if tuple(member.candidate_id for member in self.members) != plan.candidate_ids:
            raise ValueError("FORWARD_COHORT_WHOLE_ORIGINAL_ROSTER_REQUIRED")
        versions = tuple(member.strategy_version_id for member in self.members)
        if len(set(versions)) != len(versions):
            raise ValueError("FORWARD_COHORT_DISTINCT_REGISTERED_MEMBERS_REQUIRED")
        return self

    @property
    def family_id(self) -> str:
        return content_id("fco_", self.model_dump(mode="python"))


class ForwardRegisteredMember(LabModel):
    candidate_id: Ref
    strategy_version_id: StrategyVersionId
    content_sha256: Sha256Hex
    registration_audit_sequence: Sequence
    registration_payload_sha256: Sha256Hex
    registration_json: str


class ForwardCohortArtifact(LabModel):
    action: Literal["FORWARD_COHORT_REGISTERED_V1"]
    family_id: Ref
    request: ForwardCohortRequest
    registered_members: tuple[ForwardRegisteredMember, ...]
    registered_utc_ns: Nanoseconds

    @model_validator(mode="after")
    def _closed_originals(self) -> Self:
        if self.family_id != self.request.family_id:
            raise ValueError("FORWARD_COHORT_CONTENT_IDENTITY_MISMATCH")
        expected = tuple(
            (member.candidate_id, member.strategy_version_id) for member in self.request.members
        )
        actual = tuple(
            (member.candidate_id, member.strategy_version_id) for member in self.registered_members
        )
        if actual != expected:
            raise ValueError("FORWARD_COHORT_WHOLE_ORIGINAL_ROSTER_REQUIRED")
        return self
