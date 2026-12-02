"""Actual file identity and deadline controls for the owned IMAGE output."""

from __future__ import annotations

import hashlib
import os
from typing import TYPE_CHECKING

import pytest
from scripts import linux_p6_image_subject as subject
from scripts import linux_si9_root_control as control

if TYPE_CHECKING:
    from pathlib import Path


def test_archive_receipt_uses_actual_owned_file_and_original_timer(tmp_path: Path) -> None:
    archive = tmp_path / "p6-image.tar"
    data = b"public-image-archive\x00" * 1024
    archive.write_bytes(data)
    timer, writer = os.pipe()
    try:
        result = subject._archive_receipt(control, timer, archive)
    finally:
        os.close(timer)
        os.close(writer)
    assert result == {
        "name": "p6-image.tar",
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
    }
    assert archive.stat().st_mode & 0o777 == 0o444
    assert archive.read_bytes() == data


def test_image_measurement_names_the_actual_kernel_and_scratch_views(tmp_path: Path) -> None:
    point = subject._measurement(tmp_path)
    assert point["load_scope"] == "kernel_getloadavg"
    assert point["memory_scope"] == "proc_meminfo"
    assert point["disk_scope"] == "owned_scratch_statvfs"
    load = point["load"]
    memory = point["memory_available_bytes"]
    disk = point["disk_available_bytes"]
    assert isinstance(load, list)
    assert len(load) == 3
    assert type(memory) is int
    assert memory > 0
    assert type(disk) is int
    assert disk >= 0


@pytest.mark.parametrize("kind", ["symlink", "hardlink"])
def test_archive_receipt_refuses_linked_output(tmp_path: Path, kind: str) -> None:
    original = tmp_path / "original"
    original.write_bytes(b"public")
    archive = tmp_path / "p6-image.tar"
    if kind == "symlink":
        archive.symlink_to(original)
    else:
        os.link(original, archive)
    timer, writer = os.pipe()
    try:
        with pytest.raises((OSError, RuntimeError)):
            subject._archive_receipt(control, timer, archive)
    finally:
        os.close(timer)
        os.close(writer)
    assert original.read_bytes() == b"public"


def test_archive_receipt_rejects_replaced_path_after_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = tmp_path / "p6-image.tar"
    archive.write_bytes(b"first")
    replacement = tmp_path / "replacement"
    replacement.write_bytes(b"second")
    original_hash = control._derivative_hash

    def replace_after_hash(fd: int, timer: int, limit: int) -> tuple[str, int]:
        result = original_hash(fd, timer, limit)
        replacement.replace(archive)
        return result

    monkeypatch.setattr(control, "_derivative_hash", replace_after_hash)
    timer, writer = os.pipe()
    try:
        with pytest.raises(RuntimeError, match="IMAGE output changed"):
            subject._archive_receipt(control, timer, archive)
    finally:
        os.close(timer)
        os.close(writer)
    assert archive.read_bytes() == b"second"


def test_archive_receipt_does_not_accept_expired_timer(tmp_path: Path) -> None:
    archive = tmp_path / "p6-image.tar"
    archive.write_bytes(b"public")
    timer, writer = os.pipe()
    os.write(writer, b"x")
    try:
        with pytest.raises(control.ControlError):
            subject._archive_receipt(control, timer, archive)
    finally:
        os.close(timer)
        os.close(writer)
    assert archive.read_bytes() == b"public"


def test_archive_receipt_refuses_above_actual_raw_scan_limit(tmp_path: Path) -> None:
    archive = tmp_path / "p6-image.tar"
    with archive.open("wb") as stream:
        stream.truncate(4 * 1024 * 1024 * 1024 + 1)
    timer, writer = os.pipe()
    try:
        with pytest.raises(RuntimeError, match="IMAGE output identity refused"):
            subject._archive_receipt(control, timer, archive)
    finally:
        os.close(timer)
        os.close(writer)
    assert archive.stat().st_size == 4 * 1024 * 1024 * 1024 + 1
