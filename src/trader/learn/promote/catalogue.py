"""Bounded historical promotion DATA on an original Core audit cut.

Registration origin LAB is metadata, not an invented promotion state. Historical
assessments and bundles retain their original primary identity. This read is not
the fresh approval-proposal source and supplies no authority or admission.
"""

from __future__ import annotations

from dataclasses import dataclass as dataclass  # noqa: PLC0414 -- Preserve the original direct export.
from typing import Protocol as Protocol  # noqa: PLC0414 -- Preserve the original direct export.

from trader.store.audit_db import AuditHead
from trader.store.promotion_catalogue import (
    CatalogueAfter,
    CatalogueItem,
    CatalogueOrigin,
    CataloguePage,
    PromotionCatalogueSource,
)
from trader_domain.canonical_json import canonical_bytes as canonical_bytes  # noqa: PLC0414 -- Preserve the original direct export.
from trader_domain.promotion_catalogue_port import CatalogueBudgetError
from trader_domain.promotion_models import (
    PromotionSnapshot,
    StoredPromotionCommand,
    StoredPromotionResult,
)
from trader_domain.strategy_registration import StrategyRegistration

__all__ = [
    "AuditHead",
    "CatalogueAfter",
    "CatalogueBudgetError",
    "CatalogueItem",
    "CatalogueOrigin",
    "CataloguePage",
    "PromotionCatalogueSource",
    "PromotionSnapshot",
    "StoredPromotionCommand",
    "StoredPromotionResult",
    "StrategyRegistration",
]
