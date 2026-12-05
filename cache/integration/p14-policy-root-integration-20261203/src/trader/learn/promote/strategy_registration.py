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
