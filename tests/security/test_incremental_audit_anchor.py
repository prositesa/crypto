"""FN21 real Anchor modes retain the original chain, checkpoint and external-history checks.

Only the verification selector changes. The checked-row observer calls the
original validator on every real row; it creates no checkpoint or audit proof.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.admin.audit.anchor import Anchor
from trader.admin.audit.audit import Audit, AuditContext, AuditHead, AuditIntegrityError
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock(1)


@pytest.fixture
def owner(tmp_path: Path, clock: ManualClock) -> Iterator[WriterThread]:
    directory = tmp_path / "core"
    directory.mkdir(mode=0o700)
    writer = WriterThread(
        core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        yield writer
    finally:
        writer.close()


@pytest.fixture
def anchor_directory(tmp_path: Path) -> Path:
    directory = tmp_path / "anchors"
    directory.mkdir(mode=0o700)
    return directory


def append(owner: WriterThread, action: str) -> AuditHead:
    return owner.call(
        lambda writer: Audit(writer, owner.clock).append(
            action, {"observed": action}, AuditContext("SYSTEM", "test.incremental_anchor")
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def verify_checkpoint(owner: WriterThread) -> AuditHead:
    return owner.call(
        lambda writer: Audit(writer, owner.clock).verify(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def observe_checked_rows(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    original = AuditLog._checked_row
    checked: list[int] = []

    def observe(audit: AuditLog, previous: AuditHead, values: tuple[object, ...]) -> AuditHead:
        result = original(audit, previous, values)
        checked.append(result.sequence)
        return result

    monkeypatch.setattr(AuditLog, "_checked_row", observe)
    return checked


def test_default_anchor_save_still_verifies_the_whole_real_chain(
    owner: WriterThread, anchor_directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for action in ("ONE", "TWO", "THREE"):
        append(owner, action)
    assert verify_checkpoint(owner).sequence == 3
    expected = append(owner, "FOUR")
    checked = observe_checked_rows(monkeypatch)
    receipt = Anchor(owner, anchor_directory).save()
    assert checked == [1, 2, 3, 4]
    assert (receipt.sequence, receipt.row_hash) == (expected.sequence, expected.row_hash)
    assert owner.call(
        lambda writer: writer.query("SELECT anchored_seq,anchored_hash FROM audit_anchor"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    ) == [(expected.sequence, expected.row_hash)]


def test_incremental_anchor_uses_only_the_original_actual_verified_checkpoint(
    owner: WriterThread, anchor_directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for action in ("ONE", "TWO", "THREE"):
        append(owner, action)
    assert verify_checkpoint(owner).sequence == 3
    expected = append(owner, "FOUR")
    checked = observe_checked_rows(monkeypatch)
    receipt = Anchor(owner, anchor_directory).save(full=False)
    assert checked == [4]
    assert (receipt.sequence, receipt.row_hash) == (expected.sequence, expected.row_hash)
    assert owner.call(
        lambda writer: writer.query("SELECT anchored_seq,anchored_hash FROM audit_anchor"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    ) == [(expected.sequence, expected.row_hash)]


def test_incremental_without_a_nonempty_verified_checkpoint_falls_back_to_full(
    owner: WriterThread, anchor_directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    append(owner, "ONE")
    expected = append(owner, "TWO")
    checked = observe_checked_rows(monkeypatch)
    receipt = Anchor(owner, anchor_directory).save(full=False)
    assert checked == [1, 2]
    assert (receipt.sequence, receipt.row_hash) == (expected.sequence, expected.row_hash)


def test_incremental_work_bound_rejects_the_original_full_verifier_as_a_causal_mutant(
    owner: WriterThread, anchor_directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    append(owner, "ONE")
    assert verify_checkpoint(owner).sequence == 1
    expected = append(owner, "TWO")
    checked = observe_checked_rows(monkeypatch)
    # This mutant still verifies real Store bytes with the unchanged algorithm.
    # The work-bound oracle must catch its unnecessary replay of the old prefix.
    monkeypatch.setattr(Audit, "verify_new", Audit.verify)
    receipt = Anchor(owner, anchor_directory).save(full=False)
    assert receipt.row_hash == expected.row_hash
    assert checked == [1, 2]
    with pytest.raises(AssertionError):
        assert checked == [2]


def test_incremental_keeps_the_original_external_anchor_changed_history_refusal(
    tmp_path: Path, clock: ManualClock, anchor_directory: Path
) -> None:
    first_directory, second_directory = tmp_path / "first", tmp_path / "second"
    first_directory.mkdir(mode=0o700)
    second_directory.mkdir(mode=0o700)
    first = WriterThread(
        core_database_settings(first_directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        append(first, "FIRST_HISTORY")
        first_head = verify_checkpoint(first)
        receipt = Anchor(first, anchor_directory).save(full=False)
        assert (receipt.sequence, receipt.row_hash) == (first_head.sequence, first_head.row_hash)
    finally:
        first.close()
    path = anchor_directory / "core.db.audit-anchor.jsonl"
    anchored = path.read_bytes()
    second = WriterThread(
        core_database_settings(second_directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        append(second, "SECOND_HISTORY")
        second_head = verify_checkpoint(second)
        assert second_head.sequence == first_head.sequence
        assert second_head.row_hash != first_head.row_hash
        with pytest.raises(AuditIntegrityError, match=r"^ANCHOR_DATABASE_HISTORY_CHANGED$"):
            Anchor(second, anchor_directory).save(full=False)
        assert second.call(
            lambda writer: writer.query("SELECT COUNT(*) FROM audit_anchor"),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(0,)]
        assert verify_checkpoint(second) == second_head
    finally:
        second.close()
    assert path.read_bytes() == anchored


@pytest.mark.parametrize("mode", [0, 1, None, "false"])
def test_anchor_mode_requires_a_native_bool_before_any_anchor_io(
    owner: WriterThread, anchor_directory: Path, mode: object
) -> None:
    expected = append(owner, "ONE")
    with pytest.raises(AuditIntegrityError, match=r"^ANCHOR_VERIFY_MODE_REFUSED$"):
        Anchor(owner, anchor_directory).save(full=mode)  # type: ignore[arg-type]
    assert tuple(anchor_directory.iterdir()) == ()
    assert (
        owner.call(
            lambda writer: Audit(writer, owner.clock).head(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        == expected
    )
    assert owner.call(
        lambda writer: writer.query("SELECT COUNT(*) FROM audit_anchor"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    ) == [(0,)]
