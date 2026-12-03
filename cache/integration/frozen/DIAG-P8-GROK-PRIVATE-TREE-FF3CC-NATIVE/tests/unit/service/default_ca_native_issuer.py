"""CACHE proposal: real native1010 bound issuer on fresh declared test data only.

The existing Root case owner supplies original key FIFO3 and Root0400 metadata
slots4/5/6 at their fixed paths. This is a mechanism fixture, never approval of
the original IMAGE initialization, a production CA, a confirmed slot or READY.
No process UID, peer, clock, BoundState or admitted connection is mocked.
"""

from __future__ import annotations

# Fixed native fixture namespace; original bootstrap admission API.
import hashlib
import json
import os
import stat
import sys
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from tests.support.sbox_init_intent import encode_intent
from trader_safebox import bootstrap, sbx
from trader_safebox.ledger import Ledger, LedgerKind
from trader_safebox.vault.clock import SystemClock
from trader_safebox.vault.filekeys import derive_intake
from trader_safebox.vault.filevault import FileVault
from trader_safebox.vault.init_owner import (
    BASIS_PATH,
    INTENT_PATH,
    PINS_PATH,
    held_metadata,
    initialize,
    verify_bound_state,
)
from trader_safebox.vault.secret import Secret
from trader_safebox.vault.state_binding import InitIntent
from trader_safebox.vault.tls_ca import CSR_MAX_BYTES, TlsCa, TlsInitRequest
from trader_safebox.vault.vaultkey import read_key_intake

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_safebox.vault.vaultkey import KeyIntake

STATE = Path("/data/sb/state")
RUN = Path("/run/trader-sbox")
CSR = RUN / "native-default-sbweb.csr.pem"
REPORT = RUN / "native-default-public.json"
UID = 1010
PUBLIC_MODE = 0o444
REPORT_LIMIT = 4096


class FixtureRefusedError(ValueError):
    """Fixed fixture refusal; no private/backend message is emitted."""


def root_public_records(*, state_id: str, pins: bytes, basis: bytes) -> dict[str, bytes]:
    """Pure public Root producer input; Root owns/writes/opens the fixed0400 files.

    The original held_metadata verifier validates the complete actual pins/basis
    and their native descriptor custody. Callers provide their declared genuine
    test pin table and source basis, never a fake BoundState or activation.
    """
    intent = InitIntent(
        state_id=state_id,
        basis_sha256=hashlib.sha256(basis).hexdigest(),
        pins_sha256=hashlib.sha256(pins).hexdigest(),
    )
    return {INTENT_PATH: encode_intent(intent), PINS_PATH: pins, BASIS_PATH: basis}


def _cleanup(actions: tuple[Callable[[], None], ...]) -> None:
    primary = sys.exception()
    failures: list[BaseException] = []
    for action in actions:
        try:
            action()
        except BaseException as failure:  # noqa: BLE001 -- Every independent inherited resource retires once.
            failures.append(failure)
    if failures:
        debt = BaseExceptionGroup("native default issuer cleanup", failures)
        if primary is not None:
            raise primary from debt
        raise FixtureRefusedError("DEFAULT_CA_NATIVE_CLEANUP") from debt


def _public_csr() -> str:
    assert CSR_MAX_BYTES == 4096
    descriptor = os.open(CSR, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or (before.st_uid, before.st_gid, before.st_nlink) != (0, 0, 1)
            or stat.S_IMODE(before.st_mode) != PUBLIC_MODE
            or not 0 < before.st_size <= CSR_MAX_BYTES
        ):
            raise FixtureRefusedError("DEFAULT_CA_NATIVE_PUBLIC_CSR")
        raw = os.pread(descriptor, CSR_MAX_BYTES + 1, 0)
        after = os.fstat(descriptor)
        if len(raw) != before.st_size or (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
            before.st_ctime_ns,
        ) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise FixtureRefusedError("DEFAULT_CA_NATIVE_PUBLIC_CSR")
        return raw.decode("ascii")
    finally:
        _cleanup((lambda: os.close(descriptor),))


