"""Actual original read/encode controls; catalogue DATA grants no authority."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo import test_catalogue as native
from tests.unit.promo.async_support import run_case
from trader.learn.promote.catalogue import CatalogueBudgetError as CoreCatalogueBudgetError
from trader.learn.promote.catalogue_port import CatalogueCursorError, OriginalPromotionCatalogue
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.repos.promotion import PromotionCatalogueUnavailableError, PromotionRepository
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.promotion_catalogue_port import (
    CatalogueBudgetError,
    CatalogueUnavailableError,
)
from trader_domain.promotion_catalogue_port import (
    CatalogueCursorError as PortCatalogueCursorError,
)

if TYPE_CHECKING:
    from trader.store.audit_db import AuditHead
    from trader.store.runtime import ExecutionStoreRuntime
    from trader_domain.promotion_catalogue_port import PromotionCatalogueReadPort

runtime = native.runtime

_BOUND = 1_048_576
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


def test_existing_core_error_paths_reexport_the_canonical_port_types() -> None:
    assert CoreCatalogueBudgetError is CatalogueBudgetError
    assert CatalogueCursorError is PortCatalogueCursorError


async def _case_test_port_returns_exact_native_page_and_fixed_cut_after_later_write(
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


def test_port_returns_exact_native_page_and_fixed_cut_after_later_write(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_port_returns_exact_native_page_and_fixed_cut_after_later_write(runtime))


async def _case_test_malformed_cursor_is_refused_without_store_effect(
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


@pytest.mark.parametrize(
    "cursor",
    [
        b"",
        b"{}",
        b'{"cut":null,"after":null}',
        b'{"cut":{},"after":null,"extra":1}',
        b"not-json",
        b"\xff",
        b'{"cut":null,"cut":null,"after":null}',
    ],
)
def test_malformed_cursor_is_refused_without_store_effect(
    runtime: ExecutionStoreRuntime, cursor: bytes
) -> None:
    run_case(_case_test_malformed_cursor_is_refused_without_store_effect(runtime, cursor))


async def _case_test_cursor_allocation_and_native_cut_proof_remain_required(
    runtime: ExecutionStoreRuntime,
) -> None:
    await native._registered(runtime)
    repository = native._repository(runtime)
    page = await native._page(repository, limit=1, bound=_BOUND)
    decoded = loads_strict(page.canonical_bytes())
    assert isinstance(decoded, dict)
    cursor = canonical_bytes({"cut": decoded["cut"], "after": decoded["next_after"]})
    port = OriginalPromotionCatalogue(repository)
    before = native._counts(runtime)
    with pytest.raises(CatalogueCursorError):
        await port.read_catalogue(
            cursor=cursor,
            limit=1,
            max_bytes=len(cursor) - 1,
            deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
        )
    cut = dict(decoded["cut"])
    cut["row_hash"] = "a" * 64
    with pytest.raises(CatalogueCursorError, match="AUDIT_CUT_MISMATCH"):
        await port.read_catalogue(
            cursor=canonical_bytes({"cut": cut, "after": None}),
            limit=1,
            max_bytes=_BOUND,
            deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
        )
    with pytest.raises(CatalogueBudgetError):
        await port.read_catalogue(
            cursor=None,
            limit=1,
            max_bytes=1,
            deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
        )
    assert native._counts(runtime) == before
    assert (
        await port.read_catalogue(
            cursor=None,
            limit=1,
            max_bytes=_BOUND,
            deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
        )
        == page.canonical_bytes()
    )


def test_cursor_allocation_and_native_cut_proof_remain_required(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_cursor_allocation_and_native_cut_proof_remain_required(runtime))


async def _case_test_missing_native_registrar_does_not_become_empty_catalogue(
    runtime: ExecutionStoreRuntime,
) -> None:
    repository = PromotionRepository(runtime.core_writer)
    before = native._counts(runtime)
    with pytest.raises(CatalogueUnavailableError) as refused:
        await OriginalPromotionCatalogue(repository).read_catalogue(
            cursor=None,
            limit=1,
            max_bytes=_BOUND,
            deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
        )
    assert type(refused.value.__cause__) is PromotionCatalogueUnavailableError
    assert str(refused.value.__cause__) == "PROMOTION_CATALOGUE_REGISTRAR_MISSING"
    assert native._counts(runtime) == before


def test_missing_native_registrar_does_not_become_empty_catalogue(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_missing_native_registrar_does_not_become_empty_catalogue(runtime))


async def _case_test_original_prefix_failure_and_cause_propagate_unchanged(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
    failure_type: type[AuditIntegrityError | TimeoutError],
) -> None:
    repository = native._repository(runtime)
    failure = failure_type("original prefix source failure")
    cause = OSError("original prefix source cause")

    def failed_prefix(_audit: AuditLog) -> AuditHead:
        raise failure from cause

    monkeypatch.setattr(AuditLog, "verify_new", failed_prefix)
    before = native._counts(runtime)
    with pytest.raises(failure_type) as refused:
        await OriginalPromotionCatalogue(repository).read_catalogue(
            cursor=None,
            limit=1,
            max_bytes=_BOUND,
            deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
        )
    assert refused.value is failure
    assert refused.value.__cause__ is cause
    assert native._counts(runtime) == before


@pytest.mark.parametrize("failure_type", [AuditIntegrityError, TimeoutError])
def test_original_prefix_failure_and_cause_propagate_unchanged(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
    failure_type: type[AuditIntegrityError | TimeoutError],
) -> None:
    run_case(
        _case_test_original_prefix_failure_and_cause_propagate_unchanged(
            runtime, monkeypatch, failure_type
        )
    )


async def _case_test_actual_corrupt_audit_prefix_is_not_reclassified_as_bad_cursor(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    await native._registered(runtime)
    repository = native._repository(runtime)
    page = await native._page(repository)
    verify_new = AuditLog.verify_new
    failures: list[AuditIntegrityError] = []

    def original_prefix(audit: AuditLog) -> AuditHead:
        try:
            return verify_new(audit)
        except AuditIntegrityError as failure:
            failures.append(failure)
            raise

    monkeypatch.setattr(AuditLog, "verify_new", original_prefix)
    # Damage actual original bytes through the existing independent SQLite
    # corruption-control pattern. No caller cursor can convert this into DATA.
    with closing(sqlite3.connect(runtime.core_writer.settings.path, autocommit=True)) as raw:
        raw.execute("DROP TRIGGER audit_log_no_update")
        raw.execute("UPDATE audit_log SET row_hash=? WHERE seq=?", ("f" * 64, page.cut.sequence))
    before = native._counts(runtime)
    with pytest.raises(AuditIntegrityError) as refused:
        await OriginalPromotionCatalogue(repository).read_catalogue(
            cursor=canonical_bytes(
                {
                    "cut": {"database_name": "core.db", "sequence": 0, "row_hash": "bad-cut"},
                    "after": None,
                }
            ),
            limit=1,
            max_bytes=_BOUND,
            deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
        )
    assert failures == [refused.value]
    assert native._counts(runtime) == before


def test_actual_corrupt_audit_prefix_is_not_reclassified_as_bad_cursor(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(
        _case_test_actual_corrupt_audit_prefix_is_not_reclassified_as_bad_cursor(
            runtime, monkeypatch
        )
    )


async def _case_test_original_deadline_expiring_inside_prefix_verification_propagates(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    await native._registered(runtime)
    repository = native._repository(runtime)
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    deadline = clock.monotonic_ns() + _WAIT_NS
    verify_new = AuditLog.verify_new
    failures: list[TimeoutError] = []

    def original_prefix(audit: AuditLog) -> AuditHead:
        clock.advance_ns(_WAIT_NS)
        try:
            return verify_new(audit)
        except TimeoutError as failure:
            failures.append(failure)
            raise

    monkeypatch.setattr(AuditLog, "verify_new", original_prefix)
    before = native._counts(runtime)
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED") as refused:
        await OriginalPromotionCatalogue(repository).read_catalogue(
            cursor=None, limit=1, max_bytes=_BOUND, deadline_ns=deadline
        )
    assert failures == [refused.value]
    assert native._counts(runtime) == before


def test_original_deadline_expiring_inside_prefix_verification_propagates(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(
        _case_test_original_deadline_expiring_inside_prefix_verification_propagates(
            runtime, monkeypatch
        )
    )
