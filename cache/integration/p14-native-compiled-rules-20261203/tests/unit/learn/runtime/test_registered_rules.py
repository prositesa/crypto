"""Actual retained DATA -> native LAB registration -> implemented-code source join.

Fixture pins and refs are controlled DATA, not installed-code or native caller
authority. The join supplies no account, current stage, configuration or trade grant.
"""

from __future__ import annotations

import asyncio
import sqlite3
from hashlib import sha256
from threading import Event
from typing import TYPE_CHECKING, NamedTuple

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.plans.test_catalogue import registration
from tests.unit.plans.test_strategy_definition import definition_case
from tests.unit.promo.test_strategy_registration import runtime
from trader.learn.adapt.registered import (
    NativeRegisteredRules,
    RegisteredRuleError,
    RegisteredRuleHold,
)
from trader.plans.catalogue import crp3_catalogue_genesis, rule_definition
from trader.store import WriterConnection, core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.learn_adapt import LearnAdaptRepository
from trader.store.repos.strategy import StrategyRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import PositionDirection
from trader_domain.strategy_definition import CodeRuleDefinition, CodeSourcePin

if TYPE_CHECKING:
    from pathlib import Path

    from trader.learn.adapt.registered import RegisteredRuleResolution
    from trader.learn.promote.strategy_registration import StrategyRegistrationReceipt
    from trader.store.connection import Params, Row
    from trader.store.repos.learn_adapt import RuleDefinitionReceipt
    from trader_domain.learn_adapt import AdaptationSet, RuleVersion

__all__ = ["runtime"]

WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
DEFINITION_BYTES = 262_144
PHYSICAL_READ = (
    "WITH RECURSIVE registered_read(n) AS "
    "(VALUES(1) UNION ALL SELECT n+1 FROM registered_read WHERE n<1000000) "
    "SELECT sum(n) FROM registered_read"
)


class StoredCase(NamedTuple):
    adaptation: LearnAdaptRepository
    strategies: StrategyRepository
    reader: NativeRegisteredRules
    definition: CodeRuleDefinition
    rule: RuleVersion
    manifest: AdaptationSet
    retained: RuleDefinitionReceipt
    receipt: StrategyRegistrationReceipt


def deadline(store: ExecutionStoreRuntime) -> int:
    return store.clock.monotonic_ns() + WAIT_NS


def counts(store: ExecutionStoreRuntime) -> tuple[int, ...]:
    def read(writer: WriterConnection) -> tuple[int, ...]:
        rows = writer.query(
            "SELECT (SELECT COUNT(*) FROM learn_adapt_set),"
            "(SELECT COUNT(*) FROM strategy_version),(SELECT COUNT(*) FROM config),"
            "(SELECT COUNT(*) FROM learn_adapt_event),(SELECT COUNT(*) FROM audit_log),"
            "(SELECT COUNT(*) FROM event_outbox)"
        )
        assert len(rows) == 1
        result: list[int] = []
        for value in rows[0]:
            assert type(value) is int
            result.append(value)
        return tuple(result)

    return store.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


async def stored(
    store: ExecutionStoreRuntime, definition: CodeRuleDefinition | None = None
) -> StoredCase:
    rule, specs, original = definition_case()
    versions, registrations, manifest = crp3_catalogue_genesis(**registration())
    assert versions == (rule,)
    assert registrations == specs
    selected = original if definition is None else definition
    adaptation = LearnAdaptRepository(store.core_writer)
    strategies = StrategyRepository(store.core_writer, max_definition_bytes=DEFINITION_BYTES)
    retained = await adaptation.retain_definition_set(
        manifest,
        versions,
        source_ref="original-p10-factory-data",
        source_json=canonical_bytes({"definition": loads_strict(selected.canonical_bytes())}),
        deadline_ns=deadline(store),
    )
    receipt = await strategies.register(
        selected,
        adapt_set_id=manifest.adapt_set_id,
        parent_strategy_version_id=None,
        deadline_ns=deadline(store),
    )
    return StoredCase(
        adaptation,
        strategies,
        NativeRegisteredRules(adaptation, strategies),
        selected,
        rule,
        manifest,
        retained,
        receipt,
    )


