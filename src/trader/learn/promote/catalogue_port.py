"""Original native query/encoder behind the neutral catalogue read port.

No model is copied and no catalogue query or criterion is reimplemented. This
adapter translates only pagination DATA to the native cut/cursor constructors;
the original repository verifies their actual audit/registration association.
The service owns injection and the original writer's current lifetime.
"""

from __future__ import annotations

from typing import cast

from trader.learn.promote.catalogue import CatalogueAfter
from trader.learn.promote.models import INT64_MAX
from trader.store.audit_db import AuditHead
from trader.store.repos.promotion import PromotionCatalogueUnavailableError, PromotionRepository
from trader_domain.canonical_json import CanonicalJsonError, loads_strict
from trader_domain.promotion_catalogue_port import CatalogueCursorError, CatalogueUnavailableError

__all__ = ["CatalogueCursorError", "OriginalPromotionCatalogue"]


def _object(value: object, keys: frozenset[str]) -> dict[str, object]:
    if type(value) is not dict or value.keys() != keys:
        raise CatalogueCursorError
    return cast("dict[str, object]", value)


def _cursor(raw: bytes | None, max_bytes: int) -> tuple[AuditHead | None, CatalogueAfter | None]:
    if type(max_bytes) is not int or not 1 <= max_bytes <= INT64_MAX:
        raise CatalogueCursorError
    if raw is None:
        return None, None
    if type(raw) is not bytes or not 0 < len(raw) <= max_bytes:
        raise CatalogueCursorError
    try:
        document = _object(loads_strict(raw), frozenset({"cut", "after"}))
    except CanonicalJsonError as error:
        raise CatalogueCursorError from error
    cut = _object(document["cut"], frozenset({"database_name", "sequence", "row_hash"}))
    database, sequence, row_hash = cut["database_name"], cut["sequence"], cut["row_hash"]
    if type(database) is not str or type(sequence) is not int or type(row_hash) is not str:
        raise CatalogueCursorError
    selected = AuditHead(database, sequence, row_hash)
    after = document["after"]
    if after is None:
        return selected, None
    fields = _object(after, frozenset({"registration_audit_sequence", "version_id"}))
    registration, version = fields["registration_audit_sequence"], fields["version_id"]
    if type(registration) is not int or type(version) is not str:
        raise CatalogueCursorError
    return selected, CatalogueAfter(registration, version)


class OriginalPromotionCatalogue:
    def __init__(self, repository: PromotionRepository) -> None:
        if type(repository) is not PromotionRepository:
            raise TypeError("PROMOTION_CATALOGUE_ORIGINAL_REPOSITORY_REQUIRED")
        self.repository = repository

    async def read_catalogue(
        self,
        *,
        cursor: bytes | None,
        limit: int,
        max_bytes: int,
        deadline_ns: int,
    ) -> bytes:
        self.repository._deadline(deadline_ns)  # noqa: SLF001 -- Same original reader deadline before bounded cursor decoding.
        cut, after = _cursor(cursor, max_bytes)
        self.repository._deadline(deadline_ns)  # noqa: SLF001 -- Retain the original cut after decoding, before admitting its job.
        try:
            page = await self.repository.catalogue(
                cut=cut,
                after=after,
                limit=limit,
                max_bytes=max_bytes,
                deadline_ns=deadline_ns,
            )
        except PromotionCatalogueUnavailableError as error:
            raise CatalogueUnavailableError("PROMOTION_CATALOGUE_OWNER_UNAVAILABLE") from error
        return page.canonical_bytes()
