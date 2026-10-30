"""IR14 actual process-death controls over genuine journaled LOGIN publication.

The reused directory profile uses real owned files, uid/gid/stat/fsync/link and
SIGKILL. Clock, kernel identity, runner channel and HUMAN admin inputs are unit
DATA, never production uid1001, RO/P0, delivery, sign-in or credential readiness.
No publisher finally/unlink is simulated: the kernel kills it at a real syscall
fence, then a distinct process reopens the actual durable BrainJournal.
"""

from __future__ import annotations

import hashlib
import json
import os
import select
import signal
import stat
from contextlib import suppress
from dataclasses import dataclass
from typing import TYPE_CHECKING, NoReturn

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_invocation_runtime import session
from tests.unit.brain.test_runtime import Channel
from tests.unit.service.test_brain_account_context import IdentityData, login_lineage
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414 -- Reuse the claimed actual-files directory-profile fixture unchanged.
from trader.agent.brain.accounts import signin_session_id_of
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import RuntimeRefusedError
from trader.sys.service import brain_account_context as context
from trader_domain.brain_records import AdminVerb, BrainAdminRecord, JournalEntry
from trader_domain.brain_wire import SignInStart
from trader_domain.clock import NS_PER_S, ManualClock, SystemClock

if TYPE_CHECKING:
    from pathlib import Path

_TIMEOUT_NS = 10 * NS_PER_S
_RESULT_CAP = 8192
_HELD_EXIT = 78
_ERROR_EXIT = 71


@dataclass(frozen=True)
class LoginInput:
    journal_path: Path
    target: Path
    start: SignInStart
    add_hash: str
    admin_hash: str
    mint_tip: str


def _prepare(root: Path, mount: Path) -> LoginInput:
    journal_path = root / "durable-brain-journal"
    journal_path.mkdir(mode=0o700)
    clock = ManualClock(old.AT_NS, 123)
    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal:
        start, _runner, add, admin, mint = login_lineage(journal, clock)
        assert add in journal.replay()
        assert admin in journal.replay()
        assert type(admin.record) is BrainAdminRecord
        assert admin.record.verb is AdminVerb.SIGNIN_START
        return LoginInput(
            journal_path,
            mount / "login" / f"{P.value}.json",
            start,
            add.record_hash,
            admin.record_hash,
            mint,
        )


def _entry(journal: BrainJournal, digest: str) -> JournalEntry:
    matches = [entry for entry in journal.replay() if entry.record_hash == digest]
    assert len(matches) == 1
    return matches[0]


def _publish_original(journal: BrainJournal, clock: ManualClock, value: LoginInput) -> None:
    context.AccountContextPublisher(journal, clock, IdentityData()).publish_login(
        value.start,
        session(Channel(journal), clock),
        _entry(journal, value.add_hash),
        _entry(journal, value.admin_hash),
        mint_tip=value.mint_tip,
    )


def _child_publish(value: LoginInput, notice: int, gate: int) -> NoReturn:
    """Baseline hook only: real link+fsync, then barrier before production unlink."""
    try:
        clock = ManualClock(old.AT_NS, 123)
        with BrainJournal.open(
            value.journal_path, clock, state_digest=provider_state_digest
        ) as journal:
            real_link = os.link

            def linked(
                source: str,
                target: str,
                *,
                src_dir_fd: int | None = None,
                dst_dir_fd: int | None = None,
                follow_symlinks: bool = True,
            ) -> None:
                real_link(
                    source,
                    target,
                    src_dir_fd=src_dir_fd,
                    dst_dir_fd=dst_dir_fd,
                    follow_symlinks=follow_symlinks,
                )
                assert target == value.target.name
                assert type(dst_dir_fd) is int
                os.fsync(dst_dir_fd)
                os.write(notice, b"L")
                os.read(gate, 1)
                os._exit(_ERROR_EXIT)

            patch = pytest.MonkeyPatch()
            patch.setattr(os, "link", linked)
            _publish_original(journal, clock, value)
    except BaseException:  # noqa: BLE001 -- Child never unwinds the parent pytest fixtures.
        os._exit(_ERROR_EXIT)
    os._exit(_ERROR_EXIT)


