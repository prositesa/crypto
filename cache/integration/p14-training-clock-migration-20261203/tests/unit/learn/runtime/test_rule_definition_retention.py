"""Actual DATA-only definition FULLs, original receipts and recovery; no native activation claim."""

from __future__ import annotations

import asyncio
import hashlib
import sqlite3
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn import test_adapt as data
from tests.unit.learn.runtime.test_adapt_runtime import counts, deadline, genesis, owner
from tests.unit.learn.runtime.test_rule_version_custody import _child, _child_set
from trader.store import WriterConnection, core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.learn_adapt import AdaptStoreError, LearnAdaptRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import Params, Row, WriteResult
    from trader.store.repos.learn_adapt import RuleDefinitionReceipt, RuleVersionProvenance
    from trader_domain.learn_adapt import AdaptationSet, RuleVersion

__all__ = ["owner"]
SOURCE_REF = "original-lab-registration"
SOURCE = canonical_bytes({"registered_batch": "lab-batch-1", "recipe_ref": "recipe-original"})


def retain(
    repository: LearnAdaptRepository,
    *,
    manifest: AdaptationSet | None = None,
    rules: tuple[RuleVersion, ...] | None = None,
    source_ref: str = SOURCE_REF,
    source_json: bytes = SOURCE,
    deadline_ns: int | None = None,
) -> RuleDefinitionReceipt:
    return asyncio.run(
        repository.retain_definition_set(
            genesis() if manifest is None else manifest,
            (data.version(),) if rules is None else rules,
            source_ref=source_ref,
            source_json=source_json,
            deadline_ns=deadline(repository.owner) if deadline_ns is None else deadline_ns,
        )
    )


def test_retained_originals_share_full_and_existing_readers_without_an_active_pointer(
    owner: WriterThread,
) -> None:
    repository, manifest, rule = LearnAdaptRepository(owner), genesis(), data.version()
    receipt = retain(repository)
    assert counts(owner) == (1, 0, 0, 1)
    assert receipt.adapt_set_id == manifest.adapt_set_id
    assert receipt.manifest_sha256 == manifest.digest()
    assert receipt.source_ref == SOURCE_REF
    assert receipt.source_sha256 == hashlib.sha256(SOURCE).hexdigest()
    assert (
        receipt.rule_versions_sha256
        == hashlib.sha256(canonical_bytes([loads_strict(rule.canonical_bytes())])).hexdigest()
    )
    assert asyncio.run(repository.read_set(manifest.adapt_set_id, deadline_ns=deadline(owner))) == (
        manifest,
        (rule,),
    )
    assert (
        asyncio.run(
            repository.stored_rule_version(rule.rule_version_id, deadline_ns=deadline(owner))
        )
        == rule
    )
    inactive = asyncio.run(repository.capture(deadline_ns=deadline(owner)))
    assert inactive.manifest is None
    assert (inactive.config_version, inactive.event_sequence) == (0, 0)

    def original(writer: WriterConnection) -> RuleVersionProvenance | None:
        assert writer.query("PRAGMA synchronous") == [(2,)]
        assert writer.query("SELECT audit_seq FROM learn_adapt_set") == [(receipt.audit_sequence,)]
        assert writer.query("SELECT audit_seq FROM event_outbox") == [(receipt.audit_sequence,)]
        assert writer.query("SELECT kind FROM event_outbox") == [("RULE_DEFINITIONS_RETAINED",)]
        payload = AuditLog(writer, owner.clock).payload(receipt.audit_sequence)
        assert payload["source_ref"] == SOURCE_REF
        assert canonical_bytes(payload["original_source"]) == SOURCE
        assert canonical_bytes(payload["adaptation_set"]) == manifest.canonical_bytes()
        with writer.transaction():
            return repository.rule_version_provenance_pending(
                writer,
                set_id=manifest.adapt_set_id,
                rule_id=rule.rule_version_id,
                deadline_ns=deadline(owner),
            )

    provenance = owner.call(original, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert provenance is not None
    assert provenance.rule_version_json == rule.canonical_bytes()
    assert provenance.audit_sequence == receipt.audit_sequence
    assert provenance.audit_record_hash == receipt.audit_record_hash
    assert provenance.recorded_utc_ns == receipt.recorded_utc_ns


def test_same_original_request_returns_specific_receipt_after_unrelated_audits_and_expiry(
    owner: WriterThread,
) -> None:
    repository = LearnAdaptRepository(owner)
    horizon = deadline(owner)
    receipt = retain(repository, deadline_ns=horizon)
    unrelated = owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            "UNRELATED_DEFINITION_TEST", {}, AuditContext("SYSTEM", "unit.unrelated")
        )
    )
    before = counts(owner)
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(horizon - clock.monotonic_ns())
    assert retain(repository, deadline_ns=horizon) == receipt
    assert counts(owner) == before
    assert receipt.audit_sequence < unrelated.sequence


