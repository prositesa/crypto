"""Linux kernel FD controls for the public-only Root publication boundary."""

from __future__ import annotations

import fcntl
import os

import pytest

from trader_safebox.attestd import root_publish
from trader_safebox.attestd.export_owner import ExportOwnerError


def test_unsealed_public_reply_is_refused_without_rewriting_its_contents() -> None:
    descriptor = os.memfd_create("unsealed-public-reply", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        os.write(descriptor, b"{}\n")
        with pytest.raises(ExportOwnerError, match="EXPORT_PUBLIC_REPLY_FD_REFUSED"):
            root_publish._reply(descriptor)
        assert os.pread(descriptor, 8, 0) == b"{}\n"
    finally:
        os.close(descriptor)


@pytest.mark.parametrize("raw", [b"{}\n", b'{"format":"wrong"}\n'])
def test_kernel_seals_do_not_turn_incomplete_public_data_into_a_signed_export(raw: bytes) -> None:
    descriptor = os.memfd_create("sealed-public-data", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        os.write(descriptor, raw)
        fcntl.fcntl(
            descriptor,
            fcntl.F_ADD_SEALS,
            fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL,
        )
        with pytest.raises(ExportOwnerError, match="EXPORT_PUBLIC_REPLY_REFUSED"):
            root_publish._reply(descriptor)
        with pytest.raises(PermissionError, match=r"\[Errno 1\]"):
            os.pwrite(descriptor, b"x", 0)
        assert os.pread(descriptor, 65536, 0) == raw
    finally:
        os.close(descriptor)


def test_actual_non_root_process_cannot_publish_any_path() -> None:
    if os.getresuid() == (0, 0, 0):
        pytest.skip("This negative control requires an actual non-Root Linux process")
    with pytest.raises(ExportOwnerError, match="EXPORT_PUBLIC_ROOT_REQUIRED"):
        root_publish.publish((-1, -1, -1, -1))