def _public_report(ca: TlsCa, clock: SystemClock, *, fresh: bool, terminal: bool) -> None:
    value: dict[str, str | int | bool] = {
        "format": "native.default-ca-issuer-fixture.v1",
        "scope": "verified-bound-mechanism-only",
        "uid": os.getuid(),
        "gid": os.getgid(),
        "fresh_fixture_setup": fresh,
        "terminal": terminal,
        "ca_sha256": ca.public_certificate()["ca_sha256"],
        "native_mono_ns": clock.monotonic_ns(),
        "native_utc_ns": clock.now_utc_ns(),
    }
    ledger = Ledger(STATE / "sbox.db", clock=clock, create=False)
    try:
        ledger.verify()
        value["portal_issuances"] = len(ledger.rows(LedgerKind.PORTAL_LEAF))
        value["portal_due_rows"] = len(ledger.rows(LedgerKind.PORTAL_LEAF_DUE))
    finally:
        _cleanup((ledger.close,))
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    if len(raw) > REPORT_LIMIT:
        raise FixtureRefusedError("DEFAULT_CA_NATIVE_PUBLIC_REPORT")
    staging = REPORT.with_name(".native-default-public-new")
    descriptor = os.open(
        staging, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o644
    )
    try:
        os.fchmod(descriptor, 0o644)
        view = memoryview(raw)
        try:
            while view:
                written = os.write(descriptor, view)
                if written <= 0:
                    raise FixtureRefusedError("DEFAULT_CA_NATIVE_PUBLIC_REPORT")
                view = view[written:]
        finally:
            view.release()
        os.fsync(descriptor)
    finally:
        _cleanup((lambda: os.close(descriptor),))
    staging.replace(REPORT)


def _wipe_intake(intake: KeyIntake) -> None:
    actions = tuple(key.wipe for key in (intake.current, intake.next) if key is not None)
    _cleanup(actions)


def run_issuer() -> int:
    """Fixed --issuer child; real3+4/5/6 are the original bootstrap transport."""
    # Checks actual1010 UID/GID/groups/NNP/caps and actual keyFIFO3/metadata slots.
    metadata = bootstrap._native_process()
    if metadata != (4, 5, 6):
        raise FixtureRefusedError("DEFAULT_CA_NATIVE_METADATA_REQUIRED")
    intake = None
    descriptors: tuple[int, ...] = metadata
    try:
        intake = read_key_intake(3)  # Original parser consumes/closes only the actual FIFO3.
        keys = derive_intake(intake)
        clock = SystemClock()  # Real native UTC/monotonic; no accelerated calendar.
        info = STATE.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or STATE.resolve(strict=True) != STATE
            or (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) != (UID, UID, 0o700)
        ):
            raise FixtureRefusedError("DEFAULT_CA_NATIVE_STATE_CUSTODY")
        held = held_metadata(metadata)  # Original Root0400/fixed paths/record correlation.
        fresh = not any(STATE.iterdir())
        if fresh:
            vault = FileVault.create(
                str(STATE), keys, expected_uid=UID, namespace="trader", clock=clock
            )
            with Secret(b"declared synthetic native fixture DATA") as marker:
                vault.store("fixture", marker)
            initialize(held, keys, state=STATE, uid=UID, clock=clock)
            # Only explicit creation of this fresh test dataset initializes a CA.
            TlsCa(vault, clock).initialize(
                TlsInitRequest(held.intent.state_id, held.intent_sha256, _public_csr())
            )
        bound = verify_bound_state(metadata, keys, state=STATE, uid=UID, clock=clock)
        ca = TlsCa(bound.vault, clock)
        ca.public_certificate()  # Missing/partial/expired existing CA refuses; never recreate.
        closing, descriptors = descriptors, ()
        _cleanup(tuple(partial(os.close, descriptor) for descriptor in closing))
        _public_report(ca, clock, fresh=fresh, terminal=False)
        code = sbx.bootstrap_bound(bound)  # Actual production seams, PA1 and root verb matrix.
        _public_report(ca, clock, fresh=fresh, terminal=True)
        return code
    finally:
        actions: list[Callable[[], None]] = [partial(os.close, fd) for fd in descriptors]
        if intake is not None:
            actions.append(partial(_wipe_intake, intake))
        _cleanup(tuple(actions))


def main() -> int:
    if tuple(sys.argv[1:]) != ("--issuer",):
        return 78
    try:
        return run_issuer()
    except BaseException:  # noqa: BLE001 -- No key/private/backend traceback in the fixture protocol.
        sys.stderr.write("DEFAULT_CA_NATIVE_FIXTURE_REFUSED\n")
        return 78


if __name__ == "__main__":
    raise SystemExit(main())
