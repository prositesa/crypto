"""Lean native prefix/cost controls for R10; proposed and unrun on Windows.

The counters count completed original fsync calls. Their expected counts are
hypotheses until Linux execution; no clock, durability or provider hook is faked.
"""

from __future__ import annotations

import asyncio
import fcntl
import os
import stat
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.test_account_properties import account_owners
from tests.unit.brain.test_admin import owners
from tests.unit.brain.test_admin_accounts import activate, add, applied
from tests.unit.brain.test_budget import P
from tests.unit.config.support import valid_bootstrap
from trader.agent.brain import journal as journal_module
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.providers_state import provider_state_digest
from trader.config.keys import default_registry
from trader.config.settings import build_settings
from trader.sys.service import brain_admin as admin
from trader_domain.brain_records import (
    AdminVerb,
    BrainAdminRecord,
    BrainAdminRecordV2,
    DayAnchorRecord,
    ProviderBookState,
    ProviderStateRecord,
    SwitchReason,
)

if TYPE_CHECKING:
    from pathlib import Path

    from trader.config.registry import Registry
    from trader_domain.clock import Clock

_EXAMPLES = 2
PrefixFacts = tuple[tuple[str, ...], str, str]
Node = tuple[int, int]


def _assert_native_prefix(journal: journal_module.BrainJournal, clock: Clock) -> PrefixFacts:
    entries = journal.replay()
    assert len(entries) == 8
    assert sum(isinstance(entry.record, DayAnchorRecord) for entry in entries) == 1
    human = [
        (entry.record_hash, entry.record)
        for entry in entries
        if isinstance(entry.record, (BrainAdminRecord, BrainAdminRecordV2))
    ]
    assert [record.verb for _record_hash, record in human] == [
        AdminVerb.ACCOUNT_ADD,
        AdminVerb.ACCOUNT_ADD,
        AdminVerb.ACCOUNT_ADD,
        AdminVerb.ACCOUNT_ACTIVATE,
    ]
    for _record_hash, record in human:
        assert record.actor == "HUMAN"
    book = AccountBook.of(journal)
    order = {entry.record_hash: index for index, entry in enumerate(entries)}
    accounts = tuple(
        row.account_id for row in sorted(book.accounts(P), key=lambda row: order[row.added_hash])
    )
    assert len(accounts) == 3
    assert tuple(record.account_id for _record_hash, record in human[:3]) == accounts
    states = [entry.record for entry in entries if isinstance(entry.record, ProviderStateRecord)]
    assert tuple(row.account_id for row in states) == accounts
    assert all(row.state is ProviderBookState.NEW for row in states)
    history = book.activations(P)
    assert len(history) == 1
    first = history[0]
    assert (first.account_id, first.record_hash, first.generation) == (
        accounts[0],
        human[-1][0],
        1,
    )
    assert first.reason is SwitchReason.OTHER
    assert first.recorded_utc_ns == first.effective_utc_ns == clock.now_utc_ns()
    assert book.current(P, clock.now_utc_ns()) == first
    assert book.waiting(P, clock.now_utc_ns()) is None
    return accounts, first.record_hash, journal.tip


def _assert_closed_private_owners(
    directory: Path, journal: journal_module.BrainJournal, files: admin.SettingsFile
) -> frozenset[Node]:
    with pytest.raises(journal_module.JournalBrokenError):
        journal.replay()
    with pytest.raises(admin.SettingsRefusedError):
        files.check()
    nodes = set()
    for path in (directory, directory / "journal"):
        info = path.lstat()
        assert stat.S_ISDIR(info.st_mode)
        assert stat.S_IMODE(info.st_mode) == 0o700
        assert info.st_uid == os.geteuid()
        nodes.add((info.st_dev, info.st_ino))
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            # A real exclusion refusal propagates; it is never treated as absence.
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(fd)
    daily = tuple((directory / "journal").glob("brain-*.jsonl"))
    assert len(daily) == 1
    for path in daily:
        info = path.lstat()
        assert stat.S_ISREG(info.st_mode)
        assert stat.S_IMODE(info.st_mode) == 0o600
        assert info.st_uid == os.geteuid()
        assert info.st_nlink == 1
        nodes.add((info.st_dev, info.st_ino))
    with pytest.raises(FileNotFoundError):
        (directory / "settings.json").lstat()
    return frozenset(nodes)


