"""Actual Git blob equivalence and malformed batch retirement controls."""

from __future__ import annotations

import subprocess
import sys
import threading
from typing import TYPE_CHECKING, Any, cast

import pytest
from scripts import linux_gate as gate

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from pathlib import Path
    from typing import IO


def test_batch_matches_literal_git_blobs_including_repeated_oid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True, capture_output=True)
    contents = (b"binary\0content\n", b"second content")
    oids = [
        subprocess.run(
            ["git", "-C", str(tmp_path), "hash-object", "-w", "--stdin"],
            input=content,
            check=True,
            capture_output=True,
        )
        .stdout.decode("ascii")
        .strip()
        for content in contents
    ]
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    rows = (("a", "100644", oids[0]), ("b", "100644", oids[1]), ("c", "100644", oids[0]))
    assert gate._public_git_batch(rows) == {"a": contents[0], "b": contents[1], "c": contents[0]}


_MALFORMED_CHILD = r"""
import sys
mode = sys.argv[1]
oid = sys.stdin.buffer.readline().strip()
out = sys.stdout.buffer
if mode == 'header':
    out.write(oid + b' commit 3\nabc\n')
elif mode == 'size':
    out.write(oid + b' blob 33554433\n')
elif mode == 'short':
    out.write(oid + b' blob 4\nx')
elif mode == 'oid':
    out.write(oid + b' blob 1\nx\n')
elif mode == 'stderr':
    sys.stderr.buffer.write(b'e' * 131072)
    sys.stderr.buffer.flush()
    out.write(oid + b' commit 3\nabc\n')
out.flush()
"""
compile(_MALFORMED_CHILD, "<p6-git-batch-malformed>", "exec")


@pytest.mark.parametrize("mode", ["header", "size", "short", "oid", "stderr"])
def test_invalid_frames_refuse_and_retire_child(mode: str, monkeypatch: pytest.MonkeyPatch) -> None:
    original = subprocess.Popen
    children: list[subprocess.Popen[bytes]] = []

    def spawn(_argv: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        child = original([sys.executable, "-c", _MALFORMED_CHILD, mode], **kwargs)
        children.append(child)
        return child

    monkeypatch.setattr(gate.subprocess, "Popen", spawn)
    with pytest.raises(gate.InfraError):
        gate._public_git_batch((("test", "100644", "a" * 40),))
    assert len(children) == 1
    assert children[0].poll() is not None


@pytest.mark.parametrize("reason", ["cancel", "timeout"])
def test_interruption_retires_the_held_git_process(
    reason: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = subprocess.Popen
    children: list[subprocess.Popen[bytes]] = []

    class InterruptedReader:
        def __init__(self, stream: IO[bytes]) -> None:
            self.stream = stream

        def readline(self, _limit: int) -> bytes:
            if reason == "cancel":
                raise KeyboardInterrupt
            raise subprocess.TimeoutExpired("git", FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

        def close(self) -> None:
            self.stream.close()

    def spawn(_argv: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        child = original([sys.executable, "-c", "import signal; signal.pause()"], **kwargs)
        child.stdout = cast("IO[bytes]", InterruptedReader(cast("IO[bytes]", child.stdout)))
        children.append(child)
        return child

    monkeypatch.setattr(gate.subprocess, "Popen", spawn)
    exception = KeyboardInterrupt if reason == "cancel" else subprocess.TimeoutExpired
    with pytest.raises(exception):
        gate._public_git_batch((("test", "100644", "a" * 40),))
    assert len(children) == 1
    assert children[0].poll() is not None


def test_join_failure_preserves_error_and_still_closes_stderr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_popen = subprocess.Popen
    original_join = threading.Thread.join
    children: list[subprocess.Popen[bytes]] = []

    def spawn(argv: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        child = original_popen(argv, **kwargs)
        children.append(child)
        return child

    def failed_join(thread: threading.Thread, *args: Any, **kwargs: Any) -> None:
        original_join(thread, *args, **kwargs)
        if thread.name == "public-git-stderr":
            raise RuntimeError("synthetic join failure")

    monkeypatch.setattr(gate.subprocess, "Popen", spawn)
    monkeypatch.setattr(threading.Thread, "join", failed_join)
    try:
        with pytest.raises(BaseExceptionGroup, match="public Git batch retirement") as caught:
            gate._public_git_batch(())
        assert any(str(error) == "synthetic join failure" for error in caught.value.exceptions)
        assert len(children) == 1
        stderr = cast("IO[bytes]", children[0].stderr)
        assert stderr.closed
    finally:
        for child in children:
            if child.stderr is not None and not child.stderr.closed:
                child.stderr.close()
