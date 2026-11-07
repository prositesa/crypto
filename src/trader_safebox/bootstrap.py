"""IMAGE bootstrap entry: native1010 key custody and maintenance ONLY.

This is neither initialization nor active-slot approval. Even valid existing private
files cannot select normal serve here. The original tvk1 parser owns FIFO3.
"""

from __future__ import annotations

import fcntl
import os
import stat
import sys
from contextlib import suppress
from pathlib import Path

from trader_safebox import sbx
from trader_safebox.vault.clock import SystemClock
from trader_safebox.vault.import_legacy import ImportOwner
from trader_safebox.vault.vaultkey import read_key_intake

_UID = 1010
_FD = 3
_STATUS_LIMIT = 65536


def _native_process() -> None:
    if (
        sys.platform != "linux"
        or os.getresuid() != (_UID, _UID, _UID)
        or os.getresgid() != (_UID, _UID, _UID)
        or os.getgroups()
    ):
        raise ValueError("sbox bootstrap process refused")
    with Path("/proc/self/status").open("rb") as stream:
        status = stream.read(_STATUS_LIMIT + 1)
    if len(status) > _STATUS_LIMIT:
        raise ValueError("sbox bootstrap process refused")
    rows = {}
    for line in status.splitlines():
        key, separator, value = line.partition(b":")
        if separator:
            if key in rows:
                raise ValueError("sbox bootstrap process refused")
            rows[key] = value.strip()
    if rows.get(b"NoNewPrivs") != b"1" or any(
        rows.get(name) != b"0000000000000000"
        for name in (b"CapInh", b"CapPrm", b"CapEff", b"CapBnd", b"CapAmb")
    ):
        raise ValueError("sbox bootstrap process refused")
    info = os.fstat(_FD)
    if (
        not stat.S_ISFIFO(info.st_mode)
        or (info.st_uid, info.st_gid, info.st_nlink, stat.S_IMODE(info.st_mode))
        != (_UID, _UID, 1, 0o600)
        or fcntl.fcntl(_FD, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY
    ):
        raise ValueError("sbox bootstrap key transport refused")


def main() -> int:
    intake = None
    owner = None
    owned_fd = True
    try:
        if len(sys.argv) != 1:
            return 78
        _native_process()
        owned_fd = False  # The existing parser owns/closes this exact descriptor on every path.
        intake = read_key_intake(_FD)
        # Missing/malformed keys never authorize normal mode or private state creation.
        owner = ImportOwner(intake, SystemClock())
        return sbx.bootstrap_maintenance(import_owner=owner)
    except (OSError, ValueError):
        return 78
    finally:
        try:
            if owner is not None:
                owner.close()
        finally:
            if intake is not None:
                for key in (intake.current, intake.next):
                    if key is not None:
                        key.wipe()
            if owned_fd:
                with suppress(OSError):
                    os.close(_FD)


if __name__ == "__main__":
    raise SystemExit(main())