def _closed_prefix(
    directory: Path,
    registry: Registry,
    *,
    bootstrap: bool,
    journal_seed: Path | None = None,
    original_default: bool = False,
) -> tuple[PrefixFacts, frozenset[Node]]:
    directory.mkdir(mode=0o700)
    # The first fresh case directly exercises untouched original owners;
    # the second exercises account_owners with explicit None. Both are real.
    manager = (
        owners(directory, build_settings(valid_bootstrap(), registry=registry))
        if original_default
        else account_owners(directory, registry, journal_seed=journal_seed)
    )
    with manager as (_base, clock, journal, runtime, files, controller):
        try:
            declared: tuple[tuple[str, ...], str] | None = None
            if bootstrap:
                accounts = tuple(add(controller) for _ in range(3))
                authorized = applied(activate(controller, accounts[0]))
                declared = accounts, authorized.journal_hash
            facts = _assert_native_prefix(journal, clock)
            if declared is not None:
                assert facts[:2] == declared
            files.check()
        finally:
            asyncio.run(runtime.close())
    return facts, _assert_closed_private_owners(directory, journal, files)


class _BodyError(RuntimeError):
    """Ordinary body failure after real native owners and other-path recovery."""


def _other_path_and_exception_restore(directory: Path, registry: Registry, seed: Path) -> None:
    directory.mkdir(mode=0o700)
    with pytest.raises(_BodyError):
        with account_owners(directory, registry, journal_seed=seed) as (
            _base,
            clock,
            journal,
            runtime,
            files,
            _controller,
        ):
            try:
                _assert_native_prefix(journal, clock)
                other = directory / "other"
                other.mkdir(mode=0o700)
                with journal_module.BrainJournal.open(
                    other, clock, state_digest=provider_state_digest
                ) as untouched:
                    assert untouched.replay() == ()
                raise _BodyError
            finally:
                asyncio.run(runtime.close())
    _assert_closed_private_owners(directory, journal, files)
    # A native other-path open after the failed helper exercises restored dispatch.
    after = directory / "after"
    after.mkdir(mode=0o700)
    with journal_module.BrainJournal.open(
        after, clock, state_digest=provider_state_digest
    ) as restored:
        assert restored.replay() == ()
    with pytest.raises(journal_module.JournalBrokenError):
        restored.replay()


def _sync_kind(fd: int) -> str:
    info = os.fstat(fd)
    assert stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)
    return "file" if stat.S_ISREG(info.st_mode) else "dir"


@pytest.mark.parametrize(
    "seeded", [False, True], ids=("fresh-default-none", "closed-seed-recovery")
)
def test_native_bootstrap_durability_and_recovery_cost(tmp_path: Path, seeded: bool) -> None:
    registry = default_registry()
    counts = {"journal_file": 0, "journal_dir": 0, "admin_file": 0, "admin_dir": 0}
    native_journal_sync = journal_module._sync
    native_admin_sync = admin._sync

    def journal_sync(fd: int) -> None:
        native_journal_sync(fd)
        counts["journal_" + _sync_kind(fd)] += 1

    def admin_sync(fd: int) -> None:
        native_admin_sync(fd)
        counts["admin_" + _sync_kind(fd)] += 1

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(journal_module, "_sync", journal_sync)
        patch.setattr(admin, "_sync", admin_sync)
        identities: set[Node] = set()
        expected: PrefixFacts | None = None
        seed: Path | None = None
        if seeded:
            seed_directory = tmp_path / "seed"
            expected, identities_seed = _closed_prefix(seed_directory, registry, bootstrap=True)
            identities.update(identities_seed)
            seed = seed_directory / "journal"
        for index in range(_EXAMPLES):
            facts, current = _closed_prefix(
                tmp_path / str(index),
                registry,
                bootstrap=not seeded,
                journal_seed=seed,
                original_default=not seeded and index == 0,
            )
            assert not identities.intersection(current)
            identities.update(current)
            if expected is None:
                expected = facts
            else:
                assert facts == expected
        # These source-derived expectations are tested only by a future Linux run.
        assert counts == (
            {
                "journal_file": 8 + _EXAMPLES,
                "journal_dir": 2 + _EXAMPLES,
                "admin_file": 0,
                "admin_dir": 1 + _EXAMPLES,
            }
            if seeded
            else {
                "journal_file": 8 * _EXAMPLES,
                "journal_dir": 2 * _EXAMPLES,
                "admin_file": 0,
                "admin_dir": _EXAMPLES,
            }
        )
        assert sum(counts.values()) == (11 + 3 * _EXAMPLES if seeded else 11 * _EXAMPLES)
    # Dispatch/exception probes are outside the measured fsync subject phase.
    if seeded:
        assert seed is not None
        _other_path_and_exception_restore(tmp_path / "body-error", registry, seed)
