"""Core-owned original promotion catalogue over its captured writer.

The existing Core frame ceiling is this caller's bounded memory allocation.
Catalogue metadata does not load definition BLOBs; the registrar's original
full-definition read and registration grants remain unchanged. Construction
adds no writer, Clock, scheduler, promotion effect or HUMAN authority.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.learn.promote.catalogue_port import OriginalPromotionCatalogue
from trader.store.repos.promotion import PromotionRepository
from trader.store.repos.strategy import StrategyRepository
from trader_domain.health_wire import MAX_FRAME_BYTES

if TYPE_CHECKING:
    from trader.store.writer_thread import WriterThread


def original_promotion_catalogue(writer: WriterThread) -> OriginalPromotionCatalogue:
    """Borrow the exact writer supplied by the original Core metadata lifetime."""
    strategies = StrategyRepository(writer, max_definition_bytes=MAX_FRAME_BYTES)
    repository = PromotionRepository(writer, strategies=strategies)
    return OriginalPromotionCatalogue(repository)