async def resolve(store: ExecutionStoreRuntime, source: StoredCase) -> RegisteredRuleResolution:
    return await source.reader.resolve(
        version_id=source.receipt.registration.strategy_version_id,
        expected=source.definition,
        deadline_ns=deadline(store),
    )


def test_actual_factory_registration_joins_specific_original_bytes_without_a_current_grant(
    runtime: ExecutionStoreRuntime,
) -> None:
    asyncio.run(
        _check_actual_factory_registration_joins_specific_original_bytes_without_a_current_grant(
            runtime
        )
    )


async def _check_actual_factory_registration_joins_specific_original_bytes_without_a_current_grant(
    runtime: ExecutionStoreRuntime,
) -> None:
    source = await stored(runtime)
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    clock.step_utc_ns(-1)
    unrelated = runtime.core_writer.call(
        lambda writer: AuditLog(writer, clock).append(
            "UNRELATED_REGISTERED_RULE_READ", {}, AuditContext("SYSTEM", "unit.registered")
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    before = counts(runtime)
    result = await resolve(runtime, source)
    assert result.hold is None
    binding = result.binding
    assert binding is not None
    assert binding.definition == source.definition
    assert binding.definition.content_bytes() == source.receipt.definition_bytes
    assert binding.rule_version.canonical_bytes() == source.rule.canonical_bytes()
    assert binding.receipt == source.receipt
    provenance = binding.provenance
    assert provenance.adapt_set_id == source.manifest.adapt_set_id
    assert provenance.manifest_sha256 == source.manifest.digest()
    assert provenance.rule_version_json == source.rule.canonical_bytes()
    assert provenance.rule_version_sha256 == sha256(source.rule.canonical_bytes()).hexdigest()
    assert provenance.audit_sequence == source.retained.audit_sequence
    assert provenance.audit_record_hash == source.retained.audit_record_hash
    assert provenance.recorded_utc_ns == source.retained.recorded_utc_ns
    assert provenance.audit_sequence < unrelated.sequence
    assert provenance.recorded_utc_ns > clock.now_utc_ns()
    assert binding.receipt.registration.origin_stage == "LAB"
    assert binding.receipt.registration.strategy_version_id == (
        "crp3_strategy@v1.0#" + source.definition.content_sha256()[:8]
    )
    assert counts(runtime) == before
    assert (await source.adaptation.capture(deadline_ns=deadline(runtime))).manifest is None

    def specific(writer: WriterConnection) -> None:
        assert writer.query(
            "SELECT row_hash,ts_utc_ns FROM audit_log WHERE seq=?", (provenance.audit_sequence,)
        ) == [(provenance.audit_record_hash, provenance.recorded_utc_ns)]

    runtime.core_writer.call(specific, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_reopen_reads_the_original_registration_and_specific_retained_source(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    asyncio.run(
        _check_reopen_reads_the_original_registration_and_specific_retained_source(
            runtime, tmp_path
        )
    )


async def _check_reopen_reads_the_original_registration_and_specific_retained_source(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    source = await stored(runtime)
    original = await resolve(runtime, source)
    runtime.close()
    reopened = ExecutionStoreRuntime(
        ManualClock(200), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        reopened.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        reader = NativeRegisteredRules(
            LearnAdaptRepository(reopened.core_writer),
            StrategyRepository(reopened.core_writer, max_definition_bytes=DEFINITION_BYTES),
        )
        assert (
            await reader.resolve(
                version_id=source.receipt.registration.strategy_version_id,
                expected=source.definition,
                deadline_ns=deadline(reopened),
            )
            == original
        )
    finally:
        reopened.close()


@pytest.mark.parametrize("identity", ["missing_strategy@v1.0#00000000", "rule-version"])
def test_missing_native_identity_and_rv_prefix_are_not_converted_or_minted(
    runtime: ExecutionStoreRuntime, identity: str
) -> None:
    asyncio.run(
        _check_missing_native_identity_and_rv_prefix_are_not_converted_or_minted(runtime, identity)
    )


async def _check_missing_native_identity_and_rv_prefix_are_not_converted_or_minted(
    runtime: ExecutionStoreRuntime, identity: str
) -> None:
    source = await stored(runtime)
    version_id = source.rule.rule_version_id if identity == "rule-version" else identity
    before = counts(runtime)
    result = await source.reader.resolve(
        version_id=version_id, expected=source.definition, deadline_ns=deadline(runtime)
    )
    assert result.binding is None
    assert result.hold is RegisteredRuleHold.NATIVE_STRATEGY_UNAVAILABLE
    assert counts(runtime) == before


def test_native_registration_does_not_supply_an_absent_expected_code_definition(
    runtime: ExecutionStoreRuntime,
) -> None:
    asyncio.run(
        _check_native_registration_does_not_supply_an_absent_expected_code_definition(runtime)
    )


async def _check_native_registration_does_not_supply_an_absent_expected_code_definition(
    runtime: ExecutionStoreRuntime,
) -> None:
    source = await stored(runtime)
    result = await source.reader.resolve(
        version_id=source.receipt.registration.strategy_version_id,
        expected=None,
        deadline_ns=deadline(runtime),
    )
    assert result.binding is None
    assert result.hold is RegisteredRuleHold.EXPECTED_DEFINITION_UNAVAILABLE


@pytest.mark.parametrize("metadata", ["strategy-id", "major", "minor"])
def test_an_independent_factory_definition_cannot_replace_registered_metadata(
    runtime: ExecutionStoreRuntime, metadata: str
) -> None:
    asyncio.run(
        _check_an_independent_factory_definition_cannot_replace_registered_metadata(
            runtime, metadata
        )
    )


async def _check_an_independent_factory_definition_cannot_replace_registered_metadata(
    runtime: ExecutionStoreRuntime, metadata: str
) -> None:
    source = await stored(runtime)
    if metadata == "strategy-id":
        _rule, _specs, expected = definition_case(strategy_id="another_crp3_strategy")
    elif metadata == "major":
        _rule, _specs, expected = definition_case(major=2)
    else:
        _rule, _specs, expected = definition_case(minor=1)
    result = await source.reader.resolve(
        version_id=source.receipt.registration.strategy_version_id,
        expected=expected,
        deadline_ns=deadline(runtime),
    )
    assert result.binding is None
    assert result.hold is RegisteredRuleHold.EXPECTED_METADATA_MISMATCH


@pytest.mark.parametrize("different", ["source-pin", "categorical-selection"])
def test_original_factory_content_must_match_both_retained_rule_and_registered_full_hash(
    runtime: ExecutionStoreRuntime, different: str
) -> None:
    asyncio.run(
        _check_original_factory_content_must_match_both_retained_rule_and_registered_full_hash(
            runtime, different
        )
    )


async def _check_original_factory_content_must_match_both_retained_rule_and_registered_full_hash(
    runtime: ExecutionStoreRuntime, different: str
) -> None:
    source = await stored(runtime)
    if different == "source-pin":
        _rule, _specs, expected = definition_case(
            source_pins=(CodeSourcePin(path="src/trader_domain/rule_specs.py", sha256="c" * 64),)
        )
    else:
        (rule,), specs, _manifest = crp3_catalogue_genesis(**registration(lookback=30))
        expected = rule_definition(
            rule,
            specs,
            strategy_id=source.definition.strategy_id,
            major=1,
            minor=0,
            source_pins=source.definition.source_pins,
            n=30,
            timeframe=Timeframe.H1,
            side=PositionDirection.LONG,
        )
    result = await source.reader.resolve(
        version_id=source.receipt.registration.strategy_version_id,
        expected=expected,
        deadline_ns=deadline(runtime),
    )
    assert result.binding is None
    assert result.hold is RegisteredRuleHold.CODE_DEFINITION_MISMATCH


@pytest.mark.parametrize("external", ["one-minute", "short", "other-operation"])
def test_registered_external_definition_is_not_promoted_to_implemented_code(
    runtime: ExecutionStoreRuntime, external: str
) -> None:
    asyncio.run(
        _check_registered_external_definition_is_not_promoted_to_implemented_code(runtime, external)
    )


async def _check_registered_external_definition_is_not_promoted_to_implemented_code(
    runtime: ExecutionStoreRuntime, external: str
) -> None:
    _rule, _specs, original = definition_case()
    fields = original.model_dump()
    fields["strategy_id"] = "external_crp3_strategy"
    if external == "one-minute":
        fields["timeframe"] = Timeframe.M1
    elif external == "short":
        fields["side"] = PositionDirection.SHORT
    else:
        fields["operation_refs"] = ("external:unimplemented-operation",)
    # Ordinary externally authored definition DATA is valid for the registrar;
    # only the actual P10 factory can establish the implemented-code binding.
    definition = CodeRuleDefinition(**fields)
    source = await stored(runtime, definition)
    result = await resolve(runtime, source)
    assert source.receipt.registration.origin_stage == "LAB"
    assert result.binding is None
    assert result.hold is (
        RegisteredRuleHold.CODE_DEFINITION_MISMATCH
        if external == "other-operation"
        else RegisteredRuleHold.UNSUPPORTED_CODE_DEFINITION
    )


def test_pending_join_requires_the_actual_transaction_and_same_owned_writer(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    asyncio.run(
        _check_pending_join_requires_the_actual_transaction_and_same_owned_writer(runtime, tmp_path)
    )


async def _check_pending_join_requires_the_actual_transaction_and_same_owned_writer(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    source = await stored(runtime)
    version_id = source.receipt.registration.strategy_version_id
    original_deadline = deadline(runtime)
    with pytest.raises(RegisteredRuleError, match="CALLER_TRANSACTION_REQUIRED"):
        runtime.core_writer.call(
            lambda writer: source.reader.resolve_pending(
                writer,
                version_id=version_id,
                expected=source.definition,
                deadline_ns=original_deadline,
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
    directory = tmp_path / "another-owned-core"
    directory.mkdir()
    foreign = WriterThread(core_database_settings(directory), runtime.clock)
    try:
        with pytest.raises(RegisteredRuleError, match="SAME_CORE_OWNER_AND_CLOCK_REQUIRED"):
            NativeRegisteredRules(
                source.adaptation,
                StrategyRepository(foreign, max_definition_bytes=DEFINITION_BYTES),
            )

        def foreign_read(writer: WriterConnection) -> None:
            with writer.transaction():
                source.reader.resolve_pending(
                    writer,
                    version_id=version_id,
                    expected=source.definition,
                    deadline_ns=original_deadline,
                )

        with pytest.raises(RegisteredRuleError, match="WRITER_NOT_OWNED"):
            foreign.call(foreign_read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    finally:
        foreign.close()


def test_original_deadline_interrupts_the_actual_native_registration_query(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    asyncio.run(
        _check_original_deadline_interrupts_the_actual_native_registration_query(
            runtime, monkeypatch
        )
    )


async def _check_original_deadline_interrupts_the_actual_native_registration_query(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = await stored(runtime)
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    original_deadline = deadline(runtime)
    original_clock, original_query = clock.monotonic_ns, WriterConnection.query
    state = {"reading": False, "checks": 0, "completed": False}

    def at_progress() -> int:
        if state["reading"]:
            state["checks"] += 1
            if state["checks"] == 2:
                clock.advance_ns(original_deadline - original_clock())
        return original_clock()

    def actual_query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if sql.startswith("SELECT content_sha256,CASE"):
            state["reading"] = True
            try:
                original_query(writer, PHYSICAL_READ)
                state["completed"] = True
            finally:
                state["reading"] = False
        return original_query(writer, sql, params)

    before = counts(runtime)
    with monkeypatch.context() as patch:
        patch.setattr(clock, "monotonic_ns", at_progress)
        patch.setattr(WriterConnection, "query", actual_query)
        with pytest.raises(TimeoutError, match="REGISTERED_RULE_ORIGINAL_DEADLINE_ENDED"):
            await source.reader.resolve(
                version_id=source.receipt.registration.strategy_version_id,
                expected=source.definition,
                deadline_ns=original_deadline,
            )
    assert state["checks"] == 2
    assert not state["completed"]
    assert clock.monotonic_ns() == original_deadline
    assert runtime.core_writer.call(
        lambda writer: writer.query("SELECT 1"), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) == [(1,)]
    assert counts(runtime) == before


def test_pending_join_preserves_the_callers_original_physical_read_lease(
    runtime: ExecutionStoreRuntime,
) -> None:
    asyncio.run(_check_pending_join_preserves_the_callers_original_physical_read_lease(runtime))


async def _check_pending_join_preserves_the_callers_original_physical_read_lease(
    runtime: ExecutionStoreRuntime,
) -> None:
    source = await stored(runtime)
    original_deadline = deadline(runtime)
    checks: list[int] = []

    def check() -> None:
        now = runtime.clock.monotonic_ns()
        checks.append(now)
        if now >= original_deadline:
            raise TimeoutError("original registered-rule caller lease ended")

    def read(writer: WriterConnection) -> RegisteredRuleResolution:
        with writer.transaction(), writer.read_budget(check):
            token = writer._active_read_budget()
            result = source.reader.resolve_pending(
                writer,
                version_id=source.receipt.registration.strategy_version_id,
                expected=source.definition,
                deadline_ns=original_deadline,
            )
            assert writer._active_read_budget() is token
            assert writer.query("SELECT 1") == [(1,)]
            return result

    result = runtime.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert result.binding is not None
    assert checks


@pytest.mark.parametrize("query_failure", [False, True])
def test_cancelled_join_settles_the_actual_reader_and_keeps_its_sql_error_visible(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch, query_failure: bool
) -> None:
    asyncio.run(
        _check_cancelled_join_settles_the_actual_reader_and_keeps_its_sql_error_visible(
            runtime, monkeypatch, query_failure
        )
    )


async def _check_cancelled_join_settles_the_actual_reader_and_keeps_its_sql_error_visible(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch, query_failure: bool
) -> None:
    source = await stored(runtime)
    entered, release = Event(), Event()
    original_query = WriterConnection.query

    def held_query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if sql.startswith("SELECT content_sha256,CASE"):
            result = original_query(writer, sql, params)
            entered.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            if query_failure:
                return original_query(writer, "SELECT * FROM missing_registered_rule_read_table")
            return result
        return original_query(writer, sql, params)

    before = counts(runtime)
    with monkeypatch.context() as patch:
        patch.setattr(WriterConnection, "query", held_query)
        original_tasks = asyncio.all_tasks()
        task = asyncio.create_task(resolve(runtime, source))
        try:
            assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            task.cancel()
        finally:
            release.set()
        if query_failure:
            with pytest.raises(BaseExceptionGroup) as caught:
                await task
            assert any(
                isinstance(error, asyncio.CancelledError) for error in caught.value.exceptions
            )
            assert any(
                isinstance(error, sqlite3.OperationalError) for error in caught.value.exceptions
            )
        else:
            with pytest.raises(asyncio.CancelledError):
                await task
        assert asyncio.all_tasks() <= original_tasks
    assert runtime.core_writer.call(
        lambda writer: writer.query("SELECT 1"), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) == [(1,)]
    assert counts(runtime) == before
    assert (await resolve(runtime, source)).binding is not None
