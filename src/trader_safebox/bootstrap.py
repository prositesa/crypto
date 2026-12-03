"""IMAGE bootstrap entry: native1010 key custody, the SI9 binding verifier and selector.

This is neither initialization nor active-slot approval. Valid existing private files
alone never select normal serve: only the Root-finalized held records on slots 4/5/6
(INIT_INTENT, pins.json, INIT_BASIS) whose authenticated binding matches the existing
vault and sbox.db genesis do (``init_owner.verify_bound_state``); anything else keeps the
existing UNRESTORED maintenance with the explicit import and init owners. A matching
binding is never READY. The original tvk1 parser owns FIFO3.
"""

from __future__ import annotations

import errno
import fcntl
import os
import stat
import sys
from contextlib import suppress
from pathlib import Path

from trader_safebox import sbx
from trader_safebox.process_guard import ProcessGuardError, guard_process
from trader_safebox.vault.clock import SystemClock
from trader_safebox.vault.errors import VaultError
from trader_safebox.vault.filekeys import FileKeys, derive_intake
from trader_safebox.vault.import_legacy import ImportOwner
from trader_safebox.vault.init_owner import (
    SBOX_UID,
    TARGET,
    BoundState,
    InitOwner,
    verify_bound_state,
)
from trader_safebox.vault.process_output import ProcessOutput, install_process_output
from trader_safebox.vault.tls_owner import TlsInitOwner
from trader_safebox.vault.vaultkey import KeyIntake, read_key_intake

_UID = 1010
_FD = 3
_STATUS_LIMIT = 65536
_METADATA_FDS = (4, 5, 6)
_METADATA_MODE = 0o400
_METADATA_OWNER = (0, 0)  # root:root, the Root-held records' only owner


def _metadata_slots() -> tuple[int, int, int] | None:
    """Root's read-only metadata slots: all three, or none (the no-binding IMAGE start).

    Incomplete or foreign slots are closed and never select normal serve; the full record
    checks belong to the verifier.
    """
    present: list[int] = []
    for descriptor in _METADATA_FDS:
        try:
            info = os.fstat(descriptor)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
            continue
        present.append(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid, info.st_nlink) != (*_METADATA_OWNER, 1)
            or stat.S_IMODE(info.st_mode) != _METADATA_MODE
            or fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY
        ):
            present.append(-1)
    if not present:
        return None
    if present != list(_METADATA_FDS):
        for descriptor in present:
            if descriptor >= 0:
                with suppress(OSError):
                    os.close(descriptor)
        return None
    return _METADATA_FDS


def _bound(intake: KeyIntake, metadata: tuple[int, int, int]) -> BoundState | None:
    """The verified existing state, or None (STUCK: the existing maintenance start)."""
    keys: FileKeys | None = None
    try:
        keys = derive_intake(intake)
        return verify_bound_state(metadata, keys, state=TARGET, uid=SBOX_UID, clock=SystemClock())
    except (OSError, ValueError, VaultError):
        sys.stderr.write("SBOX_BINDING_UNVERIFIED\n")
        return None
    finally:
        keys = None
        for descriptor in metadata:
            with suppress(OSError):
                os.close(descriptor)