def _wait(pid: int) -> int:
    clock = SystemClock()
    deadline = clock.monotonic_ns() + _TIMEOUT_NS
    while clock.monotonic_ns() < deadline:
        reaped, status = os.waitpid(pid, os.WNOHANG)
        if reaped:
            return status
        select.select([], [], [], 0.01)
    raise AssertionError("owned IR14 fixture child reap deadline")


def _stop(pid: int) -> None:
    with suppress(ProcessLookupError):
        os.kill(pid, signal.SIGKILL)
    with suppress(ChildProcessError):
        os.waitpid(pid, 0)


def _snapshot(path: Path) -> dict[str, object]:
    info = path.lstat()
    data = path.read_bytes()
    return {
        "name": path.name,
        "dev": info.st_dev,
        "ino": info.st_ino,
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": stat.S_IMODE(info.st_mode),
        "nlink": info.st_nlink,
        "size": info.st_size,
        "mtime_ns": info.st_mtime_ns,
        "ctime_ns": info.st_ctime_ns,
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def _files(target: Path) -> dict[str, dict[str, object]]:
    return {path.name: _snapshot(path) for path in sorted(target.parent.iterdir())}


def _crash(value: LoginInput) -> dict[str, object]:
    notice_read, notice_write = os.pipe()
    gate_read, gate_write = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(notice_read)
        os.close(gate_write)
        _child_publish(value, notice_write, gate_read)
    os.close(notice_write)
    os.close(gate_read)
    alive = pid
    try:
        assert select.select([notice_read], [], [], 10)[0], "publisher did not reach syscall fence"
        fence = os.read(notice_read, 1)
        assert fence in {b"L", b"S"}, "publisher exited before durable syscall fence"
        before = _files(value.target)
        os.kill(pid, signal.SIGKILL)
        status = _wait(pid)
        alive = 0
        assert type(status) is int
        assert os.WIFSIGNALED(status)
        assert os.WTERMSIG(status) == signal.SIGKILL
        assert _files(value.target) == before
        primary = value.target.lstat()
        assert stat.S_IMODE(primary.st_mode) == 0o444
        assert (primary.st_uid, primary.st_gid) == (os.geteuid(), os.getegid())
        aliases = list(value.target.parent.glob(".account.*"))
        if fence == b"L":
            assert primary.st_nlink == 2
            assert len(aliases) == 1
            alias = aliases[0].lstat()
            assert (alias.st_dev, alias.st_ino) == (primary.st_dev, primary.st_ino)
            assert alias.st_nlink == 2
        else:
            # A later separately claimed HOOK-ONLY atomic-boundary retarget emits S.
            # The actual payload, kill, restart and all positive/guard oracles stay.
            assert primary.st_nlink == 1
            assert aliases == []
        document = json.loads(value.target.read_bytes())
        assert context._login_document(value.target.read_bytes()) == document
        assert document["core_signin_session_id"] == value.start.session_id
        assert document["account_id"] == value.start.account_id
        assert document["account_add_record_hash"] == value.add_hash
        assert document["signin_admin_record_hash"] == value.admin_hash
        return {
            "publisher_pid": pid,
            "raw_wait_status": status,
            "fence": fence.decode("ascii"),
            "actual_uid": os.geteuid(),
            "actual_gid": os.getegid(),
            "files_after_kill": before,
            "old_session_id": value.start.session_id,
            "account_add_record_hash": value.add_hash,
            "signin_admin_record_hash": value.admin_hash,
            "mint_tip": value.mint_tip,
        }
    finally:
        if alive:
            _stop(alive)
        os.close(notice_read)
        os.close(gate_write)


def _new_explicit_login(
    journal: BrainJournal,
    clock: ManualClock,
    value: LoginInput,
) -> tuple[SignInStart, JournalEntry, str]:
    """A NEW explicit fixture HUMAN admin act, never recovery-generated sign-in."""
    mint = journal.tip
    start = SignInStart(
        account_id=value.start.account_id,
        session_id=signin_session_id_of(P, value.start.account_id, mint),
    )
    admin = journal.append(
        BrainAdminRecord(
            at_utc_ns=clock.now_utc_ns(),
            verb=AdminVerb.SIGNIN_START,
            actor="HUMAN",
            device_id="synthetic-unit-device",
            provider_id=P,
            account_id=start.account_id,
            before_sha256="c" * 64,
            after_sha256="d" * 64,
            terms_status=None,
            switch_reason=None,
            code_chars=None,
        )
    )
    assert start.session_id != value.start.session_id
    assert admin in journal.replay()
    return start, admin, mint


def _restart_exact(
    journal: BrainJournal, clock: ManualClock, value: LoginInput
) -> dict[str, object]:
    publisher = context.AccountContextPublisher(journal, clock, IdentityData())
    publisher.retire_login(P, value.start.session_id)
    assert not value.target.exists()
    start, admin, mint = _new_explicit_login(journal, clock, value)
    receipt = publisher.publish_login(
        start,
        session(Channel(journal), clock),
        _entry(journal, value.add_hash),
        admin,
        mint_tip=mint,
    )
    document = json.loads(value.target.read_bytes())
    assert document["core_signin_session_id"] == start.session_id
    assert document["signin_admin_record_hash"] == admin.record_hash
    assert document["account_add_record_hash"] == value.add_hash
    assert document["account_id"] == value.start.account_id
    assert receipt.context_sha256 == hashlib.sha256(value.target.read_bytes()).hexdigest()
    assert value.target.lstat().st_nlink == 1
    return {
        "outcome": "RETIRED_AND_PUBLISHED",
        "new_session_id": start.session_id,
        "new_signin_admin_hash": admin.record_hash,
        "target_after": _snapshot(value.target),
    }


def _restart_guard(
    journal: BrainJournal,
    clock: ManualClock,
    value: LoginInput,
    guard: str,
) -> dict[str, object]:
    before = _files(value.target)
    identifier = "sgn_" + "0" * 26 if guard == "wrong-session" else value.start.session_id
    assert guard != "wrong-session" or identifier != value.start.session_id
    with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
        context.AccountContextPublisher(journal, clock, IdentityData()).retire_login(P, identifier)
    assert _files(value.target) == before
    start, admin, mint = _new_explicit_login(journal, clock, value)
    # A distinct fresh publisher must also refuse replacement, not merely a failed-owner latch.
    with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
        context.AccountContextPublisher(journal, clock, IdentityData()).publish_login(
            start,
            session(Channel(journal), clock),
            _entry(journal, value.add_hash),
            admin,
            mint_tip=mint,
        )
    assert _files(value.target) == before
    return {"outcome": "GUARD_HELD_UNCHANGED", "guard": guard, "files_after": before}


def _child_restart(value: LoginInput, guard: str | None, result_fd: int) -> NoReturn:
    exit_code = 0
    result: dict[str, object] = {"restart_pid": os.getpid()}
    try:
        clock = ManualClock(old.AT_NS, 123)
        with BrainJournal.open(
            value.journal_path, clock, state_digest=provider_state_digest
        ) as journal:
            assert type(_entry(journal, value.add_hash).record) is BrainAdminRecord
            assert type(_entry(journal, value.admin_hash).record) is BrainAdminRecord
            result.update(
                _restart_exact(journal, clock, value)
                if guard is None
                else _restart_guard(journal, clock, value, guard)
            )
    except RuntimeRefusedError as error:
        result.update({"outcome": "HELD", "code": error.code})
        exit_code = _HELD_EXIT
    except BaseException as error:  # noqa: BLE001 -- Never unwind parent fixture cleanup in child.
        result.update({"outcome": "UNEXPECTED", "exception_type": type(error).__name__})
        exit_code = _ERROR_EXIT
    raw = (json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    if len(raw) > _RESULT_CAP:
        os._exit(_ERROR_EXIT)
    try:
        view = memoryview(raw)
        while view:
            written = os.write(result_fd, view)
            assert 0 < written <= len(view)
            view = view[written:]
        os.close(result_fd)
    except BaseException:  # noqa: BLE001 -- A broken result pipe must not unwind parent fixtures.
        os._exit(_ERROR_EXIT)
    os._exit(exit_code)


def _read_result(descriptor: int) -> bytes:
    chunks: list[bytes] = []
    size = 0
    clock = SystemClock()
    deadline = clock.monotonic_ns() + _TIMEOUT_NS
    while size <= _RESULT_CAP:
        remaining = deadline - clock.monotonic_ns()
        assert remaining > 0, "restart result deadline"
        assert select.select([descriptor], [], [], remaining / NS_PER_S)[0]
        data = os.read(descriptor, _RESULT_CAP + 1 - size)
        if not data:
            return b"".join(chunks)
        chunks.append(data)
        size += len(data)
    raise AssertionError("restart result exceeds fixture cap")


def _restart(value: LoginInput, guard: str | None) -> tuple[int, dict[str, object]]:
    read_fd, write_fd = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(read_fd)
        _child_restart(value, guard, write_fd)
    os.close(write_fd)
    alive = pid
    try:
        raw = _read_result(read_fd)
        assert 0 < len(raw) <= _RESULT_CAP
        status = _wait(pid)
        alive = 0
        assert os.WIFEXITED(status)
        result = json.loads(raw)
        assert result["restart_pid"] == pid
        return os.WEXITSTATUS(status), result
    finally:
        if alive:
            _stop(alive)
        os.close(read_fd)


def _emit(root: Path, proof: dict[str, object]) -> None:
    proof["directory_profile"] = "OWNED_TEST_UID_DATA"
    proof["production_core1001_ro_p0_or_delivery_proof"] = False
    raw = json.dumps(proof, sort_keys=True, separators=(",", ":"))
    (root / "ir14-synthetic-proof.json").write_text(raw + "\n", encoding="utf-8")
    print("IR14_CAUSAL_PROOF " + raw, flush=True)  # noqa: T201 -- Synthetic metadata only; retain actual failing causal facts in native raw log.


def test_login_publication_crash_exact_retirement_allows_later_journaled_session(
    files: Path,
    tmp_path: Path,
) -> None:
    value = _prepare(tmp_path, files)
    proof = _crash(value)
    exit_code, restarted = _restart(value, None)
    assert restarted["restart_pid"] != proof["publisher_pid"]
    proof.update({"case": "exact-retirement", "restart_exit": exit_code, "restart": restarted})
    _emit(tmp_path, proof)
    assert exit_code == 0, restarted
    assert restarted["outcome"] == "RETIRED_AND_PUBLISHED"


@pytest.mark.parametrize("guard", ["wrong-session", "foreign-alias", "corrupt"])
def test_login_crash_restart_preserves_guarded_permit_and_refuses_replacement(
    files: Path,
    tmp_path: Path,
    guard: str,
) -> None:
    value = _prepare(tmp_path, files)
    proof = _crash(value)
    if guard == "foreign-alias":
        # An unowned alias that looks like a historical publisher temp is still
        # foreign. Recovery must not infer ownership from this filename pattern.
        alias = value.target.parent / f".account.{proof['publisher_pid']}.1"
        if alias.exists():
            alias = value.target.parent / f".account.{proof['publisher_pid']}.2"
        assert not alias.exists()
        os.link(value.target, alias)
    elif guard == "corrupt":
        document = json.loads(value.target.read_bytes())
        document["signin_admin_record_hash"] = "not-a-digest"
        value.target.chmod(0o600)
        value.target.write_text(
            json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        value.target.chmod(0o444)
    before = _files(value.target)
    exit_code, restarted = _restart(value, guard)
    assert restarted["restart_pid"] != proof["publisher_pid"]
    proof.update({"case": guard, "restart_exit": exit_code, "restart": restarted})
    _emit(tmp_path, proof)
    assert exit_code == 0, restarted
    assert restarted["outcome"] == "GUARD_HELD_UNCHANGED"
    assert _files(value.target) == before
