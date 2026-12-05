"""Bounded historical promotion DATA on an original Core audit cut.

Registration origin LAB is metadata, not an invented promotion state. Historical
assessments and bundles retain their original primary identity. This read is not
the fresh approval-proposal source and supplies no authority or admission.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from trader.learn.promote.models import (
    PromotionSnapshot,
    StoredPromotionCommand,
    StoredPromotionResult,
)
from trader.learn.promote.strategy_registration import StrategyRegistration
from trader.store.audit_db import AuditHead
from trader_domain.canonical_json import canonical_bytes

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


class CatalogueBudgetError(ValueError):
    """A complete next item or its original source proof exceeds the read budget."""


@dataclass(frozen=True, slots=True)
class CatalogueAfter:
    registration_audit_sequence: int
    version_id: str


@dataclass(frozen=True, slots=True)
class CatalogueOrigin:
    """The untouched original operation, including its own primary version."""

    audit_sequence: int
    payload_sha256: str
    audit_record_hash: str
    request: StoredPromotionCommand
    result: StoredPromotionResult

    def document(self) -> dict[str, object]:
        return {
            "audit_sequence": self.audit_sequence,
            "payload_sha256": self.payload_sha256,
            "audit_record_hash": self.audit_record_hash,
            "request": self.request.model_dump(mode="python"),
            "result": self.result.model_dump(mode="python"),
        }


@dataclass(frozen=True, slots=True)
class CatalogueItem:
    registration: StrategyRegistration
    snapshot: PromotionSnapshot
    latest_primary_assessment: CatalogueOrigin | None
    state_origin: CatalogueOrigin | None
    origins: tuple[CatalogueOrigin, ...]

    def document(self) -> dict[str, object]:
        return {
            "registration": self.registration.model_dump(mode="python"),
            "snapshot": self.snapshot.model_dump(mode="python"),
            "latest_primary_assessment": (
                None
                if self.latest_primary_assessment is None
                else self.latest_primary_assessment.document()
            ),
            "state_origin": None if self.state_origin is None else self.state_origin.document(),
            "origins": tuple(origin.document() for origin in self.origins),
        }


@dataclass(frozen=True, slots=True)
class CataloguePage:
    cut: AuditHead
    items: tuple[CatalogueItem, ...]
    next_after: CatalogueAfter | None
    has_more: bool

    def canonical_bytes(self) -> bytes:
        after = self.next_after
        return canonical_bytes(
            {
                "cut": {
                    "database_name": self.cut.database_name,
                    "sequence": self.cut.sequence,
                    "row_hash": self.cut.row_hash,
                },
                "items": tuple(item.document() for item in self.items),
                "next_after": (
                    None
                    if after is None
                    else {
                        "registration_audit_sequence": after.registration_audit_sequence,
                        "version_id": after.version_id,
                    }
                ),
                "has_more": self.has_more,
            }
        )


class PromotionCatalogueSource(Protocol):
    async def catalogue(
        self,
        *,
        cut: AuditHead | None,
        after: CatalogueAfter | None,
        limit: int,
        max_bytes: int,
        deadline_ns: int,
    ) -> CataloguePage: ...
