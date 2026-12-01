"""Public INPUT verification under the existing protected deadline."""

from __future__ import annotations

import hashlib
import os
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest
from scripts import linux_p6_engine_artifacts as artifact
from scripts import linux_si9_root_control as control

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path


@contextmanager
def _deadline() -> Iterator[tuple[int, int]]:
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
    try:
        yield read_fd, write_fd
    finally:
        os.close(read_fd)
        os.close(write_fd)


@pytest.fixture
def public_input(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # Small public test DATA exercises the production stream and pin checks.
    data = b"p6-public-engine-fixture" * 5_000
    path = tmp_path / "public-engine"
    path.write_bytes(data)
    monkeypatch.setattr(
        artifact, "_PINS", {"engine": (len(data), hashlib.sha256(data).hexdigest())}
    )
    return path


def test_exact_public_input_is_streamed_without_consuming_owner_fd(public_input: Path) -> None:
    with public_input.open("rb") as stream, _deadline() as (timer, _):
        stream.seek(7)
        artifact.verify_input(control, stream.fileno(), timer, "engine")
        assert stream.tell() == 7
        assert os.fstat(stream.fileno()).st_size == public_input.stat().st_size


@pytest.mark.parametrize("change", ["changed", "truncated", "unknown_kind"])
def test_changed_or_unapproved_public_input_is_refused(public_input: Path, change: str) -> None:
    if change == "changed":
        data = public_input.read_bytes()
        public_input.write_bytes(bytes([data[0] ^ 1]) + data[1:])
    elif change == "truncated":
        public_input.write_bytes(b"short")
    with public_input.open("rb") as stream, _deadline() as (timer, _):
        with pytest.raises(artifact.ArtifactError):
            artifact.verify_input(
                control, stream.fileno(), timer, "other" if change == "unknown_kind" else "engine"
            )
        assert os.fstat(stream.fileno()).st_size == public_input.stat().st_size


def test_expired_original_deadline_refuses_without_closing_owner_fd(public_input: Path) -> None:
    with public_input.open("rb") as stream, _deadline() as (timer, signal):
        os.write(signal, b"x")
        with pytest.raises(control.ControlError, match="SBOX_ROLE_DEADLINE_EXPIRED"):
            artifact.verify_input(control, stream.fileno(), timer, "engine")
        assert os.fstat(stream.fileno()).st_size == public_input.stat().st_size
