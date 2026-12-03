"""Real FULL Store component registration; no native Core UID or promotion approval.

The P14 component fixture publishes actual RuleVersion/set/audit rows through its
original repository. It supplies DATA only. Native caller authority and account
acceptance remain the separate official Linux/Core qualification.
"""

from __future__ import annotations

import asyncio
import hashlib
from contextlib import contextmanager
from decimal import Decimal
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn import test_adapt as data
from tests.unit.learn.runtime.test_adapt_runtime import genesis
from tests.unit.learn.runtime.test_rule_version_custody import _publish
from tests.unit.promo.async_support import run_case
from trader.learn.promote.models import SourceDocument, SourceKind, SourceReference
from trader.store import WriterConnection, core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.strategy import (
    StrategyCollisionError,
    StrategyRepository,
    StrategyStoreError,
)
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_adapt import ChallengerBinding, ParamValue
from trader_domain.strategy_definition import CodeRuleDefinition, CodeSourcePin

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.learn.promote.strategy_registration import (
        StrategyRegistration,
        StrategyRegistrationReceipt,
    )
    from trader.store.connection import Params, Row, WriteResult
    from trader_domain.learn_adapt import ParamSpec, RuleVersion

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_DEFINITION_BOUND = 262_144


@pytest.fixture
def runtime(tmp_path: Path) -> Iterator[ExecutionStoreRuntime]:
    store = ExecutionStoreRuntime(ManualClock(100), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        yield store
    finally:
        store.close()


def _rule() -> RuleVersion:
    return data.changed(
        data.version(),
        params=(ParamValue(name="n", value=Decimal(1)),),
        spec_hash=canonical_sha256(()),
    )


def _definition(
    rule: RuleVersion,
    *,
    operation: str = "operation:fixture:0",
    param_specs: tuple[ParamSpec, ...] = (),
) -> CodeRuleDefinition:
    return CodeRuleDefinition(
        strategy_id="fixture_rule",
        major=1,
        minor=0 if rule.parent_rule_version_id is None else 1,
        rule_version_id=rule.rule_version_id,
        change_class=rule.change_class,
        kind="CODE_RULE",
        llm_agent=None,
        source_pins=(CodeSourcePin(path="fixtures/code_rule.py", sha256="a" * 64),),
        lineage_id=rule.lineage_id,
        side=PositionDirection.LONG,
        timeframe=Timeframe.M1,
        param_specs=param_specs,
        param_values=rule.params,
        n_choices=tuple(int(item.value) for item in rule.params if item.name == "n"),
        operation_refs=(operation,),
        objective_ref=rule.objective_ref,
        setup_ref=rule.setup_ref,
        universe_ref=rule.universe_ref,
        hypothesis_ref=rule.hypothesis_ref,
        risk_plan_ref=rule.risk_plan_ref,
        invalidation_ref=rule.invalidation_ref,
    )


def _repository(
    runtime: ExecutionStoreRuntime, *, bound: int = _DEFINITION_BOUND
) -> StrategyRepository:
    return StrategyRepository(runtime.core_writer, max_definition_bytes=bound)


def _counts(runtime: ExecutionStoreRuntime) -> tuple[int, int]:
    def read(writer: WriterConnection) -> tuple[int, int]:
        (row,) = writer.query(
            "SELECT (SELECT COUNT(*) FROM strategy_version),(SELECT COUNT(*) FROM audit_log)"
        )
        registrations, audits = row
        assert type(registrations) is int
        assert type(audits) is int
        return registrations, audits

    return runtime.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


async def _register(
    runtime: ExecutionStoreRuntime,
    definition: CodeRuleDefinition,
    *,
    parent: str | None = None,
) -> StrategyRegistrationReceipt:
    return await _repository(runtime).register(
        definition,
        adapt_set_id=genesis().adapt_set_id,
        parent_strategy_version_id=parent,
        deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS,
    )


async def _case_test_original_definition_and_specific_rule_audit_commit_full_as_lab_data(
    runtime: ExecutionStoreRuntime,
) -> None:
    rule, manifest = _rule(), genesis()
    definition = _definition(rule)
    _publish(runtime.core_writer, manifest, (rule,))
    unrelated = runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).append(
            "UNRELATED_REGISTRATION_COMPONENT", {}, AuditContext("SYSTEM", "component.fixture")
        )
    )
    receipt = await _register(runtime, definition)
    registration = receipt.registration
    assert receipt.definition_bytes == definition.content_bytes()
    assert registration.content_sha256 == definition.content_sha256()
    assert registration.strategy_version_id == (
        "fixture_rule@v1.0#" + definition.content_sha256()[:8]
    )
    assert registration.origin_stage == "LAB"
    assert registration.parent_strategy_version_id is None
    assert registration.rule_source.original_audit_sequence < unrelated.sequence
    assert (
        registration.rule_source.rule_version_sha256
        == hashlib.sha256(rule.canonical_bytes()).hexdigest()
    )
    assert registration.rule_source.manifest_sha256 == manifest.digest()
    assert (
        await _repository(runtime).read(registration.strategy_version_id, deadline_ns=_WAIT_NS)
        == receipt
    )

    def original(writer: WriterConnection) -> None:
        assert writer.query("PRAGMA synchronous") == [(2,)]
        assert writer.query("SELECT COUNT(*) FROM promotion_state") == [(0,)]
        assert writer.query("SELECT COUNT(*) FROM promotion_record") == [(0,)]
        assert writer.query(
            "SELECT content_sha256,definition_bytes,registration_json,audit_seq "
            "FROM strategy_version WHERE strategy_version_id=?",
            (registration.strategy_version_id,),
        ) == [
            (
                definition.content_sha256(),
                definition.content_bytes(),
                registration.canonical_bytes().decode("ascii"),
                registration.audit_sequence,
            )
        ]
        source = registration.rule_source
        assert writer.query(
            "SELECT s.audit_seq,a.row_hash,a.ts_utc_ns FROM learn_adapt_set s "
            "JOIN audit_log a ON a.seq=s.audit_seq WHERE s.adapt_set_id=?",
            (manifest.adapt_set_id,),
        ) == [(source.original_audit_sequence, source.original_record_hash, source.original_utc_ns)]
        audit = AuditLog(writer, runtime.clock)
        payload = audit.payload(registration.audit_sequence)
        assert canonical_bytes(payload["strategy_registration"]) == registration.canonical_bytes()
        audit.verify()
        # Actual native @/# identity remains usable by the existing source codec.
        reference = SourceReference(
            kind=SourceKind.STRATEGY,
            artifact_id=registration.strategy_version_id,
            audit_sequence=registration.audit_sequence,
            payload_sha256=canonical_sha256(payload),
        )
        ((action, actor),) = writer.query(
            "SELECT action,actor FROM audit_log WHERE seq=?", (registration.audit_sequence,)
        )
        assert type(action) is str
        assert type(actor) is str
        document = SourceDocument(
            reference=reference,
            action=action,
            actor=actor,
            payload_json=canonical_bytes(payload).decode("ascii"),
        )
        assert SourceDocument.from_bytes(document.canonical_bytes()) == document

    runtime.core_writer.call(original, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_original_definition_and_specific_rule_audit_commit_full_as_lab_data(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_original_definition_and_specific_rule_audit_commit_full_as_lab_data(runtime)
    )


async def _case_test_reopen_preserves_exact_receipt_and_original_source_not_global_startup_head(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    rule = _rule()
    _publish(runtime.core_writer, genesis(), (rule,))
    first = await _register(runtime, _definition(rule))
    runtime.close()
    restarted = ExecutionStoreRuntime(
        ManualClock(200), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        restarted.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        assert (
            await _repository(restarted).read(
                first.registration.strategy_version_id, deadline_ns=_WAIT_NS
            )
            == first
        )
        assert restarted.core_writer.call(
            lambda writer: writer.query(
                "SELECT action FROM audit_log WHERE seq>? ORDER BY seq",
                (first.registration.audit_sequence,),
            )
        ) == [("SQLITE_STARTUP_GRADE",)]
    finally:
        restarted.close()


def test_reopen_preserves_exact_receipt_and_original_source_not_global_startup_head(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    run_case(
        _case_test_reopen_preserves_exact_receipt_and_original_source_not_global_startup_head(
            runtime, tmp_path
        )
    )


async def _case_test_same_content_replay_preserves_original_provenance_before_later_source_lookup(
    runtime: ExecutionStoreRuntime,
) -> None:
    rule = _rule()
    _publish(runtime.core_writer, genesis(), (rule,))
    definition = _definition(rule)
    first = await _register(runtime, definition)
    before = _counts(runtime)
    later = data.changed(definition, rule_version_id="rv_" + "9" * 26, change_class="MINOR")
    assert later.content_bytes() == definition.content_bytes()
    replay = await _repository(runtime).register(
        later,
        adapt_set_id="ads_" + "9" * 26,
        parent_strategy_version_id="unknown@v1.0#01234567",
        deadline_ns=_WAIT_NS,
    )
    assert replay == first
    assert _counts(runtime) == before


def test_same_content_replay_preserves_original_provenance_before_later_source_lookup(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_same_content_replay_preserves_original_provenance_before_later_source_lookup(
            runtime
        )
    )


async def _case_test_concurrent_same_writer_requests_publish_one_original_registration(
    runtime: ExecutionStoreRuntime,
) -> None:
    rule = _rule()
    _publish(runtime.core_writer, genesis(), (rule,))
    before = _counts(runtime)
    left, right = await asyncio.gather(
        _register(runtime, _definition(rule)), _register(runtime, _definition(rule))
    )
    assert left == right
    assert _counts(runtime) == (before[0] + 1, before[1] + 1)


def test_concurrent_same_writer_requests_publish_one_original_registration(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_concurrent_same_writer_requests_publish_one_original_registration(runtime))


async def _case_test_real_eight_character_sha_collision_refuses_different_full_content(
    runtime: ExecutionStoreRuntime,
) -> None:
    rule = _rule()
    _publish(runtime.core_writer, genesis(), (rule,))
    left = _definition(rule, operation="operation:fixture:55700")
    right = _definition(rule, operation="operation:fixture:96109")
    # Concrete original producer inputs, found once using offline SHA arithmetic;
    # no patched producer, digest, database row or run-time collision search.
    assert (
        left.content_sha256() == "3740b21c97d629b0d1dd0789ebc7be9e7fada33453656c967ce1026d77cc7cb9"
    )
    assert (
        right.content_sha256() == "3740b21c7f4af7340a0b89f596ece55c91690b8d6068cd6bf39e5ba40a97bd4b"
    )
    original = await _register(runtime, left)
    before = _counts(runtime)
    with pytest.raises(StrategyCollisionError, match="SHORT_ID_FULL_HASH_COLLISION"):
        await _register(runtime, right)
    assert _counts(runtime) == before
    assert (
        await _repository(runtime).read(
            original.registration.strategy_version_id, deadline_ns=_WAIT_NS
        )
        == original
    )


def test_real_eight_character_sha_collision_refuses_different_full_content(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_real_eight_character_sha_collision_refuses_different_full_content(runtime))


async def _case_test_missing_original_publication_leaves_no_registration_or_audit(
    runtime: ExecutionStoreRuntime,
) -> None:
    before = _counts(runtime)
    with pytest.raises(StrategyStoreError, match="ORIGINAL_RULE_PUBLICATION_UNAVAILABLE"):
        await _register(runtime, _definition(_rule()))
    assert _counts(runtime) == before
    assert await _repository(runtime).read("absent@v1.0#01234567", deadline_ns=_WAIT_NS) is None


def test_missing_original_publication_leaves_no_registration_or_audit(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_missing_original_publication_leaves_no_registration_or_audit(runtime))


async def _case_test_original_published_rule_must_match_shared_definition_fields(
    runtime: ExecutionStoreRuntime, field: str
) -> None:
    rule = _rule()
    _publish(runtime.core_writer, genesis(), (rule,))
    definition = _definition(rule)
    if field == "param_values":
        definition = data.changed(
            definition, param_values=(ParamValue(name="n", value=Decimal(2)),), n_choices=(2,)
        )
    else:
        definition = data.changed(
            definition, **{field: "MINOR" if field == "change_class" else "other"}
        )
    before = _counts(runtime)
    with pytest.raises(StrategyStoreError, match=r"ORIGINAL_RULE_(DEFINITION|PARAMETERS)_MISMATCH"):
        await _register(runtime, definition)
    assert _counts(runtime) == before


@pytest.mark.parametrize("field", ["lineage_id", "change_class", "risk_plan_ref", "param_values"])
def test_original_published_rule_must_match_shared_definition_fields(
    runtime: ExecutionStoreRuntime, field: str
) -> None:
    run_case(_case_test_original_published_rule_must_match_shared_definition_fields(runtime, field))


async def _case_test_actual_numeric_registration_hash_binds_bounds_grid_and_defaults(
    runtime: ExecutionStoreRuntime,
) -> None:
    specification = data.spec()
    rule = data.changed(
        _rule(),
        params=(
            ParamValue(name="n", value=Decimal(1)),
            ParamValue(name="threshold", value=Decimal(10)),
        ),
        spec_hash=canonical_sha256((specification.model_dump(),)),
    )
    _publish(runtime.core_writer, genesis(), (rule,))
    definition = _definition(rule, param_specs=(specification,))
    mismatched = data.changed(
        definition, param_specs=(data.changed(specification, hi=Decimal(21)),)
    )
    before = _counts(runtime)
    with pytest.raises(StrategyStoreError, match="ORIGINAL_RULE_REGISTRATIONS_MISMATCH"):
        await _register(runtime, mismatched)
    assert _counts(runtime) == before
    receipt = await _register(runtime, definition)
    assert receipt.definition_bytes == definition.content_bytes()


def test_actual_numeric_registration_hash_binds_bounds_grid_and_defaults(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_actual_numeric_registration_hash_binds_bounds_grid_and_defaults(runtime))


def _publish_parent_and_child(runtime: ExecutionStoreRuntime) -> tuple[RuleVersion, RuleVersion]:
    parent = _rule()
    child = data.changed(
        parent,
        rule_version_id="rv_" + "1" * 26,
        parent_rule_version_id=parent.rule_version_id,
        change_class="MINOR",
        version_label="v1.1",
        params=(ParamValue(name="n", value=Decimal(2)),),
    )
    manifest = data.changed(
        genesis(),
        challengers=(
            ChallengerBinding(
                lineage_id=parent.lineage_id, rule_version_ids=(child.rule_version_id,)
            ),
        ),
    )
    _publish(runtime.core_writer, manifest, (parent, child))
    return parent, child


async def _case_test_explicit_parent_binds_actual_registered_parent_and_original_rule_parent(
    runtime: ExecutionStoreRuntime,
) -> None:
    parent, child = _publish_parent_and_child(runtime)
    parent_receipt = await _register(runtime, _definition(parent))
    child_receipt = await _register(
        runtime, _definition(child), parent=parent_receipt.registration.strategy_version_id
    )
    assert child_receipt.registration.parent_strategy_version_id == (
        parent_receipt.registration.strategy_version_id
    )
    assert child_receipt.registration.rule_source.rule_version_id == child.rule_version_id


def test_explicit_parent_binds_actual_registered_parent_and_original_rule_parent(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_explicit_parent_binds_actual_registered_parent_and_original_rule_parent(runtime)
    )


async def _case_test_original_rule_parent_does_not_invent_a_registered_strategy_parent(
    runtime: ExecutionStoreRuntime,
) -> None:
    _, child = _publish_parent_and_child(runtime)
    receipt = await _register(runtime, _definition(child))
    assert receipt.registration.parent_strategy_version_id is None


def test_original_rule_parent_does_not_invent_a_registered_strategy_parent(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_original_rule_parent_does_not_invent_a_registered_strategy_parent(runtime))


async def _case_test_missing_or_unrelated_registered_parent_refuses_without_writes(
    runtime: ExecutionStoreRuntime,
) -> None:
    parent, child = _publish_parent_and_child(runtime)
    before = _counts(runtime)
    with pytest.raises(StrategyStoreError, match="REGISTERED_PARENT_UNAVAILABLE"):
        await _register(runtime, _definition(child), parent="missing@v1.0#01234567")
    assert _counts(runtime) == before
    other = await _register(runtime, data.changed(_definition(parent), strategy_id="another_rule"))
    before = _counts(runtime)
    with pytest.raises(StrategyStoreError, match="ORIGINAL_RULE_PARENT_MISMATCH"):
        await _register(runtime, _definition(child), parent=other.registration.strategy_version_id)
    assert _counts(runtime) == before


def test_missing_or_unrelated_registered_parent_refuses_without_writes(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_missing_or_unrelated_registered_parent_refuses_without_writes(runtime))


async def _case_test_explicit_definition_byte_budget_is_applied_on_issue_and_stored_reads(
    runtime: ExecutionStoreRuntime,
) -> None:
    rule = _rule()
    _publish(runtime.core_writer, genesis(), (rule,))
    definition = _definition(rule)
    small = _repository(runtime, bound=len(definition.content_bytes()) - 1)
    before = _counts(runtime)
    with pytest.raises(StrategyStoreError, match="DEFINITION_SIZE_OR_STORAGE_REFUSED"):
        await small.register(
            definition,
            adapt_set_id=genesis().adapt_set_id,
            parent_strategy_version_id=None,
            deadline_ns=_WAIT_NS,
        )
    assert _counts(runtime) == before
    receipt = await _register(runtime, definition)
    with pytest.raises(StrategyStoreError, match="DEFINITION_SIZE_OR_STORAGE_REFUSED"):
        await small.read(receipt.registration.strategy_version_id, deadline_ns=_WAIT_NS)


def test_explicit_definition_byte_budget_is_applied_on_issue_and_stored_reads(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_explicit_definition_byte_budget_is_applied_on_issue_and_stored_reads(runtime)
    )


def test_pending_registration_joins_the_real_caller_transaction_and_rollback_is_atomic(
    runtime: ExecutionStoreRuntime,
) -> None:
    rule = _rule()
    _publish(runtime.core_writer, genesis(), (rule,))
    repository = _repository(runtime)
    before = _counts(runtime)

    def transaction(writer: WriterConnection) -> None:
        with writer.transaction():
            receipt = repository.register_pending(
                writer,
                _definition(rule),
                adapt_set_id=genesis().adapt_set_id,
                parent_strategy_version_id=None,
                deadline_ns=_WAIT_NS,
            )
            assert (
                repository.read_pending(
                    writer,
                    version_id=receipt.registration.strategy_version_id,
                    deadline_ns=_WAIT_NS,
                )
                == receipt
            )
            raise RuntimeError("component caller rollback")

    with pytest.raises(RuntimeError, match="component caller rollback"):
        runtime.core_writer.call(transaction, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert _counts(runtime) == before


def test_pending_registration_requires_the_actual_full_caller_transaction(
    runtime: ExecutionStoreRuntime,
) -> None:
    repository = _repository(runtime)
    with pytest.raises(StrategyStoreError, match="ORIGINAL_TRANSACTION_REQUIRED"):
        runtime.core_writer.call(
            lambda writer: repository.register_pending(
                writer,
                _definition(_rule()),
                adapt_set_id=genesis().adapt_set_id,
                parent_strategy_version_id=None,
                deadline_ns=_WAIT_NS,
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )


def test_pending_registration_refuses_another_physical_writer(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    directory = tmp_path / "foreign-core"
    directory.mkdir()
    foreign = ExecutionStoreRuntime(ManualClock(100), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    repository = _repository(runtime)
    try:
        foreign.open_writer(core_database_settings(directory), wait_for_dead_holder=True)

        def transaction(writer: WriterConnection) -> None:
            with writer.transaction():
                repository.register_pending(
                    writer,
                    _definition(_rule()),
                    adapt_set_id=genesis().adapt_set_id,
                    parent_strategy_version_id=None,
                    deadline_ns=_WAIT_NS,
                )

        with pytest.raises(StrategyStoreError, match="STRATEGY_WRITER_NOT_OWNED"):
            foreign.core_writer.call(transaction, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    finally:
        foreign.close()


async def _case_test_original_deadline_ends_inside_original_rule_read_and_rolls_back(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    rule = _rule()
    _publish(runtime.core_writer, genesis(), (rule,))
    before = _counts(runtime)
    original = WriterConnection.query
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    reached: list[str] = []

    def expire(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if sql.startswith("SELECT manifest_hash,manifest_json,rule_version_json,audit_seq"):
            reached.append(sql)
            clock.advance_ns(_WAIT_NS - clock.monotonic_ns())
        return original(writer, sql, params)

    monkeypatch.setattr(WriterConnection, "query", expire)
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        await _register(runtime, _definition(rule))
    assert reached
    assert clock.monotonic_ns() == _WAIT_NS
    assert _counts(runtime) == before


def test_original_deadline_ends_inside_original_rule_read_and_rolls_back(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(
        _case_test_original_deadline_ends_inside_original_rule_read_and_rolls_back(
            runtime, monkeypatch
        )
    )


async def _case_test_deadline_after_insert_rolls_back_audit_and_registration_together(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    rule = _rule()
    _publish(runtime.core_writer, genesis(), (rule,))
    before = _counts(runtime)
    original = WriterConnection.execute
    clock = runtime.clock
    assert isinstance(clock, ManualClock)

    def expire(writer: WriterConnection, sql: str, params: Params = ()) -> WriteResult:
        result = original(writer, sql, params)
        if sql.startswith("INSERT INTO strategy_version("):
            clock.advance_ns(_WAIT_NS - clock.monotonic_ns())
        return result

    monkeypatch.setattr(WriterConnection, "execute", expire)
    with pytest.raises(TimeoutError, match="STRATEGY_ORIGINAL_DEADLINE_ENDED"):
        await _register(runtime, _definition(rule))
    assert _counts(runtime) == before


def test_deadline_after_insert_rolls_back_audit_and_registration_together(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(
        _case_test_deadline_after_insert_rolls_back_audit_and_registration_together(
            runtime, monkeypatch
        )
    )


async def _case_test_completed_full_result_survives_clock_expiry_after_commit(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    rule = _rule()
    _publish(runtime.core_writer, genesis(), (rule,))
    definition = _definition(rule)
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    original = WriterConnection.transaction
    committed: list[bool] = []

    @contextmanager
    def expire_after_commit(writer: WriterConnection) -> Iterator[None]:
        with original(writer):
            yield
        committed.append(True)
        clock.advance_ns(max(0, _WAIT_NS - clock.monotonic_ns()))

    with monkeypatch.context() as commit_clock:
        commit_clock.setattr(WriterConnection, "transaction", expire_after_commit)
        receipt = await _register(runtime, definition)
    assert committed == [True]
    assert clock.monotonic_ns() == _WAIT_NS
    saved = await _repository(runtime).read(
        receipt.registration.strategy_version_id, deadline_ns=clock.monotonic_ns() + _WAIT_NS
    )
    assert saved == receipt


def test_completed_full_result_survives_clock_expiry_after_commit(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(
        _case_test_completed_full_result_survives_clock_expiry_after_commit(runtime, monkeypatch)
    )


async def _case_test_cancellation_drains_original_admitted_commit_and_recovers_saved_receipt(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    rule = _rule()
    _publish(runtime.core_writer, genesis(), (rule,))
    definition, repository = _definition(rule), _repository(runtime)
    original = StrategyRepository._persist_pending
    entered, release = Event(), Event()

    def held(
        current: StrategyRepository,
        writer: WriterConnection,
        registration: StrategyRegistration,
        body: bytes,
        deadline_ns: int,
    ) -> None:
        entered.set()
        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        original(current, writer, registration, body, deadline_ns)

    monkeypatch.setattr(StrategyRepository, "_persist_pending", held)
    task = asyncio.create_task(
        repository.register(
            definition,
            adapt_set_id=genesis().adapt_set_id,
            parent_strategy_version_id=None,
            deadline_ns=_WAIT_NS,
        )
    )
    try:
        assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        task.cancel()
    finally:
        release.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    restored = await repository.read(
        "fixture_rule@v1.0#" + definition.content_sha256()[:8], deadline_ns=_WAIT_NS
    )
    assert restored is not None
    assert await _register(runtime, definition) == restored


def test_cancellation_drains_original_admitted_commit_and_recovers_saved_receipt(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(
        _case_test_cancellation_drains_original_admitted_commit_and_recovers_saved_receipt(
            runtime, monkeypatch
        )
    )


async def _case_test_pending_read_preserves_caller_physical_budget_and_replay_never_grants_writes(
    runtime: ExecutionStoreRuntime,
) -> None:
    rule = _rule()
    _publish(runtime.core_writer, genesis(), (rule,))
    definition = _definition(rule)
    receipt = await _register(runtime, definition)
    repository = _repository(runtime)
    checks: list[int] = []

    def transaction(writer: WriterConnection) -> None:
        with writer.transaction(), writer.read_budget(lambda: checks.append(1)):
            assert (
                repository.read_pending(
                    writer,
                    version_id=receipt.registration.strategy_version_id,
                    deadline_ns=_WAIT_NS,
                )
                == receipt
            )
            assert (
                repository.register_pending(
                    writer,
                    definition,
                    adapt_set_id=genesis().adapt_set_id,
                    parent_strategy_version_id=None,
                    deadline_ns=_WAIT_NS,
                )
                == receipt
            )
            with pytest.raises(StrategyStoreError, match="ISSUANCE_REQUIRES_RETIRED_READ_BUDGET"):
                repository.register_pending(
                    writer,
                    data.changed(definition, major=2),
                    adapt_set_id=genesis().adapt_set_id,
                    parent_strategy_version_id=None,
                    deadline_ns=_WAIT_NS,
                )
            assert writer.query("SELECT 1") == [(1,)]

    runtime.core_writer.call(transaction, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert checks


def test_pending_read_preserves_caller_physical_budget_and_replay_never_grants_writes(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_pending_read_preserves_caller_physical_budget_and_replay_never_grants_writes(
            runtime
        )
    )
