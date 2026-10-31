"""Actual private A/B config bytes; missing facts never select ambient defaults."""

import os
import stat
from dataclasses import replace
from pathlib import Path

import pytest

from tests.unit.execution.test_ejournal import private_directory
from trader.execution.emergency_config import (
    EmergencyConfigError,
    EmergencyConfigStore,
    EmergencySnapshot,
)
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_journal import SinkFailureError
from trader_domain.risk_intent import WorkingType
from trader_domain.venues import InstrumentKey, VenueId


def snapshot(generation: int = 1) -> EmergencySnapshot:
    return EmergencySnapshot(
        generation,
        1_000_000_000,
        "fixture-boot",
        ((VenueId.BINANCE, ContractVenue.USD_M),),
        (InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),),
        (
            ("exec.recv_window_write_ms", 3000),
            ("exec.acceptance_margin_ms", 100),
            ("exec.http.write_timeout_ms", 10000),
            ("protect.verify_deadline_ms", 1500),
            ("protect.trigger_stall_ms", 1000),
            ("protect.working_type", WorkingType.MARK_PRICE),
            ("protect.price_protect", True),
            ("protect.backstop.enabled", True),
            ("protect.backstop.breach_hold_s", 1),
            ("protect.replace.max_gap_ms", 500),
            ("exec.close.method_default", "MARKET"),
            ("exec.close.limit_ttl_s", 10),
            ("recon.poll_s.coinm_algo", 5),
        ),
    )


def test_ab_slots_survive_one_torn_copy_and_never_fall_back_to_defaults(tmp_path: Path) -> None:
    directory = private_directory(tmp_path)
    store = EmergencyConfigStore(directory, ManualClock(1_000_000_000), owner_uid=os.geteuid())
    try:
        with pytest.raises(EmergencyConfigError, match="UNAVAILABLE"):
            store.load()
        store.save(snapshot())
        store.save(snapshot(2))
        assert store.load() == snapshot(2)
        for target in (directory / "emergency.a.json", directory / "emergency.b.json"):
            assert stat.S_IMODE(target.stat().st_mode) == 0o600
        (directory / "emergency.b.json").write_bytes(b'{"payload":')
        assert store.load() == snapshot()
        (directory / "emergency.a.json").write_bytes(b"broken")
        with pytest.raises(EmergencyConfigError, match="UNAVAILABLE"):
            store.load()
    finally:
        store.close()


def test_inactive_slot_fsync_failure_preserves_old_snapshot_and_cleans_only_own_temp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = private_directory(tmp_path)
    store = EmergencyConfigStore(directory, ManualClock(1_000_000_000), owner_uid=os.geteuid())
    store.save(snapshot())
    unknown = directory / ".ec-old.pending"
    unknown.write_bytes(b"do not remove")
    unknown.chmod(0o600)
    native = os.fsync

    def fail_file(fd: int) -> None:
        if stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("synthetic pending fsync refused")
        native(fd)

    monkeypatch.setattr(os, "fsync", fail_file)
    try:
        with pytest.raises(OSError, match="synthetic pending fsync refused"):
            store.save(snapshot(2))
        assert store.load() == snapshot()
        assert unknown.read_bytes() == b"do not remove"
        assert list(directory.glob(".ec-*.pending")) == [unknown]
    finally:
        store.close()


def test_snapshot_generations_are_idempotent_but_never_regress(tmp_path: Path) -> None:
    directory = private_directory(tmp_path)
    store = EmergencyConfigStore(directory, ManualClock(1_000_000_000), owner_uid=os.geteuid())
    try:
        store.save(snapshot(2))
        before = (directory / "emergency.a.json").read_bytes()
        store.save(snapshot(2))
        assert (directory / "emergency.a.json").read_bytes() == before
        with pytest.raises(EmergencyConfigError, match="REGRESSION"):
            store.save(snapshot())
        assert store.load() == snapshot(2)
        # A DIFFERENT snapshot reusing the current generation is a regression too; writing
        # it to the other slot would make the A/B pair unreadable (generation conflict).
        rival = replace(snapshot(2), ts_utc_ns=2_000_000_000)
        assert rival != snapshot(2)
        with pytest.raises(EmergencyConfigError, match=r"^CONFIG_GENERATION_REGRESSION$"):
            store.save(rival)
        assert store.load() == snapshot(2)
        assert (directory / "emergency.a.json").read_bytes() == before
        assert not (directory / "emergency.b.json").exists()
    finally:
        store.close()


def test_slot_rename_is_followed_by_a_directory_fsync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The A/B replace is durable only once the directory entry itself is fsynced."""
    directory = private_directory(tmp_path)
    store = EmergencyConfigStore(directory, ManualClock(1_000_000_000), owner_uid=os.geteuid())
    events: list[tuple[str, object]] = []
    native_fsync, native_replace = os.fsync, os.replace

    def fsync(fd: int) -> None:
        info = os.fstat(fd)
        events.append(("fsync", (info.st_ino, stat.S_ISDIR(info.st_mode))))
        native_fsync(fd)

    def renamed(source: str, target: str, **kwargs: int) -> None:
        native_replace(source, target, **kwargs)
        events.append(("replace", target))

    try:
        store.save(snapshot())
        monkeypatch.setattr(os, "fsync", fsync)
        monkeypatch.setattr(os, "replace", renamed)
        store.save(snapshot(2))
        target = directory / "emergency.b.json"
        assert events == [
            ("fsync", (target.stat().st_ino, False)),
            ("replace", "emergency.b.json"),
            ("fsync", (directory.stat().st_ino, True)),
        ]
        assert store.load() == snapshot(2)
    finally:
        store.close()


@pytest.mark.parametrize(
    "change",
    [
        "extra",
        "missing",
        "bool_integer",
        "numeric_string",
        "working_string",
        "duplicate",
        "free_text",
    ],
)
def test_snapshot_rejects_unknown_keys_missing_fields_and_silent_native_normalization(
    change: str,
) -> None:
    settings = list(snapshot().settings)
    if change == "extra":
        settings.append(("sec.target.exchange", "unapproved"))
    elif change == "missing":
        settings.pop()
    elif change == "bool_integer":
        settings[0] = (settings[0][0], True)
    elif change == "numeric_string":
        settings[0] = (settings[0][0], "3000")
    elif change == "working_string":
        settings[5] = (settings[5][0], "MARK_PRICE")
    elif change == "duplicate":
        settings.append(settings[0])
    else:
        settings[10] = (settings[10][0], "private arbitrary text")
    with pytest.raises(EmergencyConfigError):
        replace(snapshot(), settings=tuple(settings))


def test_wrong_mode_or_link_does_not_become_a_torn_slot_waiver(tmp_path: Path) -> None:
    directory = private_directory(tmp_path)
    store = EmergencyConfigStore(directory, ManualClock(1_000_000_000), owner_uid=os.geteuid())
    try:
        store.save(snapshot())
        target = directory / "emergency.a.json"
        target.chmod(0o644)
        with pytest.raises(SinkFailureError):
            store.load()
    finally:
        store.close()


def test_snapshot_is_detached_and_omits_authority_credentials_and_balances(tmp_path: Path) -> None:
    directory = private_directory(tmp_path)
    store = EmergencyConfigStore(directory, ManualClock(1_000_000_000), owner_uid=os.geteuid())
    try:
        store.save(snapshot())
        body = (directory / "emergency.a.json").read_text(encoding="utf-8")
        assert "live_authorized" not in body
        assert "password" not in body
        assert "balance" not in body
        assert store.load() == snapshot()
    finally:
        store.close()
