"""Actual filename-collision and native no-replace mechanics, explicitly DATA.

LEGACY_TEMP_COLLISION_DATA precreates an unknown private current-PID/sequence
filename. It does not prove PID reuse, a past SIGKILL, production Core1001/root,
RO/P0 mounts, delivery or credentials. The reused actual-files directory profile
checks the native test uid/gid/stat; journal/login lineage and syscalls are real.
No production metadata, read result, ownership or syscall outcome is fabricated.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P
from tests.unit.service.test_brain_account_context import IdentityData, login_lineage
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414 -- Reuse actual owned-file DATA profile unchanged.
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import RuntimeRefusedError
from trader.sys.service import brain_account_context as context
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from pathlib import Path

_UNKNOWN_DATA = b"LEGACY_TEMP_COLLISION_DATA: unknown synthetic private bytes, never a LOGIN\n"


def _private_file(path: Path, data: bytes, *, mode: int = 0o600) -> None:
    descriptor = os.open(
        path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600
    )
    try:
        view = memoryview(data)
        while view:
            written = os.write(descriptor, view)
            assert 0 < written <= len(view)
            view = view[written:]
        os.fchmod(descriptor, mode)
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)


def _snapshot(path: Path) -> dict[str, object] | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    data = path.read_bytes()
    # Reads may advance only atime; retain every other relevant native field.
    return {
        "dev": info.st_dev,
        "ino": info.st_ino,
        "uid": info.st_uid,
        "gid": info.st_gid,
        "full_mode": info.st_mode,
        "nlink": info.st_nlink,
        "size": info.st_size,
        "mtime_ns": info.st_mtime_ns,
        "ctime_ns": info.st_ctime_ns,
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def _watch_unknown(
    unknown: Path,
    patch: pytest.MonkeyPatch,
) -> list[dict[str, object]]:
    """Observe and FORWARD real operations; never manufacture a refusal."""
    info = unknown.lstat()
    inode = info.st_dev, info.st_ino
    opened, read, write, unlink = os.open, os.read, os.write, os.unlink
    events: list[dict[str, object]] = []

    def same_inode(descriptor: int) -> bool:
        held = os.fstat(descriptor)
        return (held.st_dev, held.st_ino) == inode

    def observed_open(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        # A failed O_EXCL attempt does not open/read the existing inode and is
        # allowed. Successful opens are identified by actual inode, not FD number.
        descriptor = opened(path, flags, mode, dir_fd=dir_fd)
        if same_inode(descriptor):
            events.append({"operation": "successful-open-unknown", "flags": flags})
        return descriptor

    def observed_read(descriptor: int, size: int) -> bytes:
        if same_inode(descriptor):
            events.append({"operation": "read-unknown"})
        return read(descriptor, size)

    def observed_write(descriptor: int, data: bytes | memoryview) -> int:
        if same_inode(descriptor):
            events.append({"operation": "write-unknown"})
        return write(descriptor, data)

    def observed_unlink(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        *,
        dir_fd: int | None = None,
    ) -> None:
        if os.fsdecode(path) in {unknown.name, str(unknown)}:
            events.append({"operation": "unlink-unknown"})
        unlink(path, dir_fd=dir_fd)

    patch.setattr(os, "open", observed_open)
    patch.setattr(os, "read", observed_read)
    patch.setattr(os, "write", observed_write)
    patch.setattr(os, "unlink", observed_unlink)
    return events


def _emit(root: Path, proof: dict[str, object]) -> None:
    proof["fixture_kind"] = "LEGACY_TEMP_COLLISION_DATA"
    proof["production_core1001_root_ro_p0_pid_reuse_or_past_sigkill_proof"] = False
    raw = json.dumps(proof, sort_keys=True, separators=(",", ":"))
    (root / "context-temporary-synthetic-proof.json").write_text(raw + "\n", encoding="utf-8")
    print("CONTEXT_TEMPORARY_PROOF " + raw, flush=True)  # noqa: T201 -- Preserve synthetic causal facts before desired success assertions in native baseline raw.


def test_fresh_login_publication_preserves_unknown_colliding_private_temporary(
    files: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = ManualClock(old.AT_NS, 123)
    journal_path = tmp_path / "actual-login-journal"
    journal_path.mkdir(mode=0o700)
    unknown = files / "login" / f".account.{os.getpid()}.1"
    _private_file(unknown, _UNKNOWN_DATA)
    before = _snapshot(unknown)
    assert before is not None
    assert before["full_mode"] == stat.S_IFREG | 0o600
    assert (before["uid"], before["gid"], before["nlink"]) == (os.geteuid(), os.getegid(), 1)
    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal:
        start, runner, added, admin, mint_tip = login_lineage(journal, clock)
        publisher = context.AccountContextPublisher(journal, clock, IdentityData())
        assert publisher._sequence == 0
        receipt: context.PublishedContext | None = None
        failure: str | None = None
        with monkeypatch.context() as observed:
            events = _watch_unknown(unknown, observed)
            try:
                receipt = publisher.publish_login(start, runner, added, admin, mint_tip=mint_tip)
            except RuntimeRefusedError as error:
                failure = error.code
        target = unknown.parent / f"{P.value}.json"
        after = _snapshot(unknown)
        document = json.loads(target.read_bytes()) if target.exists() else None
        _emit(
            tmp_path,
            {
                "case": "unknown-private-name-collision",
                "actual_uid": os.geteuid(),
                "actual_gid": os.getegid(),
                "unknown_name": unknown.name,
                "unknown_before": before,
                "unknown_after": after,
                "unknown_successful_operations": events,
                "typed_publication_refusal": failure,
                "receipt_ref": receipt.context_ref if receipt is not None else None,
                "receipt_sha256": receipt.context_sha256 if receipt is not None else None,
                "current_session_id": start.session_id,
                "mint_tip": mint_tip,
                "account_add_record_hash": added.record_hash,
                "signin_admin_record_hash": admin.record_hash,
                "actual_directory_names": sorted(item.name for item in unknown.parent.iterdir()),
                "published_document": document,
            },
        )
        assert after == before
        assert unknown.read_bytes() == _UNKNOWN_DATA
        assert events == []
        assert failure is None, failure
        assert receipt is not None
        assert type(receipt) is context.PublishedContext
        assert receipt.context_ref == f"login/{P.value}.json"
        assert receipt.context_sha256 == hashlib.sha256(target.read_bytes()).hexdigest()
        assert context._login_document(target.read_bytes()) == document
        assert type(document) is dict
        assert document["core_signin_session_id"] == start.session_id
        assert document["account_id"] == start.account_id
        assert document["account_add_record_hash"] == added.record_hash
        assert document["signin_admin_record_hash"] == admin.record_hash
        assert document["start_nonce"] == runner.hello.start_nonce
        assert target.lstat().st_nlink == 1
        assert stat.S_IMODE(target.lstat().st_mode) == 0o444
        assert sorted(item.name for item in unknown.parent.iterdir()) == sorted(
            [unknown.name, target.name]
        )


def test_native_noreplace_collision_preserves_existing_target_and_owned_source(files: Path) -> None:
    """Call the real Linux primitive directly, so a caller precheck cannot mask it."""
    directory = files / "login"
    source, target = directory / ".owned-native-source", directory / f"{P.value}.json"
    _private_file(source, b"synthetic owned new source\n")
    _private_file(target, b"synthetic existing target must survive\n", mode=0o444)
    before = {item.name: _snapshot(item) for item in (source, target)}
    assert before[source.name] != before[target.name]
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE") as held:
            context._rename_new(descriptor, source.name, target.name)
        assert held.value.code == "ACCOUNT_CONTEXT_UNAVAILABLE"
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    after = {item.name: _snapshot(item) for item in (source, target)}
    assert after == before
    assert source.read_bytes() == b"synthetic owned new source\n"
    assert target.read_bytes() == b"synthetic existing target must survive\n"
    assert sorted(item.name for item in directory.iterdir()) == sorted([source.name, target.name])