def _native_process() -> tuple[int, int, int] | None:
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
    guard_process()
    info = os.fstat(_FD)
    if (
        not stat.S_ISFIFO(info.st_mode)
        or (info.st_uid, info.st_gid, info.st_nlink, stat.S_IMODE(info.st_mode))
        != (_UID, _UID, 1, 0o600)
        or fcntl.fcntl(_FD, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY
    ):
        raise ValueError("sbox bootstrap key transport refused")
    return _metadata_slots()


def _start(
    intake: KeyIntake,
    metadata: tuple[int, int, int] | None,
    owner: ImportOwner,
    initializer: InitOwner,
    tls_owner: TlsInitOwner | None = None,
    *,
    setup_only: bool = False,
) -> int:
    """Normal serve only with a verified binding; every other start is the maintenance path."""
    if setup_only:
        for descriptor in metadata or ():
            os.close(descriptor)
        return sbx.bootstrap_maintenance(
            import_owner=owner, init_owner=initializer, tls_owner=tls_owner
        )
    if metadata is not None:
        bound = _bound(intake, metadata)
        if bound is not None:
            return sbx.bootstrap_bound(bound, tls_owner=tls_owner)
    return sbx.bootstrap_maintenance(
        import_owner=owner, init_owner=initializer, tls_owner=tls_owner
    )


def _close_owners(
    tls_owner: TlsInitOwner | None, initializer: InitOwner | None, owner: ImportOwner | None
) -> None:
    failures: list[BaseException] = []
    for current in (tls_owner, initializer, owner):
        if current is not None:
            try:
                current.close()
            except BaseException as error:  # noqa: BLE001 -- Attempt all independent original owners.
                failures.append(error)
    if len(failures) == 1:
        raise failures[0]
    if failures:
        raise BaseExceptionGroup("SBOX_BOOTSTRAP_OWNER_RETIREMENT_FAILED", failures)


def main() -> int:  # noqa: C901, PLR0912, PLR0915 -- One original bootstrap retains its output, key and retirement outcomes.
    intake = None
    owner = None
    initializer = None
    tls_owner = None
    output: ProcessOutput | None = None
    owned_fd = True
    owners_unretired = False
    primary: BaseException | None = None
    failures: list[BaseException] = []
    result = 78
    try:
        if tuple(sys.argv[1:]) not in {(), ("--tls-setup",)}:
            return 78
        output = install_process_output(sys.stdout, sys.stderr)
        metadata = _native_process()
        owned_fd = False  # The existing parser owns/closes this exact descriptor on every path.
        intake = read_key_intake(_FD)
        for key in (intake.current, intake.next):
            if key is not None:
                key.register_with(output.masker)
        # Missing/malformed keys never authorize normal mode or private state creation.
        owner = ImportOwner(intake, SystemClock())
        initializer = InitOwner(intake, SystemClock())
        tls_owner = TlsInitOwner(intake, SystemClock())
        result = _start(
            intake,
            metadata,
            owner,
            initializer,
            tls_owner,
            setup_only=tuple(sys.argv[1:]) == ("--tls-setup",),
        )
    except BaseException as error:  # noqa: BLE001 -- Retire independent owners before reporting the original failure.
        primary = error
        owners_unretired = sbx.bootstrap_retirement_unconfirmed(error)
    finally:
        try:
            if not owners_unretired:
                try:
                    _close_owners(tls_owner, initializer, owner)
                except BaseException as error:  # noqa: BLE001 -- Preserve primary and cleanup together.
                    failures.append(error)
                if intake is not None:
                    for key in (intake.current, intake.next):
                        if key is not None:
                            try:
                                key.wipe()
                            except BaseException as error:  # noqa: BLE001 -- Every owned key gets its independent wipe attempt.
                                failures.append(error)
        finally:
            if owned_fd:
                with suppress(OSError):
                    os.close(_FD)
    # Keep output installed: pending owners and Python's eventual exception hooks
    # still borrow its registered masker after this function returns or raises.
    if output is not None:
        try:
            output.check()
        except BaseException as error:  # noqa: BLE001 -- A hook fallback is not successful output.
            failures.append(error)
    if primary is not None:
        if failures:
            raise BaseExceptionGroup("SBOX_BOOTSTRAP_AND_RETIREMENT_FAILED", [primary, *failures])
        if owners_unretired:
            raise primary
        if isinstance(primary, ProcessGuardError):
            try:
                sys.stderr.write("SBOX_PROCESS_GUARD_REFUSED\n")
            except BaseException as error:  # noqa: BLE001 -- Retain the guard and output failure together.
                raise BaseExceptionGroup("SBOX_BOOTSTRAP_OUTPUT_FAILED", [primary, error]) from None
            return 78
        if not isinstance(primary, (OSError, ValueError)):
            raise primary
        return 78
    if failures:
        raise BaseExceptionGroup("SBOX_BOOTSTRAP_RETIREMENT_FAILED", failures)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
