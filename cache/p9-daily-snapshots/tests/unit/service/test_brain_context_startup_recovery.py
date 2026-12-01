"""IR15 real factory restart after a fully durable, single-link LOGIN permit.

The imported fixture uses actual owned native files and metadata under a short
synthetic directory profile. ManualClock, installation/kernel leaves, HUMAN
actions and runner channels are declared unit DATA. Neither production Core1001,
RO/P0 mounts, delivery, old CLI cleanup nor credential readiness is qualified.
The first owner is actually SIGKILLed while holding its exclusive BrainJournal;
the distinct restarted owner uses production_brain, without manual retirement.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import select
import signal
import stat
from contextlib import suppress
from typing import TYPE_CHECKING, NoReturn, cast

import pytest

from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Scoped short native socket-path fixture re-export.
from tests.unit.brain.test_admin import action
from tests.unit.brain.test_admin_accounts import add, applied
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import Channel
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414 -- Actual owned-file DATA directory profile, unchanged.
from tests.unit.service.test_brain_account_production import (
    FsyncWitness,
    _checked_context,
    _factory_inputs,
    _owned_rollover,
    _released,
    _signin_entries,
)
from tests.unit.service.test_brain_account_status import (
    status_files as status_files,  # noqa: PLC0414 -- Explicit opt-in pytest fixture re-export.
)
from tests.unit.service.test_brain_installation_factory import Log, _hello
from trader.agent.brain import journal as journal_module
from trader.agent.brain.accounts import AccountBook, signin_session_id_of
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError
from trader.sys.service import brain
from trader.sys.service import brain_account_context as context
from trader.sys.service.brain_admin import BrainAdmin, SettingsFile
from trader.sys.service.server import BrainServer
from trader_domain import brain_adminwire as aw
from trader_domain.brain_records import AdminVerb, BrainAdminRecord
from trader_domain.clock import NS_PER_S, ManualClock, SystemClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader.config.settings import Settings

_RESULT_CAP = 8192
_TIMEOUT_NS = 10 * NS_PER_S
_ERROR_EXIT = 71
_NEW_NONCE = "f" * 32


def _write_result(descriptor: int, result: dict[str, object]) -> None:
    raw = (json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    assert 0 < len(raw) <= _RESULT_CAP
    view = memoryview(raw)
    while view:
        written = os.write(descriptor, view)
        assert 0 < written <= len(view)
        view = view[written:]
    os.close(descriptor)


def _read_result(descriptor: int) -> dict[str, object]:
    chunks: list[bytes] = []
    size = 0
    timer = SystemClock()
    deadline = timer.monotonic_ns() + _TIMEOUT_NS
    while size <= _RESULT_CAP:
        remaining = deadline - timer.monotonic_ns()
        assert remaining > 0, "owned IR15 fixture result deadline"
        assert select.select([descriptor], [], [], remaining / NS_PER_S)[0]
        data = os.read(descriptor, _RESULT_CAP + 1 - size)
        if not data:
            raw = b"".join(chunks)
            assert 0 < len(raw) <= _RESULT_CAP
            result = json.loads(raw)
            assert type(result) is dict
            return cast("dict[str, object]", result)
        chunks.append(data)
        size += len(data)
    raise AssertionError("owned IR15 fixture result exceeds cap")


def _wait(pid: int) -> int:
    timer = SystemClock()
    deadline = timer.monotonic_ns() + _TIMEOUT_NS
    while timer.monotonic_ns() < deadline:
        reaped, status = os.waitpid(pid, os.WNOHANG)
        if reaped:
            return status
        select.select([], [], [], 0.01)
    raise AssertionError("owned IR15 fixture child reap deadline")


def _stop(pid: int) -> None:
    with suppress(ProcessLookupError):
        os.kill(pid, signal.SIGKILL)
    with suppress(ChildProcessError):
        _wait(pid)


def _snapshot(path: Path) -> dict[str, object]:
    info, data = path.lstat(), path.read_bytes()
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


def _files(target: Path) -> dict[str, dict[str, object]]:
    # A read may advance atime; every other relevant real metadata field remains.
    return {item.name: _snapshot(item) for item in sorted(target.parent.iterdir())}


def _child_publish(
    settings: Settings,
    clock: ManualClock,
    root: Path,
    rollover: bool,
    notice: int,
    gate: int,
) -> NoReturn:
    """No close/finally: SIGKILL strikes the actual live factory/journal owner."""
    try:
        service = brain.production_brain(settings, clock, Log())
        assert type(service.admin) is BrainAdmin
        journal = service.runtime.journal
        account = add(service.admin)
        row = AccountBook.of(journal).account(P, account)
        assert row is not None
        channel = Channel(journal)
        service.runtime.attach(1131, _hello(), channel)
        witness = FsyncWitness(service, root)
        patch = pytest.MonkeyPatch()
        patch.setattr(os, "fsync", witness.sync)
        patch.setattr(journal_module, "_sync", witness.sync)
        patch.setattr(context, "_write_all", witness.write)
        mint_tip = journal.tip
        if rollover:
            clock.advance_ns(86400 * NS_PER_S)
        started = applied(service.admin.handle(action(AdminVerb.SIGNIN_START, account=account)))
        assert started.session_id == signin_session_id_of(P, account, mint_tip)
        entry = _checked_context(root, service, started, account, row.added_hash, witness)
        if rollover:
            _owned_rollover(journal, mint_tip, entry)
        assert channel.sent.empty()
        target = root / "login" / f"{P.value}.json"
        document = context._login_document(target.read_bytes())
        assert document["core_signin_session_id"] == started.session_id
        assert document["start_nonce"] == _hello().start_nonce
        assert target.lstat().st_nlink == 1
        assert list(target.parent.glob(".account.*")) == []
        _write_result(
            notice,
            {
                "outcome": "FULLY_PUBLISHED_AND_FSYNCED",
                "publisher_pid": os.getpid(),
                "account_id": account,
                "old_session_id": started.session_id,
                "old_nonce": document["start_nonce"],
                "account_add_record_hash": row.added_hash,
                "signin_admin_record_hash": entry.record_hash,
                "mint_tip": mint_tip,
                "rollover": rollover,
                "utc_ns": clock.now_utc_ns(),
                "mono_ns": clock.monotonic_ns(),
                "fsync_phases": witness.phases,
                "files_before_kill": _files(target),
            },
        )
        os.read(gate, 1)
    except BaseException as error:  # noqa: BLE001 -- Fork child must never unwind the parent's pytest fixtures.
        with suppress(OSError):
            _write_result(notice, {"outcome": "UNEXPECTED", "exception_type": type(error).__name__})
    os._exit(_ERROR_EXIT)


def _crash(
    settings: Settings,
    clock: ManualClock,
    root: Path,
    *,
    rollover: bool,
) -> dict[str, object]:
    notice_read, notice_write = os.pipe()
    gate_read, gate_write = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(notice_read)
        os.close(gate_write)
        _child_publish(settings, clock, root, rollover, notice_write, gate_read)
    os.close(notice_write)
    os.close(gate_read)
    alive = pid
    try:
        proof = _read_result(notice_read)
        assert proof["outcome"] == "FULLY_PUBLISHED_AND_FSYNCED", proof
        assert proof["publisher_pid"] == pid
        target = root / "login" / f"{P.value}.json"
        before = _files(target)
        assert before == proof["files_before_kill"]
        info = target.lstat()
        assert stat.S_ISREG(info.st_mode)
        assert stat.S_IMODE(info.st_mode) == 0o444
        assert (info.st_uid, info.st_gid, info.st_nlink) == (os.geteuid(), os.getegid(), 1)
        os.kill(pid, signal.SIGKILL)
        status = _wait(pid)
        alive = 0
        assert type(status) is int
        assert os.WIFSIGNALED(status)
        assert os.WTERMSIG(status) == signal.SIGKILL
        assert _files(target) == before
        proof["raw_wait_status"] = status
        proof["files_after_kill"] = before
        # Forked ManualClock movement is copied explicitly, never inferred from host time.
        utc, mono = proof["utc_ns"], proof["mono_ns"]
        assert type(utc) is int
        assert type(mono) is int
        clock.advance_ns(utc - clock.now_utc_ns())
        assert clock.monotonic_ns() == mono
        return proof
    finally:
        if alive:
            _stop(alive)
        os.close(notice_read)
        os.close(gate_write)


def _admission_witness(target: Path, patch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    """Observe real init boundaries without replacing exact production classes."""
    seen: list[dict[str, object]] = []
    admin_init, server_init = BrainAdmin.__init__, BrainServer.__init__

    def admin(
        self: BrainAdmin,
        base: Settings,
        runtime: BrainRuntime,
        settings_file: SettingsFile,
        *,
        contexts: context.AccountContextPublisher | None = None,
    ) -> None:
        seen.append({"boundary": "admin-construction", "old_permit_absent": not target.exists()})
        admin_init(self, base, runtime, settings_file, contexts=contexts)

    def server(self: BrainServer, runtime: BrainRuntime, *, path: Path, socket_gid: int) -> None:
        seen.append({"boundary": "server-construction", "old_permit_absent": not target.exists()})
        server_init(self, runtime, path=path, socket_gid=socket_gid)

    patch.setattr(BrainAdmin, "__init__", admin)
    patch.setattr(BrainServer, "__init__", server)
    return seen


def _fresh_human_start(
    service: brain.BrainService,
    target: Path,
    proof: dict[str, object],
) -> dict[str, object]:
    assert type(service.admin) is BrainAdmin
    runtime, journal = service.runtime, service.runtime.journal
    old_session, account = proof["old_session_id"], proof["account_id"]
    assert type(old_session) is str
    assert type(account) is str
    entries = _signin_entries(journal)
    assert len(entries) == 1
    assert entries[0].record_hash == proof["signin_admin_record_hash"]
    assert entries[0].record_hash != proof["account_add_record_hash"]
    assert any(entry.record_hash == proof["mint_tip"] for entry in journal.replay())
    no_automatic_action = (
        not runtime._signins
        and not runtime._outbox
        and not runtime._sessions
        and runtime.signin_view(old_session) is None
        and not any(
            type(entry.record) is BrainAdminRecord and entry.record.verb is AdminVerb.SIGNIN_CANCEL
            for entry in journal.replay()
        )
    )
    absent_before_attach = not target.exists()
    hello = _hello().model_copy(update={"start_nonce": _NEW_NONCE})
    assert hello.start_nonce != proof["old_nonce"]
    channel = Channel(journal)
    session = runtime.attach(1131, hello, channel)
    try:
        mint_tip = journal.tip
        expected_session = signin_session_id_of(P, account, mint_tip)
        assert expected_session != old_session
        reply = service.admin.handle(action(AdminVerb.SIGNIN_START, account=account))
        document = json.loads(target.read_bytes()) if target.exists() else None
        return {
            "outcome": "FRESH_FACTORY_AND_EXPLICIT_START",
            "no_automatic_start_cancel_or_adoption": no_automatic_action,
            "old_permit_absent_before_runner_attach": absent_before_attach,
            "reply_type": type(reply).__name__,
            "reply_code": reply.code if type(reply) is aw.AdminRefusedV2 else None,
            "new_session_id": reply.session_id if type(reply) is aw.AdminActionStateV2 else None,
            "expected_new_session_id": expected_session,
            "new_signin_admin_hash": _signin_entries(journal)[-1].record_hash,
            "new_runner_nonce": hello.start_nonce,
            "new_document": document,
            "target_after_explicit_start": _snapshot(target) if target.exists() else None,
            "no_channel_delivery": channel.sent.empty(),
        }
    finally:
        runtime.detach(session)
        assert runtime._sessions.get(P) is not session


def _child_restart(
    settings: Settings,
    clock: ManualClock,
    target: Path,
    proof: dict[str, object],
    guard: str | None,
    descriptor: int,
) -> NoReturn:
    result: dict[str, object] = {"restart_pid": os.getpid()}
    exit_code = 0
    try:
        patch = pytest.MonkeyPatch()
        admission = _admission_witness(target, patch)
        result["admission"] = admission
        try:
            service = brain.production_brain(settings, clock, Log())
        except RuntimeRefusedError as error:
            result.update({"outcome": "STARTUP_HELD", "code": error.code})
        else:
            try:
                assert type(service.admin) is BrainAdmin
                assert type(service.server) is BrainServer
                result["factory_return_old_permit_absent"] = not target.exists()
                if guard is None:
                    result.update(_fresh_human_start(service, target, proof))
                else:
                    result["outcome"] = "FACTORY_ADMITTED_GUARDED_PERMIT"
            finally:
                asyncio.run(service.close())
        _released(settings, clock)
        result["owners_released"] = True
        result["files_after_close"] = _files(target)
    except BaseException as error:  # noqa: BLE001 -- Fork child reports only synthetic facts and never unwinds parent fixtures.
        result.update({"outcome": "UNEXPECTED", "exception_type": type(error).__name__})
        exit_code = _ERROR_EXIT
    try:
        _write_result(descriptor, result)
    except BaseException:  # noqa: BLE001 -- Broken fixture pipes cannot run parent cleanup in the child.
        os._exit(_ERROR_EXIT)
    os._exit(exit_code)


def _restart(
    settings: Settings,
    clock: ManualClock,
    target: Path,
    proof: dict[str, object],
    *,
    guard: str | None,
) -> tuple[int, dict[str, object]]:
    read_fd, write_fd = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(read_fd)
        _child_restart(settings, clock, target, proof, guard, write_fd)
    os.close(write_fd)
    alive = pid
    try:
        result = _read_result(read_fd)
        status = _wait(pid)
        alive = 0
        assert os.WIFEXITED(status)
        assert result["restart_pid"] == pid != proof["publisher_pid"]
        return os.WEXITSTATUS(status), result
    finally:
        if alive:
            _stop(alive)
        os.close(read_fd)


def _emit(root: Path, proof: dict[str, object]) -> None:
    proof["directory_profile"] = "OWNED_TEST_UID_DATA"
    proof["production_core1001_ro_p0_delivery_or_old_cli_cleanup_proof"] = False
    raw = json.dumps(proof, sort_keys=True, separators=(",", ":"))
    (root / "ir15-synthetic-proof.json").write_text(raw + "\n", encoding="utf-8")
    print("IR15_CAUSAL_PROOF " + raw, flush=True)  # noqa: T201 -- Retain actual failing synthetic causal facts in native raw log.


@pytest.mark.parametrize("rollover", [False, True])
@pytest.mark.usefixtures("status_files")
def test_factory_restart_revokes_durable_login_before_admission_and_new_human_start(
    files: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    rollover: bool,
) -> None:
    settings, clock, _measured = _factory_inputs(tmp_path, monkeypatch)
    proof = _crash(settings, clock, files, rollover=rollover)
    target = files / "login" / f"{P.value}.json"
    exit_code, restarted = _restart(settings, clock, target, proof, guard=None)
    proof.update({"case": "proven-old-permit", "restart_exit": exit_code, "restart": restarted})
    _emit(tmp_path, proof)
    assert exit_code == 0, restarted
    assert restarted["outcome"] == "FRESH_FACTORY_AND_EXPLICIT_START"
    assert restarted["admission"] == [
        {"boundary": "admin-construction", "old_permit_absent": True},
        {"boundary": "server-construction", "old_permit_absent": True},
    ]
    assert restarted["factory_return_old_permit_absent"] is True
    assert restarted["old_permit_absent_before_runner_attach"] is True
    assert restarted["no_automatic_start_cancel_or_adoption"] is True
    assert restarted["reply_type"] == "AdminActionStateV2"
    assert restarted["reply_code"] is None
    assert restarted["new_session_id"] == restarted["expected_new_session_id"]
    assert restarted["new_session_id"] != proof["old_session_id"]
    document = restarted["new_document"]
    assert type(document) is dict
    assert document["core_signin_session_id"] == restarted["new_session_id"]
    assert document["signin_admin_record_hash"] == restarted["new_signin_admin_hash"]
    assert document["signin_admin_record_hash"] != proof["signin_admin_record_hash"]
    assert document["account_add_record_hash"] == proof["account_add_record_hash"]
    assert document["account_id"] == proof["account_id"]
    assert document["start_nonce"] == _NEW_NONCE == restarted["new_runner_nonce"]
    metadata = restarted["target_after_explicit_start"]
    assert type(metadata) is dict
    assert metadata["nlink"] == 1
    assert metadata["full_mode"] == stat.S_IFREG | 0o444
    assert restarted["no_channel_delivery"] is True
    assert restarted["owners_released"] is True


@pytest.mark.parametrize(
    "guard", ["admin-lineage", "add-lineage", "session", "foreign-alias", "malformed"]
)
@pytest.mark.usefixtures("status_files")
def test_factory_startup_holds_unproven_login_without_admission_or_file_mutation(
    files: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    guard: str,
) -> None:
    settings, clock, _measured = _factory_inputs(tmp_path, monkeypatch)
    proof = _crash(settings, clock, files, rollover=False)
    target = files / "login" / f"{P.value}.json"
    if guard == "foreign-alias":
        alias = target.parent / f".account.{proof['publisher_pid']}.foreign"
        assert not alias.exists()
        os.link(target, alias)
        assert target.lstat().st_nlink == alias.lstat().st_nlink == 2
    else:
        document = json.loads(target.read_bytes())
        if guard == "admin-lineage":
            # A genuine durable ADD hash is not this permit's SIGNIN_START admin.
            document["signin_admin_record_hash"] = proof["account_add_record_hash"]
        elif guard == "add-lineage":
            # A genuine durable SIGNIN_START hash is not the account's ADD lineage.
            document["account_add_record_hash"] = proof["signin_admin_record_hash"]
        elif guard == "session":
            account, different_tip = proof["account_id"], proof["signin_admin_record_hash"]
            assert type(account) is str
            assert type(different_tip) is str
            document["core_signin_session_id"] = signin_session_id_of(P, account, different_tip)
            assert document["core_signin_session_id"] != proof["old_session_id"]
        target.chmod(0o600)
        data = (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
        target.write_bytes(b'{"format":\n' if guard == "malformed" else data)
        target.chmod(0o444)
        with target.open("rb") as held:
            os.fsync(held.fileno())
        if guard != "malformed":
            # Valid schema/custody, independently invalid durable ownership.
            assert context._login_document(target.read_bytes()) == document
    before = _files(target)
    exit_code, restarted = _restart(settings, clock, target, proof, guard=guard)
    proof.update(
        {"case": guard, "guarded_files": before, "restart_exit": exit_code, "restart": restarted}
    )
    _emit(tmp_path, proof)
    assert exit_code == 0, restarted
    assert restarted["outcome"] == "STARTUP_HELD"
    assert restarted["code"] == "ACCOUNT_CONTEXT_UNAVAILABLE"
    assert restarted["admission"] == []
    assert restarted["owners_released"] is True
    assert restarted["files_after_close"] == before
    assert _files(target) == before
