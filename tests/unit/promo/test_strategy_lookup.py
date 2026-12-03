"""Prospective semantic lookup reads the original registrar without retaining DATA."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn import test_adapt as data
from tests.unit.learn.runtime.test_adapt_runtime import genesis
from tests.unit.learn.runtime.test_rule_version_custody import _publish
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_strategy_registration import (
    _counts,
    _definition,
    _register,
    _repository,
    _rule,
    runtime,
)
from trader.store.repos.strategy import StrategyCollisionError, StrategyStoreError

if TYPE_CHECKING:
    from trader.learn.promote.strategy_registration import StrategyRegistrationReceipt
    from trader.store.connection import WriterConnection
    from trader.store.runtime import ExecutionStoreRuntime

__all__ = ["runtime"]


def test_unpublished_prospective_definition_lookup_is_read_only_and_absent(
    runtime: ExecutionStoreRuntime,
) -> None:
    repository, definition = _repository(runtime), _definition(_rule())
    before = _counts(runtime)

    def read(writer: WriterConnection) -> None:
        with writer.transaction():
            assert (
                repository.find_definition_pending(
                    writer,
                    definition,
                    deadline_ns=runtime.clock.monotonic_ns()
                    + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                )
                is None
            )

    runtime.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert _counts(runtime) == before


async def _case_test_same_semantics_returns_original_receipt_before_new_rule_metadata_is_published(
    runtime: ExecutionStoreRuntime,
) -> None:
    rule = _rule()
    _publish(runtime.core_writer, genesis(), (rule,))
    definition = _definition(rule)
    original = await _register(runtime, definition)
    # A second research source would create different DATA metadata. Lookup
    # preserves the original source before any new set or rule is retained.
    prospective_rule = data.changed(
        rule, rule_version_id="rv_" + "1" * 26, created_utc_ns=rule.created_utc_ns + 1
    )
    prospective = _definition(prospective_rule)
    assert prospective.rule_version_id != definition.rule_version_id
    assert prospective.content_bytes() == definition.content_bytes()
    before = _counts(runtime)
    repository = _repository(runtime)
    owner = repository.owner
    deadline = runtime.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    checks: list[int] = []

    def read(writer: WriterConnection) -> StrategyRegistrationReceipt | None:
        with writer.transaction(), writer.read_budget(lambda: checks.append(1)):
            lease = writer._active_read_budget()
            found = repository.find_definition_pending(
                writer,
                prospective,
                deadline_ns=deadline,
            )
            assert writer._active_read_budget() is lease
            return found

    assert owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) == original
    assert checks
    assert _counts(runtime) == before


def test_same_semantics_returns_original_receipt_before_new_rule_metadata_is_published(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_same_semantics_returns_original_receipt_before_new_rule_metadata_is_published(
            runtime
        )
    )


async def _case_test_lookup_keeps_real_short_id_collision_refusal_without_writes(
    runtime: ExecutionStoreRuntime,
) -> None:
    rule = _rule()
    _publish(runtime.core_writer, genesis(), (rule,))
    left = _definition(rule, operation="operation:fixture:55700")
    right = _definition(rule, operation="operation:fixture:96109")
    assert left.content_sha256()[:8] == right.content_sha256()[:8] == "3740b21c"
    assert left.content_sha256() != right.content_sha256()
    await _register(runtime, left)
    before = _counts(runtime)
    repository = _repository(runtime)
    owner = repository.owner
    deadline = runtime.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000

    def read(writer: WriterConnection) -> None:
        with writer.transaction():
            repository.find_definition_pending(
                writer,
                right,
                deadline_ns=deadline,
            )

    with pytest.raises(StrategyCollisionError, match="SHORT_ID_FULL_HASH_COLLISION"):
        owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert _counts(runtime) == before


def test_lookup_keeps_real_short_id_collision_refusal_without_writes(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_lookup_keeps_real_short_id_collision_refusal_without_writes(runtime))


def test_lookup_retains_original_full_transaction_and_deadline_requirements(
    runtime: ExecutionStoreRuntime,
) -> None:
    repository, definition = _repository(runtime), _definition(_rule())

    def read(writer: WriterConnection) -> None:
        with pytest.raises(StrategyStoreError, match="ORIGINAL_TRANSACTION_REQUIRED"):
            repository.find_definition_pending(
                writer,
                definition,
                deadline_ns=runtime.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
            )
        with writer.transaction(), pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
            repository.find_definition_pending(
                writer, definition, deadline_ns=runtime.clock.monotonic_ns()
            )

    runtime.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
