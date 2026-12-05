"""Native metadata allocation is independent of the full-definition read grant.

The original RuleVersion publisher and registrar issue the receipt through Core
FULL. Component CodeRuleDefinition DATA grants no native caller or trading PASS.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_adapt_runtime import genesis
from tests.unit.learn.runtime.test_rule_version_custody import _publish
from tests.unit.promo import test_strategy_registration as original
from trader.learn.promote.catalogue import CatalogueBudgetError
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.strategy import StrategyRepository, StrategyStoreError
from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from trader.learn.promote.strategy_registration import StrategyRegistration
    from trader.store.connection import Params, Row
    from trader.store.runtime import ExecutionStoreRuntime

runtime = original.runtime
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


def metadata(
    repository: StrategyRepository,
    registration: StrategyRegistration,
    *,
    audit_cut: int,
    max_bytes: int,
) -> StrategyRegistration | None:
    deadline = repository.clock.monotonic_ns() + _WAIT_NS

    def read(writer: WriterConnection) -> StrategyRegistration | None:
        with writer.transaction():
            return repository.metadata_pending(
                writer,
                version_id=registration.strategy_version_id,
                audit_cut=audit_cut,
                max_bytes=max_bytes,
                deadline_ns=deadline,
            )

    return repository.owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


async def _metadata_allocation_case(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    rule, manifest = original._rule(), genesis()
    definition = original._definition(rule)
    body = definition.content_bytes()
    assert len(body) > 1
    _publish(runtime.core_writer, manifest, (rule,))
    adequate = StrategyRepository(runtime.core_writer, max_definition_bytes=len(body))
    receipt = await adequate.register(
        definition,
        adapt_set_id=manifest.adapt_set_id,
        parent_strategy_version_id=None,
        deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS,
    )
    registration = receipt.registration
    assert receipt.definition_bytes == body
    smaller = StrategyRepository(runtime.core_writer, max_definition_bytes=len(body) - 1)
    assert 0 < smaller.max_definition_bytes < len(body)
    before = original._counts(runtime)
    audit_payload = runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).payload(registration.audit_sequence),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert canonical_bytes(audit_payload["strategy_registration"]) == registration.canonical_bytes()
    metadata_bytes = len(registration.canonical_bytes()) + len(canonical_bytes(audit_payload))

    # A smaller full-code grant still refuses the actual BLOB. This protection
    # is independent of the metadata-only resource being exercised below.
    with pytest.raises(StrategyStoreError, match="DEFINITION_SIZE_OR_STORAGE_REFUSED"):
        await smaller.read(
            registration.strategy_version_id,
            deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS,
        )
    assert (
        await adequate.read(
            registration.strategy_version_id, deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS
        )
        == receipt
    )

    allocated_blobs: list[bytes] = []
    query = WriterConnection.query

    def observe_allocations(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        rows = query(writer, sql, params)
        allocated_blobs.extend(value for row in rows for value in row if type(value) is bytes)
        return rows

    with monkeypatch.context() as patch:
        patch.setattr(WriterConnection, "query", observe_allocations)
        baseline = metadata(
            adequate, registration, audit_cut=registration.audit_sequence, max_bytes=metadata_bytes
        )
        assert baseline == registration
        projected = metadata(
            smaller, registration, audit_cut=registration.audit_sequence, max_bytes=metadata_bytes
        )
        assert projected == baseline
        assert projected is not None
        assert projected.canonical_bytes() == receipt.registration.canonical_bytes()
        assert not allocated_blobs  # Actual native query results allocated no definition BLOB.
        assert (
            metadata(
                smaller,
                registration,
                audit_cut=registration.audit_sequence - 1,
                max_bytes=metadata_bytes,
            )
            is None
        )
        with pytest.raises(CatalogueBudgetError, match="METADATA_READ_BUDGET_EXCEEDED"):
            metadata(
                smaller,
                registration,
                audit_cut=registration.audit_sequence,
                max_bytes=metadata_bytes - 1,
            )
        assert not allocated_blobs

    with pytest.raises(StrategyStoreError, match="DEFINITION_SIZE_OR_STORAGE_REFUSED"):
        await smaller.read(
            registration.strategy_version_id,
            deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS,
        )
    assert (
        await adequate.read(
            registration.strategy_version_id, deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS
        )
        == receipt
    )
    assert original._counts(runtime) == before


def test_original_metadata_does_not_consume_the_full_definition_read_grant(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def bounded_case() -> None:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await _metadata_allocation_case(runtime, monkeypatch)

    asyncio.run(bounded_case())
