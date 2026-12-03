"""Compatibility exports for the original neutral strategy-registration DATA."""

from dataclasses import dataclass
from typing import Literal, Self

from pydantic import model_validator

from trader_domain.learn_adapt import AdaptId, RuleId
from trader_domain.promotion_models import Count, PromotionModel, Ref, Sequence, Sha256
from trader_domain.risk_intent import NonNegativeInt, StrategyVersionId
from trader_domain.strategy_registration import (
    RegisteredRuleSource,
    StrategyRegistration,
    StrategyRegistrationReceipt,
)

__all__ = [
    "AdaptId",
    "Count",
    "Literal",
    "NonNegativeInt",
    "PromotionModel",
    "Ref",
    "RegisteredRuleSource",
    "RuleId",
    "Self",
    "Sequence",
    "Sha256",
    "StrategyRegistration",
    "StrategyRegistrationReceipt",
    "StrategyVersionId",
    "dataclass",
    "model_validator",
]
