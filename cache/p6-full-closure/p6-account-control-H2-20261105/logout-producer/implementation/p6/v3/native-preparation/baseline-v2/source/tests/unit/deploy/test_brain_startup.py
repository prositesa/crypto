# ruff: noqa: INP001
"""IMAGE parser/custody controls; no fabricated root or uid1120 positive evidence."""

import json
import os
import shutil
import signal
import socket
import stat
import sys
import tempfile
from contextlib import suppress
from pathlib import Path

import pytest
from deploy.router import brain_spawn_helper as helper
from deploy.router import brain_startup as image

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import spec_of


@pytest.mark.parametrize(
    ("provider", "observed", "version"),
    [
        ("claude_cli", b"2.1.292 (Claude Code)\n", "2.1.292"),
        ("agy_cli", b"1.3.5\n", "1.3.5"),
        ("codex_cli", b"codex-cli 0.162.1\n", "0.162.1"),
        ("grok_cli", b"grok 1.0.52 (abcdef)\n", "1.0.52"),
    ],
)
def test_version_is_extracted_from_actual_bytes_and_patterns_match_l0(
    provider: str, observed: bytes, version: str
) -> None:
    assert image.parse_version(provider, observed) == version
    assert image._VERSION_PATTERNS[provider] == spec_of(ProviderId(provider)).version_regex


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"2.1.292",
        b"99.0.0 (Other Tool)",
        b"2.1.292 (Claude Code)\nextra",
        b"\xff",
        b"x" * 65537,
    ],
)
def test_no_desired_version_is_invented_for_missing_wrong_or_extra_output(raw: bytes) -> None:
    with pytest.raises(image.StartupHeldError, match="CLI_VERSION_UNOBSERVED"):
        image.parse_version("claude_cli", raw)


def test_an_actual_different_version_stays_different_until_policy_rejects_it() -> None:
    assert image.parse_version("claude_cli", b"99.0.0 (Claude Code)") == "99.0.0"


def test_native_nonroot_peer_cannot_impersonate_the_helper_and_receives_no_request() -> None:
    assert os.geteuid() != 0
    left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        right.settimeout(0.0)
        with pytest.raises(image.StartupHeldError, match="HELPER_ROOT_PEER_REQUIRED"):
            image._authenticate(left)
        with pytest.raises(BlockingIOError):
            right.recv(1)
    finally:
        left.close()
        right.close()


def test_actual_root_and_uid1120_are_required_before_any_production_connection(
    tmp_path: Path,
) -> None:
    assert os.geteuid() not in {0, 1120}
    with pytest.raises(image.StartupHeldError, match="IMAGE_ROOT_REQUIRED"):
        image.observe(
            tmp_path, "claude_cli", "sonnet", timeout_ms=1, frame_timeout_ms=1, cleanup_timeout_ms=1
        )
    with pytest.raises(image.StartupHeldError, match="ACTUAL_ATTESTD_UID_REQUIRED"):
        image._helper_version(b"{}", 1, 1, 1)


@pytest.mark.parametrize("limit", [0, -1, True, 300001])
def test_missing_or_unbounded_native_probe_limits_stay_held(limit: int) -> None:
    with pytest.raises(image.StartupHeldError, match="FINITE_STARTUP_LIMIT_REQUIRED"):
        image._limit(limit)


@pytest.mark.parametrize(
    "terminal",
    [
        None,
        helper.Exit("EXITED", 256, 1, "COMPLETE", 1),
        helper.Exit("TIMEOUT", 0, 1, "COMPLETE", 1),
        helper.Exit("EXITED", 0, 1, "FAILED", 1),
        helper.Exit("EXITED", 9, 1, "COMPLETE", 1),
    ],
)
def test_eof_failure_or_missing_cleanup_is_not_a_version_observation(
    terminal: helper.Exit | None,
) -> None:
    with pytest.raises(image.StartupHeldError, match="VERSION_HELPER_COMPLETION_REQUIRED"):
        image._completed(terminal)


def test_actual_clean_raw_status_is_the_only_completion_shape_admitted() -> None:
    image._completed(helper.Exit("EXITED", 0, 1, "COMPLETE", 1))


def test_forged_mediator_payload_does_not_substitute_for_measured_output() -> None:
    with pytest.raises(image.StartupHeldError, match="VERSION_MEDIATOR_FAILED"):
        image._decode_mediator(b'{"stdout":"322e31","stderr":"","trusted":true}', 0)
    with pytest.raises(image.StartupHeldError, match="VERSION_MEDIATOR_FAILED"):
        image._decode_mediator(b'{"stdout":"322e31","stderr":""}', 256)


