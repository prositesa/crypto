"""Native files/Store/kernel boot under tester UID; business Clock/consent DATA.

No native Core1001, privileged mount authenticity, approved LIVE or target proof.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row
from tests.unit.control.support import clock, consent, package
from tests.unit.service.test_app import settings_at
from trader.config.keys import PHASE_5_JOURNAL_KEYS
from trader.config.settings import build_settings
from trader.execution.ejournal import MIB, EmergencyJournal
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import safety_runtime as safety
from trader.sys.service.control_fallback import ControlFallback
from trader.sys.service.safety_runtime import SafetyRuntime
from trader_domain.exec_journal import SinkFailureError

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader.config.settings import Settings


type Inputs = tuple[Settings, ExecutionStoreRuntime, Path]


@pytest.fixture
def inputs(tmp_path: Path) -> Iterator[Inputs]:
    settings = settings_at(tmp_path)
    budget = settings.values["exec.journal.db_timeout_ms"]
    assert type(budget) is int
    assert budget == 500
    journal_key = next(k for k in PHASE_5_JOURNAL_KEYS if k.name == "exec.journal.db_timeout_ms")
    settings = build_settings(
        settings.bootstrap, (row(journal_key, str(FUNCTIONAL_JOURNAL_WAIT_MS)),)
    )
    store = ExecutionStoreRuntime(clock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    store.open_writer(
        core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
    )
    directory = tmp_path / "owned-emergency-DATA"
    directory.mkdir(mode=0o700)
    try:
        yield settings, store, directory
    finally:
        store.close()


def inventory(directory: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in directory.iterdir()}


def test_config_derived_native_capacity_spares_boot_and_no_automatic_live(inputs: Inputs) -> None:
    settings, store, directory = inputs
    writer = store.core_writer
    owner = SafetyRuntime.provision_fresh(settings, store, directory)
    try:
        ej = owner.emergency
        assert type(ej) is EmergencyJournal
        assert ej.clock is store.clock
        assert ej is owner.emergency
        assert (
            owner.boot_id
            == Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8").strip()
        )
        prealloc = settings.values["exec.ejournal.prealloc_mb"]
        spares = settings.values["exec.ejournal.spare_files"]
        assert type(prealloc) is int
        assert type(spares) is int
        assert ej.capacity == prealloc * MIB == 16 * MIB
        assert ej.spare_files == spares == 1
        assert (directory / (owner.boot_id + ".ejl")).stat().st_size == 16 * MIB
        assert (directory / ".spare-0.ejl").stat().st_size == 16 * MIB
        assert not owner.control.authority.live_authorized
    finally:
        owner.close()
    assert store.core_writer is writer
    reopened = SafetyRuntime.open_existing(settings, store, directory)
    try:
        assert not reopened.control.authority.live_authorized
    finally:
        reopened.close()


def test_end_fallback_ej_order_and_borrowed_store_survives(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, store, directory = inputs
    owner = SafetyRuntime.provision_fresh(settings, store, directory)
    ej, state = owner.emergency, owner.control.authority
    built = package()
    state.go_live(consent=consent(built), package=built, actor="HUMAN")
    real_close = ControlFallback.close
    events: list[tuple[bool, int]] = []

    def observe_close(fallback: ControlFallback) -> None:
        events.append((state.live_authorized, os.fstat(ej._file).st_size))
        real_close(fallback)

    monkeypatch.setattr(ControlFallback, "close", observe_close)
    before = inventory(directory)
    owner.close()
    owner.close()
    assert events == [(False, 16 * MIB)]
    assert not state.live_authorized
    assert state.lva is None
    assert inventory(directory) == before
    assert store.core_writer.clock is store.clock
    monkeypatch.setattr(ControlFallback, "close", real_close)
    reopened = SafetyRuntime.open_existing(settings, store, directory)
    reopened.close()  # Genuine flock acquisition proves owned EJ/fallback locks released.
    with pytest.raises(SinkFailureError):
        _ = owner.emergency


def test_open_existing_and_explicit_fresh_never_heal_missing_or_old_state(inputs: Inputs) -> None:
    settings, store, directory = inputs
    with pytest.raises(FileNotFoundError):
        SafetyRuntime.open_existing(settings, store, directory)
    assert list(directory.iterdir()) == []
    owner = SafetyRuntime.provision_fresh(settings, store, directory)
    owner.close()
    before = inventory(directory)
    with pytest.raises(SinkFailureError):
        SafetyRuntime.provision_fresh(settings, store, directory)
    assert inventory(directory) == before


@pytest.mark.parametrize("damage", ["head", "spare-missing", "hardlink", "directory-mode"])
def test_refused_partial_constructor_preserves_files_and_releases_native_owners(
    inputs: Inputs, damage: str
) -> None:
    settings, store, directory = inputs
    owner = SafetyRuntime.provision_fresh(settings, store, directory)
    boot = owner.boot_id
    owner.close()
    if damage == "head":
        (directory / ".control-notes.head").write_bytes(b"!")
    elif damage == "spare-missing":
        (directory / ".spare-0.ejl").unlink()
    elif damage == "hardlink":
        os.link(directory / "control-notes.ejc", directory / "foreign-alias")
    else:
        directory.chmod(0o755)
    before = inventory(directory)
    with pytest.raises((SinkFailureError, OSError)):
        SafetyRuntime.open_existing(settings, store, directory)
    assert inventory(directory) == before
    if damage == "head":
        # EJ itself remains valid; only the corrupt control companion is held.
        ej = EmergencyJournal(
            directory, boot, store.clock, owner_uid=os.geteuid(), prealloc_mb=16, spare_files=1
        )
        ej.close()
    assert store.core_writer.clock is store.clock


def test_store_budget_mismatch_refuses_before_owned_files(inputs: Inputs) -> None:
    settings, store, directory = inputs
    original_budget = store.journal_timeout_ms
    store.journal_timeout_ms = 501  # Invalid DATA binding, never adopted as a new wait.
    try:
        with pytest.raises(ValueError, match="SAFETY_STORE_BINDING_DIFFERS"):
            SafetyRuntime.provision_fresh(settings, store, directory)
        assert list(directory.iterdir()) == []
    finally:
        store.journal_timeout_ms = original_budget


def test_owned_emergency_remains_available_when_actual_borrowed_db_closes(inputs: Inputs) -> None:
    settings, store, directory = inputs
    owner = SafetyRuntime.provision_fresh(settings, store, directory)
    ej = owner.emergency
    store.close()
    try:
        assert owner.emergency is ej
        with pytest.raises(RuntimeError):
            _ = owner.control
    finally:
        owner.close()


def test_foreign_bootstrap_store_refuses_before_owned_files(inputs: Inputs, tmp_path: Path) -> None:
    settings, original, directory = inputs
    foreign = tmp_path / "foreign-store"
    foreign.mkdir()
    store = ExecutionStoreRuntime(original.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(core_database_settings(foreign), wait_for_dead_holder=True)
        with pytest.raises(ValueError, match="SAFETY_STORE_BINDING_DIFFERS"):
            SafetyRuntime.provision_fresh(settings, store, directory)
        assert list(directory.iterdir()) == []
        assert store.core_writer.clock is original.clock
    finally:
        store.close()


def test_existing_safety_never_recreates_current_journal_lost_after_preflight(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, store, directory = inputs
    first = safety.SafetyRuntime.provision_fresh(settings, store, directory)
    path = directory / (first.boot_id + ".ejl")
    first.close()
    original = EmergencyJournal
    made: list[EmergencyJournal] = []
    opened: list[safety.SafetyRuntime] = []
    boundary: list[Path] = []

    def lose_after_preflight(*args: Any, **kwargs: Any) -> EmergencyJournal:
        path.unlink()
        boundary.append(path)
        actual = original(*args, **kwargs)
        made.append(actual)
        return actual

    monkeypatch.setattr(safety, "EmergencyJournal", lose_after_preflight)
    try:
        with pytest.raises((SinkFailureError, FileNotFoundError)):
            opened.append(safety.SafetyRuntime.open_existing(settings, store, directory))
        assert boundary == [path]
        assert not path.exists()
        assert store.core_writer.clock is store.clock
    finally:
        for owner in opened:
            owner.close()
        for actual in made:
            actual.close()
