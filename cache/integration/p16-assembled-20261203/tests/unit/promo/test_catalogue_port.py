"""Actual original read/encode controls; catalogue DATA grants no authority."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo import test_catalogue as native
from trader.learn.promote.catalogue_port import CatalogueCursorError, OriginalPromotionCatalogue
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos.promotion import PromotionRepository, PromotionStoreError
from trader_domain.canonical_json import canonical_bytes, loads_strict

if TYPE_CHECKING:
    from trader.store.runtime import ExecutionStoreRuntime
    from trader_domain.promotion_catalogue_port import PromotionCatalogueReadPort

runtime = native.runtime

_BOUND = 1_048_576
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


@pytest.mark.asyncio
async def test_port_returns_exact_native_page_and_fixed_cut_after_later_write(
    runtime: ExecutionStoreRuntime,
) -> None:
    _, second = await native._registered(runtime)
    repository = native._repository(runtime)
    port: PromotionCatalogueReadPort = OriginalPromotionCatalogue(repository)
    expected = await native._page(repository, limit=1, bound=_BOUND)
    before = native._counts(runtime)
    first = await port.read_catalogue(
        cursor=None,
        limit=1,
        max_bytes=_BOUND,
        deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
    )
    assert first == expected.canonical_bytes()
    assert native._counts(runtime) == before
    decoded = loads_strict(first)
    assert isinstance(decoded, dict)
    cursor = canonical_bytes({"cut": decoded["cut"], "after": decoded["next_after"]})
    request = native._request(runtime, second.registration.strategy_version_id)
    await native._hold(repository, request, operation="port-later-hold")
    after_write = native._counts(runtime)
    resumed = await port.read_catalogue(
        cursor=cursor,
        limit=1,
        max_bytes=_BOUND,
        deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
    )
    original = await native._page(
        repository, cut=expected.cut, after=expected.next_after, limit=1, bound=_BOUND
    )
    assert resumed == original.canonical_bytes()
    assert original.items[0].snapshot.state is None
    assert native._counts(runtime) == after_write


@pytest.mark.parametrize(
    "cursor",
    [b"", b"{}", b'{"cut":null,"after":null}', b'{"cut":{},"after":null,"extra":1}'],
)
@pytest.mark.asyncio
async def test_malformed_cursor_is_refused_without_store_effect(
    runtime: ExecutionStoreRuntime, cursor: bytes
) -> None:
    repository = native._repository(runtime)
    before = native._counts(runtime)
    with pytest.raises(CatalogueCursorError):
        await OriginalPromotionCatalogue(repository).read_catalogue(
            cursor=cursor,
            limit=1,
            max_bytes=_BOUND,
            deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
        )
    assert native._counts(runtime) == before


@pytest.mark.asyncio
async def test_cursor_allocation_and_native_cut_proof_remain_required(
    runtime: ExecutionStoreRuntime,
) -> None:
    await native._registered(runtime)
    repository = native._repository(runtime)
    page = await native._page(repository, limit=1, bound=_BOUND)
    decoded = loads_strict(page.canonical_bytes())
    assert isinstance(decoded, dict)
    cursor = canonical_bytes({"cut": decoded["cut"], "after": decoded["next_after"]})
    port = OriginalPromotionCatalogue(repository)
    with pytest.raises(CatalogueCursorError):
        await port.read_catalogue(
            cursor=cursor,
            limit=1,
            max_bytes=len(cursor) - 1,
            deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
        )
    cut = dict(decoded["cut"])
    cut["row_hash"] = "a" * 64
    with pytest.raises(AuditIntegrityError, match="AUDIT_CUT_MISMATCH"):
        await port.read_catalogue(
            cursor=canonical_bytes({"cut": cut, "after": None}),
            limit=1,
            max_bytes=_BOUND,
            deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
        )


@pytest.mark.asyncio
async def test_missing_native_registrar_does_not_become_empty_catalogue(
    runtime: ExecutionStoreRuntime,
) -> None:
    repository = PromotionRepository(runtime.core_writer)
    with pytest.raises(PromotionStoreError, match="REGISTRAR_MISSING"):
        await OriginalPromotionCatalogue(repository).read_catalogue(
            cursor=None,
            limit=1,
            max_bytes=_BOUND,
            deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
        )
