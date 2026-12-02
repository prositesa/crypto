"""Public INPUT verification under the existing protected deadline."""

from __future__ import annotations

import hashlib
import io
import os
import tarfile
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


def _fixture_archive(*, symlink: bool = False) -> tuple[bytes, dict[str, bytes]]:
    members = {"docker": b"client-public" * 1000, "dockerd": b"daemon-public" * 2000}
    memory = io.BytesIO()
    with tarfile.open(fileobj=memory, mode="w:gz") as bundle:
        root = tarfile.TarInfo("docker/")
        root.type = tarfile.DIRTYPE
        bundle.addfile(root)
        for name, data in members.items():
            entry = tarfile.TarInfo("docker/" + name)
            if symlink and name == "docker":
                entry.type = tarfile.SYMTYPE
                entry.linkname = "../foreign"
                bundle.addfile(entry)
            else:
                entry.size = len(data)
                bundle.addfile(entry, io.BytesIO(data))
    return memory.getvalue(), members


@pytest.mark.parametrize("symlink", [False, True])
def test_streamed_engine_unpack_checks_actual_owned_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, symlink: bool
) -> None:
    archive, members = _fixture_archive(symlink=symlink)
    monkeypatch.setattr(
        artifact, "_PINS", {"engine": (len(archive), hashlib.sha256(archive).hexdigest())}
    )
    monkeypatch.setattr(
        artifact,
        "_ENGINE_MEMBERS",
        {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in members.items()},
    )
    source = tmp_path / "archive"
    source.write_bytes(archive)
    destination = tmp_path / "owned"
    destination.mkdir()
    directory = os.open(destination, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with source.open("rb") as stream, _deadline() as (timer, _):
            stream.seek(3)
            if symlink:
                with pytest.raises(artifact.ArtifactError, match="member refused"):
                    artifact.unpack_engine(control, stream.fileno(), timer, directory)
                assert list(destination.iterdir()) == []
            else:
                artifact.unpack_engine(control, stream.fileno(), timer, directory)
                assert {entry.name for entry in destination.iterdir()} == set(members)
                for name, expected in members.items():
                    path = destination / name
                    assert path.read_bytes() == expected
                    assert path.stat().st_mode & 0o777 == 0o500
            assert stream.tell() == 3
    finally:
        os.close(directory)


def test_streamed_plugin_is_pinned_and_executable(
    public_input: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    size, pin = artifact._PINS["engine"]
    monkeypatch.setattr(artifact, "_PINS", {"buildx": (size, pin)})
    plugin_dir = tmp_path / "plugins"
    plugin_dir.mkdir()
    directory = os.open(plugin_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with public_input.open("rb") as stream, _deadline() as (timer, _):
            artifact.copy_buildx(control, stream.fileno(), timer, directory)
            assert (plugin_dir / "docker-buildx").read_bytes() == public_input.read_bytes()
            assert (plugin_dir / "docker-buildx").stat().st_mode & 0o777 == 0o500
    finally:
        os.close(directory)


def test_partial_engine_unpack_refuses_before_executable_is_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive, members = _fixture_archive()
    monkeypatch.setattr(
        artifact, "_PINS", {"engine": (len(archive), hashlib.sha256(archive).hexdigest())}
    )
    pins = {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in members.items()}
    pins["dockerd"] = (len(members["dockerd"]), "0" * 64)
    monkeypatch.setattr(artifact, "_ENGINE_MEMBERS", pins)
    source = tmp_path / "archive"
    source.write_bytes(archive)
    destination = tmp_path / "owned"
    destination.mkdir()
    directory = os.open(destination, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with (
            source.open("rb") as stream,
            _deadline() as (timer, _),
            pytest.raises(artifact.ArtifactError, match="digest refused"),
        ):
            artifact.unpack_engine(control, stream.fileno(), timer, directory)
        # This private directory remains with the caller until the namespace owner
        # retires it; no partial bytes are treated as an admitted executable.
        assert {entry.name for entry in destination.iterdir()} == {"docker", "dockerd"}
    finally:
        os.close(directory)