def test_termination_reaps_the_actual_owned_child_instead_of_one_wnohang_probe() -> None:
    pid = os.fork()
    if pid == 0:
        signal.pause()
        os._exit(0)
    try:
        image._reap_owned(pid, 1000)
        assert pid not in image.pending_children()
        with pytest.raises(ChildProcessError):
            os.waitpid(pid, os.WNOHANG)
    finally:
        with suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
        with suppress(ChildProcessError):
            os.waitpid(pid, 0)


def test_unconfirmed_owned_child_is_retained_as_held_cleanup_debt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Synthetic failed wait sequence, not a native cleanup or UID receipt."""

    class Clock:
        def __init__(self) -> None:
            self.value = 0

        def monotonic_ns(self) -> int:
            self.value += 1_000_000
            return self.value

    pid = 1234567
    monkeypatch.setattr(helper, "MonotonicClock", Clock)
    monkeypatch.setattr(os, "waitpid", lambda _pid, _flags: (0, 0))
    monkeypatch.setattr(os, "kill", lambda _pid, _signal: None)
    try:
        with pytest.raises(image.StartupHeldError, match="VERSION_MEDIATOR_CLEANUP_UNCONFIRMED"):
            image._reap_owned(pid, 1)
        assert pid in image.pending_children()
    finally:
        image._UNREAPED.discard(pid)


def test_observation_publisher_refuses_actual_nonroot_ancestry_before_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert os.geteuid() != 0
    assert tmp_path.lstat().st_uid == os.geteuid()
    observations = tmp_path / "startup"
    monkeypatch.setattr(image, "OBSERVATIONS", observations)
    with pytest.raises(helper.HelperError, match=r"^unprotected IMAGE ancestor$"):
        image._publish("claude_cli", {"fixture": "nonroot must not publish"})
    assert not observations.exists()


_REFRESH_CASES = ("read", "content", "mode", "inode", "symlink", "removed")
_RUNNER_UID = 1131


def _refresh_stat(details: os.stat_result) -> dict[str, int]:
    # Actual observations only: atime is recorded separately from every custody/write field.
    return {
        "dev": details.st_dev,
        "ino": details.st_ino,
        "uid": details.st_uid,
        "gid": details.st_gid,
        "mode": details.st_mode,
        "nlink": details.st_nlink,
        "size": details.st_size,
        "mtime_ns": details.st_mtime_ns,
        "ctime_ns": details.st_ctime_ns,
        "atime_ns": details.st_atime_ns,
    }


def _read_observation_as_runner(path: Path, expected: bytes) -> int:
    """A real unprivileged reader; never a provider CLI or fabricated stat/UID."""
    pid = os.fork()
    if pid == 0:
        try:
            os.setgroups([])
            os.setgid(_RUNNER_UID)
            os.setuid(_RUNNER_UID)
            if os.getuid() != _RUNNER_UID or os.geteuid() != _RUNNER_UID:
                os._exit(2)
            if path.read_bytes() != expected:
                os._exit(3)
        except OSError:
            os._exit(4)
        os._exit(0)
    waited, status = os.waitpid(pid, 0)
    assert waited == pid
    assert status == 0
    return status


def _interleave_refresh(
    target: Path, case: str, staged: os.stat_result, old_bytes: bytes, evidence: dict[str, object]
) -> os.stat_result | None:
    assert target.lstat() == staged
    if case == "read":
        evidence["reader_uid"] = _RUNNER_UID
        evidence["reader_wait_status"] = _read_observation_as_runner(target, old_bytes)
    elif case == "content":
        target.chmod(0o644)
        with target.open("ab") as stream:
            stream.write(b" ")  # Valid JSON whitespace; original mode is restored.
        target.chmod(0o444)
    elif case == "mode":
        target.chmod(0o400)
    elif case == "inode":
        replacement = target.parent / "replacement-fixture.json"
        replacement.write_bytes(old_bytes)
        replacement.chmod(0o444)
        os.utime(replacement, ns=(0, staged.st_mtime_ns))
        replacement.replace(target)
    elif case == "symlink":
        sentinel = target.parent / "sentinel-fixture.json"
        sentinel.write_bytes(old_bytes)
        sentinel.chmod(0o444)
        target.unlink()
        target.symlink_to(sentinel)
    else:
        assert case == "removed"
        target.unlink()
    after = None if case == "removed" else target.lstat()
    evidence["interleaved"] = None if after is None else _refresh_stat(after)
    return after


def _check_refresh_interleaving(
    case: str, staged: os.stat_result, after: os.stat_result | None
) -> None:
    if case == "read":
        assert after is not None
        assert after.st_atime_ns > staged.st_atime_ns
        before_fields = _refresh_stat(staged)
        after_fields = _refresh_stat(after)
        del before_fields["atime_ns"], after_fields["atime_ns"]
        assert before_fields == after_fields
    elif case == "content":
        assert after is not None
        assert after.st_size == staged.st_size + 1
        assert after.st_mode == staged.st_mode
        assert after.st_ino == staged.st_ino
    elif case == "mode":
        assert after is not None
        assert stat.S_IMODE(after.st_mode) == 0o400
        assert after.st_size == staged.st_size
        assert after.st_ino == staged.st_ino
    elif case == "inode":
        assert after is not None
        assert after.st_ino != staged.st_ino
        assert after.st_size == staged.st_size
        assert after.st_mode == staged.st_mode
        assert after.st_mtime_ns == staged.st_mtime_ns
    elif case == "symlink":
        assert after is not None
        assert stat.S_ISLNK(after.st_mode)
    else:
        assert after is None


def _check_refreshed_target(
    target: Path, case: str, old_bytes: bytes, new_bytes: bytes, evidence: dict[str, object]
) -> None:
    if case == "read":
        assert target.read_bytes() == new_bytes
        refreshed = target.lstat()
        assert refreshed.st_uid == refreshed.st_gid == 0
        assert stat.S_IMODE(refreshed.st_mode) == 0o444
        assert refreshed.st_nlink == 1
        evidence["refreshed"] = _refresh_stat(refreshed)
    elif case == "removed":
        assert not target.exists()
    elif case == "symlink":
        assert target.is_symlink()
        assert (target.parent / "sentinel-fixture.json").read_bytes() == old_bytes
    else:
        assert target.read_bytes() == old_bytes + (b" " if case == "content" else b"")


def _native_observation_refresh(root: Path, case: str, evidence: dict[str, object]) -> None:
    """Test the publisher leaf with synthetic JSON and real Linux root metadata."""
    provider = "claude_cli"
    previous: dict[str, object] = {"fixture": "previous observation"}
    successor: dict[str, object] = {"fixture": "refreshed observation"}
    old_bytes = image._canonical(previous)
    new_bytes = image._canonical(successor)
    observations = root / "startup"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(image, "OBSERVATIONS", observations)
        target = image._publish(provider, previous)
        assert target.read_bytes() == old_bytes
        original = target.lstat()
        os.utime(target, ns=(0, original.st_mtime_ns))
        staged = target.lstat()
        assert staged.st_uid == staged.st_gid == 0
        assert stat.S_IMODE(staged.st_mode) == 0o444
        assert staged.st_nlink == 1
        assert staged.st_atime_ns == 0
        assert staged.st_mtime_ns == original.st_mtime_ns
        evidence.update({"old_bytes_hex": old_bytes.hex(), "new_bytes_hex": new_bytes.hex()})
        evidence["before"] = _refresh_stat(staged)
        write_all = image._write_all
        scheduled = False

        def write_then_interleave(descriptor: int, data: bytes) -> None:
            nonlocal scheduled
            write_all(descriptor, data)  # The temporary successor is really written.
            assert not scheduled
            scheduled = True
            after = _interleave_refresh(target, case, staged, old_bytes, evidence)
            _check_refresh_interleaving(case, staged, after)

        patch.setattr(image, "_write_all", write_then_interleave)
        if case == "read":
            # Success is the oracle. A refusal by the old full-stat comparison is a RED.
            assert image._publish(provider, successor) == target
        else:
            with pytest.raises(image.StartupHeldError, match=r"^OBSERVATION_TARGET_CHANGED$"):
                image._publish(provider, successor)
        _check_refreshed_target(target, case, old_bytes, new_bytes, evidence)
        assert scheduled is True
        assert not list(observations.glob("." + provider + ".*"))


def _native_observation_refresh_main(case: str) -> None:
    if sys.platform != "linux" or os.getuid() != 0 or os.geteuid() != 0:
        raise RuntimeError("ROOT_OBSERVATION_INFRA: actual Linux root required")
    if case not in _REFRESH_CASES:
        raise RuntimeError("explicit observation refresh fixture case required")
    root = Path(tempfile.mkdtemp(prefix="brain-observation-fixture-", dir="/run"))
    root.chmod(0o755)
    evidence: dict[str, object] = {}
    passed = removed = False
    try:
        _native_observation_refresh(root, case, evidence)
        passed = True
    finally:
        try:
            shutil.rmtree(root)
            removed = True
        finally:
            print(  # noqa: T201 - explicit synthetic root-native fixture result.
                json.dumps(
                    {
                        "status": (
                            "ROOT_OBSERVATION_REFRESH_PASS"
                            if passed and removed
                            else "ROOT_OBSERVATION_REFRESH_FAILED"
                        ),
                        "case": case,
                        "controls": ["actual_root_observation_refresh_" + case],
                        "evidence": evidence,
                        "fixture_removed": removed,
                        "production_release_accepted": False,
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--root-native-observation-refresh":
        raise RuntimeError("explicit --root-native-observation-refresh <case> required")
    _native_observation_refresh_main(sys.argv[2])
