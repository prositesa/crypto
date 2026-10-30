"""Boot UUID goldens; equality never labels a reboot as a power cut."""

from pathlib import Path

import pytest

from trader.sys.power.boot import read_boot_id, same_boot, valid_boot_id

BOOT_A = "123e4567-e89b-12d3-a456-426614174000"
BOOT_B = "123e4567-e89b-12d3-a456-426614174001"


def test_boot_classification_equality_goldens() -> None:
    assert same_boot(BOOT_A, BOOT_A)
    assert not same_boot(BOOT_A, BOOT_B)


def test_read_boot_id_accepts_the_linux_proc_shape(tmp_path: Path) -> None:
    source = tmp_path / "boot_id"
    source.write_bytes(f"{BOOT_A}\n".encode("ascii"))
    assert read_boot_id(source) == BOOT_A


@pytest.mark.parametrize("bad", ["", "not-a-uuid", BOOT_A.upper(), f"{BOOT_A}\r", 1, None])
def test_invalid_boot_ids_are_refused(bad: object) -> None:
    with pytest.raises(ValueError, match="boot UUID"):
        valid_boot_id(bad)


def test_read_boot_id_refuses_oversized_and_non_ascii_input(tmp_path: Path) -> None:
    source = tmp_path / "boot_id"
    source.write_bytes(b"x" * 129)
    with pytest.raises(ValueError, match="size bound"):
        read_boot_id(source)
    source.write_bytes(b"\xff")
    with pytest.raises(ValueError, match="ASCII"):
        read_boot_id(source)
