"""Controls for the unconnected public Git batch frame parser."""

from __future__ import annotations

import hashlib
import io
import subprocess
from typing import TYPE_CHECKING

import pytest
from scripts import linux_gate as gate

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from pathlib import Path

_LIMIT = 256 * 1024 * 1024


def _oid(body: bytes) -> str:
    return hashlib.sha1(
        b"blob " + str(len(body)).encode("ascii") + b"\0" + body,
        usedforsecurity=False,
    ).hexdigest()


def _git(repo: Path, *args: str, data: bytes | None = None) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        input=data,
        capture_output=True,
        timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
        check=True,
    )
    return result.stdout


def test_batch_frame_parser_consumes_actual_git_public_blobs_in_order(tmp_path: Path) -> None:
    """Use real Git's framing for public text, binary and the zero-length blob."""
    repo = tmp_path / "private-git"
    repo.mkdir()
    _git(repo, "init", "-q")
    bodies = (b"first public line\nsecond public line\n", bytes(range(256)) * 3, b"")
    oids = tuple(
        _git(repo, "hash-object", "-w", "--stdin", data=body).decode("ascii").strip()
        for body in bodies
    )
    assert oids == tuple(_oid(body) for body in bodies)
    command_input = b"".join(oid.encode("ascii") + b"\n" for oid in oids)
    output = _git(repo, "cat-file", "--batch", data=command_input)
    stream = io.BytesIO(output)
    remaining = _LIMIT
    for oid, body in zip(oids, bodies, strict=True):
        assert gate._read_git_batch_blob(stream, oid, remaining) == body
        remaining -= len(body)
    assert stream.read() == b""


@pytest.mark.parametrize(
    ("header", "body", "remaining"),
    [
        (b"", b"", _LIMIT),
        (b"not a header\n", b"", _LIMIT),
        (b"a" * 127 + b"\n", b"", _LIMIT),
        (b"{oid} missing\n", b"", _LIMIT),
        (b"{oid} tree 3\n", b"abc\n", _LIMIT),
        (b"{oid} blob 03\n", b"abc\n", _LIMIT),
        (b"{oid} blob -1\n", b"", _LIMIT),
        (b"{oid} blob 3 extra\n", b"abc\n", _LIMIT),
        (b"{oid} blob 3", b"abc\n", _LIMIT),
        (b"{oid} blob 33554433\n", b"", _LIMIT),
        (b"{oid} blob 3\n", b"abc\n", 2),
        (b"{oid} blob 3\n", b"ab", _LIMIT),
        (b"{oid} blob 3\n", b"abc", _LIMIT),
        (b"{oid} blob 3\n", b"abcX", _LIMIT),
        (b"{oid} blob 3\n", b"xyz\n", _LIMIT),
    ],
)
def test_batch_frame_parser_refuses_bad_or_truncated_public_frames(
    header: bytes, body: bytes, remaining: int
) -> None:
    oid = _oid(b"abc")
    stream = io.BytesIO(header.replace(b"{oid}", oid.encode("ascii")) + body)
    with pytest.raises(gate.InfraError):
        gate._read_git_batch_blob(stream, oid, remaining)


def test_batch_frame_parser_refuses_a_different_oid_and_bad_input() -> None:
    oid = _oid(b"abc")
    wrong_header = f"{'0' * 40} blob 3\n".encode("ascii")
    with pytest.raises(gate.InfraError):
        gate._read_git_batch_blob(io.BytesIO(wrong_header + b"abc\n"), oid, _LIMIT)
    for bad_oid, remaining in (("X" * 40, _LIMIT), (oid, -1), (oid, True)):
        with pytest.raises(gate.InfraError):
            gate._read_git_batch_blob(io.BytesIO(), bad_oid, remaining)