@pytest.mark.parametrize("changed", ["source-ref", "source-json", "manifest", "rule"])
def test_an_existing_set_cannot_be_rebound_to_a_different_retention_request(
    owner: WriterThread, changed: str
) -> None:
    repository = LearnAdaptRepository(owner)
    receipt = retain(repository)
    before = counts(owner)
    manifest, rule, source_ref, source_json = genesis(), data.version(), SOURCE_REF, SOURCE
    if changed == "source-ref":
        source_ref = "a-different-original-registration"
    elif changed == "source-json":
        source_json = canonical_bytes({"registered_batch": "lab-batch-2"})
    elif changed == "manifest":
        manifest = data.changed(manifest, routing_ref="different-original-routing")
    else:
        rule = data.changed(rule, objective_ref="different-original-objective")
    with pytest.raises(AdaptStoreError, match="CONFLICT"):
        retain(
            repository,
            manifest=manifest,
            rules=(rule,),
            source_ref=source_ref,
            source_json=source_json,
        )
    assert counts(owner) == before
    assert retain(repository) == receipt


def test_global_rule_identity_and_parent_closure_reuse_original_custody(
    owner: WriterThread,
) -> None:
    repository, base, first = LearnAdaptRepository(owner), data.version(), genesis()
    retain(repository)
    before = counts(owner)
    later = data.changed(first, adapt_set_id="ads_" + "1" * 26, parent_ads_id=first.adapt_set_id)
    with pytest.raises(AdaptStoreError, match="OTHER_BYTES"):
        retain(repository, manifest=later, rules=(data.changed(base, setup_ref="different-setup"),))
    child = _child(base)
    with pytest.raises(AdaptStoreError, match="PARENT_UNAVAILABLE"):
        retain(repository, manifest=_child_set(first, child), rules=(child,))
    assert counts(owner) == before


