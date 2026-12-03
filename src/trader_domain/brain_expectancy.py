"""A separately versioned net-profit target and its outcome DATA.

These values describe an evaluation. They are never an order authority, a
financial ledger, or a substitute for the native writer's original records.
The source adapter must obtain the complete declared cohort, including pending,
never-filled and VOID cases, from the original prospective publication.
"""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, model_validator

from trader_domain.brain_ids import EvidenceRef, Sha256Hex
from trader_domain.canonical_json import canonical_sha256
from trader_domain.risk_records import ExactDecimal


class OutcomeBasis(StrEnum):
    """Keep executed results and estimates in different cohorts."""

    PAPER = "PAPER_EXECUTED"
    LIVE = "LIVE_EXECUTED"
    BACKTEST = "BACKTEST_ESTIMATE"
    HYPOTHETICAL = "HYPOTHETICAL_ESTIMATE"


class OutcomeStatus(StrEnum):
    FILLED = "FILLED"
    NOT_FILLED = "NOT_FILLED"
    VOID = "VOID"
    PENDING = "PENDING"
    UNKNOWN = "UNKNOWN"


class VoidPolicy(StrEnum):
    HOLD = "HOLD"
    EXCLUDE = "EXCLUDE_DECLARED"


class _EvaluationData(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")


class NetProfitTargetV1(_EvaluationData):
    """Original policy identities, chosen before observing evaluation outcomes.

    Each policy ref points to the original immutable publication, rather than
    an LLM's probability or an entry/exit rule reconstructed at trade close.
    The never-filled rule uses its actual net cashflows and original declared
    risk; it does not assume that commissions or cancellation costs are zero.
    """

    schema_id: Literal["brain.net_profit_target.v1"] = Field(
        default="brain.net_profit_target.v1", alias="schema"
    )
    protocol_ref: EvidenceRef
    entry_policy_ref: EvidenceRef
    fill_policy_ref: EvidenceRef
    exit_policy_ref: EvidenceRef
    cost_policy_ref: EvidenceRef
    conversion_policy_ref: EvidenceRef
    horizon_ns: Annotated[StrictInt, Field(gt=0)]
    currency: Annotated[StrictStr, Field(min_length=1, max_length=32)]
    basis: OutcomeBasis
    not_filled_policy: Literal["NET_CASHFLOW_PER_DECLARED_RISK"]
    void_policy: VoidPolicy

    def content_sha256(self) -> str:
        return canonical_sha256(self.model_dump(mode="json", by_alias=True))


class ExpectancyCohortV1(_EvaluationData):
    """The original finite opportunity manifest, not selected closed winners."""

    cohort_ref: EvidenceRef
    target_sha256: Sha256Hex
    source_scope_ref: EvidenceRef
    case_refs: tuple[EvidenceRef, ...]


class NetProfitOutcomeV1(_EvaluationData):
    """One original outcome; absent financial facts remain absent.

    ``net_pnl`` is the native writer's trade-specific net cash result after
    fees, funding and conversions; deposits, withdrawals and valuation-only
    changes are excluded. Actual fill prices already incorporate
    spread/slippage. No cost is subtracted a second time here. ``initial_risk``
    is the original frozen risk unit, never a current reconstructed stop.
    Source and component refs identify the original records; their syntax
    alone proves neither durability nor acceptance.
    """

    case_ref: EvidenceRef
    target_sha256: Sha256Hex
    source_scope_ref: EvidenceRef
    source_ref: EvidenceRef
    status: OutcomeStatus
    basis: OutcomeBasis
    currency: Annotated[StrictStr, Field(min_length=1, max_length=32)]
    net_pnl: ExactDecimal | None
    initial_risk: ExactDecimal | None
    component_refs: tuple[EvidenceRef, ...]
    missing_facts: tuple[EvidenceRef, ...]

    @model_validator(mode="after")
    def _risk_unit(self) -> "NetProfitOutcomeV1":
        if self.initial_risk is not None and self.initial_risk <= 0:
            raise ValueError("initial risk is positive when present")
        return self
