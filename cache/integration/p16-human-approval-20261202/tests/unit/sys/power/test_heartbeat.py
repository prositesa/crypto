"""The FN24 reader reuses core.alive and refuses unstable or foreign records."""

import os
import threading
from pathlib import Path

import pytest

from trader.sys.power import heartbeat
from trader.sys.power.heartbeat import ALIVE_NAME, MAX_ALIVE_BYTES, HeartbeatError, read_alive
from trader_domain.health_wire import CoreHealth


def _health() -> CoreHealth:
    return CoreHealth(
        ts_utc_ns=1_800_000_000_000_000_000,
        ts_mono_ns=50_000_000_000,
        service_state="RUNNING",
        store_state="PASS",
        vault_state="PASS",
        preflight_state="UNVERIFIED",
        non_flat=None,
        last_protect_verified_ns=None,
    )


def _write(path: Path, payload: bytes) -> None:
    path.write_bytes(payload)
    path.chmod(0o600)


def test_read_alive_returns_the_existing_typed_record(tmp_path: Path) -> None:
    health = _health()
    _write(tmp_path / ALIVE_NAME, health.model_dump_json().encode("utf-8"))
    assert read_alive(tmp_path, owner_uid=os.geteuid()) == health


def test_read_alive_refuses_a_symlink_without_reading_its_target(tmp_path: Path) -> None:
    victim = tmp_path / "victim"
    _write(victim, _health().model_dump_json().encode("utf-8"))
    (tmp_path / ALIVE_NAME).symlink_to(victim)
    with pytest.raises(OSError, match="symbolic links"):
        read_alive(tmp_path, owner_uid=os.geteuid())
    assert victim.read_bytes() == _health().model_dump_json().encode("utf-8")


def test_read_alive_refuses_hardlinks_and_foreign_modes(tmp_path: Path) -> None:
    victim = tmp_path / "victim"
    _write(victim, _health().model_dump_json().encode("utf-8"))
    os.link(victim, tmp_path / ALIVE_NAME)
    with pytest.raises(ValueError, match="private regular file"):
        read_alive(tmp_path, owner_uid=os.geteuid())
    (tmp_path / ALIVE_NAME).unlink()
    _write(tmp_path / ALIVE_NAME, _health().model_dump_json().encode("utf-8"))
    (tmp_path / ALIVE_NAME).chmod(0o644)
    with pytest.raises(ValueError, match="private regular file"):
        read_alive(tmp_path, owner_uid=os.geteuid())
    assert victim.read_bytes() == _health().model_dump_json().encode("utf-8")


def test_read_alive_bounds_and_validates_the_payload(tmp_path: Path) -> None:
    _write(tmp_path / ALIVE_NAME, b"x" * (MAX_ALIVE_BYTES + 1))
    with pytest.raises(ValueError, match="size bound"):
        read_alive(tmp_path, owner_uid=os.geteuid())
    _write(tmp_path / ALIVE_NAME, b"{}")
    with pytest.raises(ValueError, match="Field required"):
        read_alive(tmp_path, owner_uid=os.geteuid())


def test_read_alive_requires_a_canonical_owned_directory(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    _write(real / ALIVE_NAME, _health().model_dump_json().encode("utf-8"))
    alias = tmp_path / "alias"
    alias.symlink_to(real, target_is_directory=True)
    with pytest.raises(ValueError, match="canonical"):
        read_alive(alias, owner_uid=os.geteuid())
    with pytest.raises(ValueError, match="owner_uid"):
        read_alive(real, owner_uid=-1)


def test_read_alive_refuses_a_foreign_writable_or_foreign_owned_directory(tmp_path: Path) -> None:
    _write(tmp_path / ALIVE_NAME, _health().model_dump_json().encode("utf-8"))
    with pytest.raises(HeartbeatError, match="not foreign-writable"):
        read_alive(tmp_path, owner_uid=os.geteuid() + 1)
    original = tmp_path.stat().st_mode & 0o777
    for writable in (0o720, 0o702):
        tmp_path.chmod(writable)
        try:
            with pytest.raises(HeartbeatError, match="not foreign-writable"):
                read_alive(tmp_path, owner_uid=os.geteuid())
        finally:
            tmp_path.chmod(original)
    assert read_alive(tmp_path, owner_uid=os.geteuid()) == _health()


def test_read_alive_refuses_a_fifo_without_waiting_on_it(tmp_path: Path) -> None:
    fifo = tmp_path / ALIVE_NAME
    os.mkfifo(fifo, 0o600)
    outcome: list[BaseException | CoreHealth] = []

    def attempt() -> None:
        try:
            outcome.append(read_alive(tmp_path, owner_uid=os.geteuid()))
        except BaseException as error:  # noqa: BLE001 - the outcome is asserted below
            outcome.append(error)

    reader = threading.Thread(target=attempt, daemon=True)
    reader.start()
    reader.join(5)
    if reader.is_alive():  # release the blocked open before failing
        os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))
        reader.join(5)
        pytest.fail("read_alive blocked on a FIFO in place of the record")
    (error,) = outcome
    assert isinstance(error, HeartbeatError), error
    assert "private regular file" in str(error)


def test_read_alive_refuses_a_record_replaced_during_the_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alive = tmp_path / ALIVE_NAME
    _write(alive, _health().model_dump_json().encode("utf-8"))
    original = heartbeat._read

    def replaced(descriptor: int) -> bytes:
        payload = original(descriptor)
        fresh = tmp_path / "fresh"
        _write(fresh, _health().model_dump_json().encode("utf-8"))
        fresh.replace(alive)
        return payload

    monkeypatch.setattr(heartbeat, "_read", replaced)
    with pytest.raises(HeartbeatError, match="replaced during the read"):
        read_alive(tmp_path, owner_uid=os.geteuid())


def test_read_alive_refuses_a_record_changed_during_the_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alive = tmp_path / ALIVE_NAME
    _write(alive, _health().model_dump_json().encode("utf-8"))
    original = heartbeat._read

    def appended(descriptor: int) -> bytes:
        payload = original(descriptor)
        with alive.open("ab") as stream:
            stream.write(b" ")
        return payload

    monkeypatch.setattr(heartbeat, "_read", appended)
    with pytest.raises(HeartbeatError, match="changed during the read"):
        read_alive(tmp_path, owner_uid=os.geteuid())
