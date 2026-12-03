"""Immutable native strategy-registration records; origin LAB is DATA only.

Definition bytes and their identity belong to P10's actual definition producer.
The RuleVersion and its original publication belong to P14's native Store reader.
Neither an rv_ conversion nor a caller's RuleVersion/hash is a registration source.
"""

from dataclasses import dataclass
from typing import Literal, Self

from pydantic import model_validator

from trader_domain.learn_adapt import AdaptId, RuleId
from trader_domain.promotion_models import Count, PromotionModel, Ref, Sequence, Sha256
from trader_domain.risk_intent import NonNegativeInt, StrategyVersionId


class RegisteredRuleSource(PromotionModel):
    """The immutable original RuleVersion publication used by the native registrar."""

    rule_version_id: RuleId
    adapt_set_id: AdaptId
    manifest_sha256: Sha256
    original_audit_sequence: Sequence
    original_record_hash: Sha256
    original_utc_ns: Count
    rule_version_sha256: Sha256
    database_name: Literal["core.db"]


class StrategyRegistration(PromotionModel):
    """Audited identity and original-source metadata; never a current-stage approval."""

    strategy_version_id: StrategyVersionId
    strategy_id: Ref
    major: NonNegativeInt
    minor: NonNegativeInt
    content_sha256: Sha256
    parent_strategy_version_id: StrategyVersionId | None
    rule_source: RegisteredRuleSource
    registered_utc_ns: Count
    origin_stage: Literal["LAB"]
    audit_sequence: Sequence

    @model_validator(mode="after")
    def _identity(self) -> Self:
        expected = f"{self.strategy_id}@v{self.major}.{self.minor}#{self.content_sha256[:8]}"
        if self.strategy_version_id != expected:
            raise ValueError("STRATEGY_REGISTRATION_CONTENT_IDENTITY_MISMATCH")
        if self.parent_strategy_version_id == self.strategy_version_id:
            raise ValueError("STRATEGY_REGISTRATION_CANNOT_PARENT_ITSELF")
        if self.rule_source.original_audit_sequence >= self.audit_sequence:
            raise ValueError("STRATEGY_RULE_SOURCE_MUST_PRECEDE_REGISTRATION")
        return self


@dataclass(frozen=True, slots=True)
class StrategyRegistrationReceipt:
    """Exact persisted definition bytes and registration metadata, read on the native owner.

    The saved registration time is preserved; a later read or replay never replaces
    it with a new receipt timestamp. No account, current stage, policy, family,
    result, health, risk or GO LIVE fact is supplied by this receipt.
    """

    registration: StrategyRegistration
    definition_bytes: bytes