def test_pending_retention_and_registrar_read_use_the_same_original_full(
    owner: WriterThread,
) -> None:
    repository, manifest, rule = LearnAdaptRepository(owner), genesis(), data.version()

    def write(writer: WriterConnection) -> RuleDefinitionReceipt:
        with writer.transaction():
            receipt = repository.retain_definition_set_pending(
                writer,
                manifest,
                (rule,),
                source_ref=SOURCE_REF,
                source_json=SOURCE,
                deadline_ns=deadline(owner),
            )
            source = repository.rule_version_provenance_pending(
                writer,
                set_id=manifest.adapt_set_id,
                rule_id=rule.rule_version_id,
                deadline_ns=deadline(owner),
            )
            assert source is not None
            assert source.audit_sequence == receipt.audit_sequence
            return receipt

    receipt = owner.call(write, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert retain(repository) == receipt
    assert counts(owner) == (1, 0, 0, 1)


def test_pending_retention_is_rolled_back_with_its_callers_full(owner: WriterThread) -> None:
    repository = LearnAdaptRepository(owner)

    def write(writer: WriterConnection) -> None:
        with writer.transaction():
            repository.retain_definition_set_pending(
                writer,
                genesis(),
                (data.version(),),
                source_ref=SOURCE_REF,
                source_json=SOURCE,
                deadline_ns=deadline(owner),
            )
            raise RuntimeError("original caller aborts")

    with pytest.raises(RuntimeError, match="original caller aborts"):
        owner.call(write, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert counts(owner) == (0, 0, 0, 0)
    assert retain(repository).audit_sequence > 0


def test_pending_write_requires_actual_owner_and_callers_transaction(
    owner: WriterThread, tmp_path: Path
) -> None:
    repository = LearnAdaptRepository(owner)

    def pending(writer: WriterConnection) -> RuleDefinitionReceipt:
        return repository.retain_definition_set_pending(
            writer,
            genesis(),
            (data.version(),),
            source_ref=SOURCE_REF,
            source_json=SOURCE,
            deadline_ns=deadline(owner),
        )

    with pytest.raises(AdaptStoreError, match="CALLER_TRANSACTION_REQUIRED"):
        owner.call(pending, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    foreign_home = tmp_path / "foreign-core"
    foreign_home.mkdir()
    foreign = WriterThread(core_database_settings(foreign_home), owner.clock)
    try:
        with pytest.raises(AdaptStoreError, match="WRITER_NOT_OWNED"):
            foreign.call(pending, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    finally:
        foreign.close()
    assert counts(owner) == (0, 0, 0, 0)


def test_sqlite_outbox_failure_leaves_no_half_definition_or_audit(owner: WriterThread) -> None:
    repository = LearnAdaptRepository(owner)
    owner.call(
        lambda writer: writer.execute(
            "CREATE TRIGGER refuse_definition_test BEFORE INSERT ON event_outbox "
            "WHEN NEW.kind='RULE_DEFINITIONS_RETAINED' BEGIN "
            "SELECT RAISE(ABORT,'controlled outbox failure'); END;"
        )
    )
    before = owner.call(lambda writer: AuditLog(writer, owner.clock).head())
    with pytest.raises(sqlite3.IntegrityError, match="controlled outbox failure"):
        retain(repository)
    assert counts(owner) == (0, 0, 0, 0)
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).head()) == before
    owner.call(lambda writer: writer.execute("DROP TRIGGER refuse_definition_test"))
    assert retain(repository).audit_sequence > 0


def test_reopen_and_raw_utc_backstep_preserve_the_original_receipt(owner: WriterThread) -> None:
    repository = LearnAdaptRepository(owner)
    receipt = retain(repository)
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.step_utc_ns(-1)
    base = data.version()
    later = data.changed(genesis(), adapt_set_id="ads_" + "1" * 26)
    second = retain(repository, manifest=later, rules=(base,))
    assert second.audit_sequence > receipt.audit_sequence
    assert second.recorded_utc_ns == receipt.recorded_utc_ns - 1
    settings = owner.settings
    owner.close()
    reopened = WriterThread(settings, clock)
    try:
        assert retain(LearnAdaptRepository(reopened)) == receipt
        assert counts(reopened) == (2, 0, 0, 2)
    finally:
        reopened.close()


def test_new_work_cannot_renew_an_expired_original_horizon(owner: WriterThread) -> None:
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        retain(LearnAdaptRepository(owner), deadline_ns=owner.clock.monotonic_ns())
    assert counts(owner) == (0, 0, 0, 0)


def test_original_deadline_bounds_the_actual_immutable_rule_read(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    original_query, clock = WriterConnection.query, owner.clock
    assert isinstance(clock, ManualClock)
    horizon, entered = deadline(owner), []

    def reaching_original_deadline(
        writer: WriterConnection, sql: str, params: Params = ()
    ) -> list[Row]:
        if sql.startswith("SELECT DISTINCT s.adapt_set_id"):
            entered.append(sql)
            clock.advance_ns(horizon - clock.monotonic_ns())
        return original_query(writer, sql, params)

    monkeypatch.setattr(WriterConnection, "query", reaching_original_deadline)
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        retain(LearnAdaptRepository(owner), deadline_ns=horizon)
    assert entered
    assert clock.monotonic_ns() == horizon
    assert counts(owner) == (0, 0, 0, 0)


@pytest.mark.parametrize("entrypoint", ["async", "caller-full"])
@pytest.mark.parametrize("boundary", ["outbox-insert", "final-metadata-select"])
def test_new_definition_full_aborts_when_original_horizon_ends_after_successful_sql(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
    entrypoint: str,
    boundary: str,
) -> None:
    repository, base, first = LearnAdaptRepository(owner), data.version(), genesis()
    prior = retain(repository)
    before_counts = counts(owner)
    before_head = owner.call(lambda writer: AuditLog(writer, owner.clock).head())
    child = _child(base)
    later = _child_set(first, child)
    original_execute, original_query = WriterConnection.execute, WriterConnection.query
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    horizon = deadline(owner)
    succeeded: list[str] = []

    def late_outbox(writer: WriterConnection, sql: str, params: Params = ()) -> WriteResult:
        result = original_execute(writer, sql, params)
        if boundary == "outbox-insert" and sql.startswith("INSERT INTO event_outbox"):
            assert writer.transaction_active
            assert result.rowcount == 1
            succeeded.append(boundary)
            clock.advance_ns(horizon - clock.monotonic_ns())
        return result

    def late_metadata(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        result = original_query(writer, sql, params)
        if (
            boundary == "final-metadata-select"
            and sql == "SELECT ts_utc_ns FROM audit_log WHERE seq=?"
            and isinstance(params, tuple)
            and params
            and isinstance(params[0], int)
            and params[0] > prior.audit_sequence
        ):
            assert writer.transaction_active
            assert len(result) == 1
            assert type(result[0][0]) is int
            succeeded.append(boundary)
            clock.advance_ns(horizon - clock.monotonic_ns())
        return result

    def caller_full(writer: WriterConnection) -> RuleDefinitionReceipt:
        with writer.transaction():
            return repository.retain_definition_set_pending(
                writer,
                later,
                (base, child),
                source_ref="original-lab-registration-child",
                source_json=SOURCE,
                deadline_ns=horizon,
            )

    def attempt() -> RuleDefinitionReceipt:
        if entrypoint == "async":
            return retain(
                repository,
                manifest=later,
                rules=(base, child),
                source_ref="original-lab-registration-child",
                deadline_ns=horizon,
            )
        return owner.call(caller_full, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

    with monkeypatch.context() as patch:
        patch.setattr(WriterConnection, "execute", late_outbox)
        patch.setattr(WriterConnection, "query", late_metadata)
        with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
            attempt()
    assert succeeded == [boundary]
    assert clock.monotonic_ns() == horizon
    assert counts(owner) == before_counts == (1, 0, 0, 1)
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).head()) == before_head
    assert retain(repository, deadline_ns=horizon) == prior
    assert asyncio.run(repository.read_set(later.adapt_set_id, deadline_ns=deadline(owner))) is None
    assert asyncio.run(repository.read_set(first.adapt_set_id, deadline_ns=deadline(owner))) == (
        first,
        (base,),
    )


@pytest.mark.parametrize("sqlite_failure", [False, True])
def test_cancellation_settles_the_actual_full_and_replay_recovers_its_receipt(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, sqlite_failure: bool
) -> None:
    original_execute = WriterConnection.execute
    entered, release = Event(), Event()

    def hold_original_outbox(
        writer: WriterConnection, sql: str, params: Params = ()
    ) -> WriteResult:
        if sql.startswith("INSERT INTO event_outbox"):
            entered.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        return original_execute(writer, sql, params)

    if sqlite_failure:
        owner.call(
            lambda writer: writer.execute(
                "CREATE TRIGGER refuse_cancelled_definition_test BEFORE INSERT ON event_outbox "
                "WHEN NEW.kind='RULE_DEFINITIONS_RETAINED' BEGIN "
                "SELECT RAISE(ABORT,'controlled cancelled outbox failure'); END;"
            )
        )
    monkeypatch.setattr(WriterConnection, "execute", hold_original_outbox)
    repository = LearnAdaptRepository(owner)
    horizon = deadline(owner)

    async def run() -> None:
        task = asyncio.create_task(
            repository.retain_definition_set(
                genesis(),
                (data.version(),),
                source_ref=SOURCE_REF,
                source_json=SOURCE,
                deadline_ns=horizon,
            )
        )
        try:
            assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            task.cancel()
        finally:
            release.set()
        if sqlite_failure:
            with pytest.raises(BaseExceptionGroup) as caught:
                await task
            assert any(
                isinstance(error, asyncio.CancelledError) for error in caught.value.exceptions
            )
            assert any(
                isinstance(error, sqlite3.IntegrityError) for error in caught.value.exceptions
            )
        else:
            with pytest.raises(asyncio.CancelledError):
                await task

    asyncio.run(run())
    if sqlite_failure:
        assert counts(owner) == (0, 0, 0, 0)
        owner.call(lambda writer: writer.execute("DROP TRIGGER refuse_cancelled_definition_test"))
    else:
        assert counts(owner) == (1, 0, 0, 1)
    receipt = retain(repository, deadline_ns=horizon)
    assert receipt.adapt_set_id == genesis().adapt_set_id
    assert counts(owner) == (1, 0, 0, 1)
