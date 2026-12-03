"""Specific original rule DATA on a real caller-owned Writer transaction, not UID authority."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn import test_adapt as data
from tests.unit.learn.runtime.test_adapt_runtime import counts, deadline, genesis, owner
from tests.unit.learn.runtime.test_rule_version_custody import _publish
from trader.store import WriterConnection, core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.learn_adapt import AdaptStoreError, LearnAdaptRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import Params, Row
    from trader.store.repos.learn_adapt import RuleVersionProvenance

__all__ = ["owner"]


def _read(
    repository: LearnAdaptRepository,
    *,
    set_id: str | None = None,
    rule_id: str | None = None,
) -> RuleVersionProvenance | None:
    def transaction(writer: WriterConnection) -> RuleVersionProvenance | None:
        with writer.transaction():
            return repository.rule_version_provenance_pending(
                writer,
                set_id=genesis().adapt_set_id if set_id is None else set_id,
                rule_id=data.version().rule_version_id if rule_id is None else rule_id,
                deadline_ns=deadline(repository.owner),
            )

    return repository.owner.call(transaction, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_provenance_names_specific_original_set_audit_after_unrelated_head(
    owner: WriterThread,
) -> None:
    manifest, rule = genesis(), data.version()
    _publish(owner, manifest, (rule,))
    unrelated = owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            "UNRELATED_RULE_PROVENANCE_TEST", {}, AuditContext("SYSTEM", "unit.unrelated")
        )
    )
    before = counts(owner)
    reference = _read(LearnAdaptRepository(owner))
    assert reference is not None
    assert reference.database_name == "core.db"
    assert reference.adapt_set_id == manifest.adapt_set_id
    assert reference.manifest_sha256 == manifest.digest()
    assert reference.rule_version_id == rule.rule_version_id
    assert reference.rule_version_json == rule.canonical_bytes()
    assert reference.rule_version_sha256 == hashlib.sha256(rule.canonical_bytes()).hexdigest()
    assert reference.audit_sequence < unrelated.sequence
    (specific,) = owner.call(
        lambda writer: writer.query(
            "SELECT s.audit_seq,a.row_hash,a.ts_utc_ns FROM learn_adapt_set AS s "
            "JOIN audit_log AS a ON a.seq=s.audit_seq WHERE s.adapt_set_id=?",
            (manifest.adapt_set_id,),
        )
    )
    assert (
        reference.audit_sequence,
        reference.audit_record_hash,
        reference.recorded_utc_ns,
    ) == specific
    assert counts(owner) == before


def test_provenance_survives_reopen_with_original_bytes_and_specific_audit(
    owner: WriterThread,
) -> None:
    _publish(owner, genesis(), (data.version(),))
    before = _read(LearnAdaptRepository(owner))
    assert before is not None
    settings, clock = owner.settings, owner.clock
    owner.close()
    reopened = WriterThread(settings, clock)
    try:
        assert _read(LearnAdaptRepository(reopened)) == before
    finally:
        reopened.close()


def test_missing_or_legacy_rule_source_remains_none(owner: WriterThread) -> None:
    repository = LearnAdaptRepository(owner)
    assert _read(repository) is None
    _publish(owner, genesis(), None)
    assert _read(repository) is None
    assert _read(repository, set_id="ads_" + "9" * 26) is None


def test_rule_absent_from_the_required_set_has_no_other_set_fallback(owner: WriterThread) -> None:
    _publish(owner, genesis(), (data.version(),))
    assert _read(LearnAdaptRepository(owner), rule_id="rv_" + "9" * 26) is None


def test_pending_read_requires_the_real_callers_transaction(owner: WriterThread) -> None:
    repository = LearnAdaptRepository(owner)
    with pytest.raises(AdaptStoreError, match="CALLER_TRANSACTION_REQUIRED"):
        owner.call(
            lambda writer: repository.rule_version_provenance_pending(
                writer,
                set_id=genesis().adapt_set_id,
                rule_id=data.version().rule_version_id,
                deadline_ns=deadline(owner),
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )


def test_pending_read_refuses_a_different_actual_writer(
    owner: WriterThread, tmp_path: Path
) -> None:
    repository = LearnAdaptRepository(owner)
    directory = tmp_path / "foreign-owned-store"
    directory.mkdir()
    foreign = WriterThread(core_database_settings(directory), owner.clock)
    try:

        def transaction(writer: WriterConnection) -> None:
            with writer.transaction():
                repository.rule_version_provenance_pending(
                    writer,
                    set_id=genesis().adapt_set_id,
                    rule_id=data.version().rule_version_id,
                    deadline_ns=deadline(owner),
                )

        with pytest.raises(AdaptStoreError, match="ADAPT_WRITER_NOT_OWNED"):
            foreign.call(transaction, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    finally:
        foreign.close()


def test_original_deadline_expires_inside_the_actual_set_read_without_renewal(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    _publish(owner, genesis(), (data.version(),))
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    original_deadline = deadline(owner)
    original = WriterConnection.query
    entered: list[str] = []

    def reaches_original_deadline(
        writer: WriterConnection, sql: str, params: Params = ()
    ) -> list[Row]:
        if sql.startswith("SELECT manifest_hash,manifest_json,rule_version_json,audit_seq"):
            entered.append(sql)
            clock.advance_ns(original_deadline - clock.monotonic_ns())
        return original(writer, sql, params)

    monkeypatch.setattr(WriterConnection, "query", reaches_original_deadline)
    repository = LearnAdaptRepository(owner)

    def transaction(writer: WriterConnection) -> None:
        with writer.transaction():
            repository.rule_version_provenance_pending(
                writer,
                set_id=genesis().adapt_set_id,
                rule_id=data.version().rule_version_id,
                deadline_ns=original_deadline,
            )

    with pytest.raises(TimeoutError, match="ADAPT_ORIGINAL_DEADLINE_ENDED"):
        owner.call(transaction, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert entered
    assert clock.monotonic_ns() == original_deadline


def test_caller_read_budget_is_preserved_for_the_same_transaction(owner: WriterThread) -> None:
    _publish(owner, genesis(), (data.version(),))
    repository = LearnAdaptRepository(owner)
    original_deadline = deadline(owner)
    checks: list[int] = []

    def check() -> None:
        moment = owner.clock.monotonic_ns()
        checks.append(moment)
        if moment >= original_deadline:
            raise TimeoutError("original caller lease ended")

    def transaction(writer: WriterConnection) -> RuleVersionProvenance | None:
        with writer.transaction(), writer.read_budget(check):
            result = repository.rule_version_provenance_pending(
                writer,
                set_id=genesis().adapt_set_id,
                rule_id=data.version().rule_version_id,
                deadline_ns=original_deadline,
            )
            # The original lease continues to serve the caller's next read.
            writer.query("SELECT 1")
            return result

    assert owner.call(transaction, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) is not None
    assert checks
