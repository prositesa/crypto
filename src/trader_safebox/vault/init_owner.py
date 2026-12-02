"""SI9 explicit init owner on root.sock: genesis, the state binding and nothing else.

Owner documents: .cache/si-design/PLAN.md 4.1 rule SF-P (``trader-safebox init`` writes the
binding {sbox_db_genesis_sha256, pins_sha256, state_id} under tvk1; never a re-initialisation),
ROOT_SI9_ENGINEERING_ACK c49baf55 ("completion", "transport") and its C1-C5 supplement 1c5aa56b.

Only the actual admitted Root lease (uid 0, pid inside sbox's PID namespace, verb ``init``) and
exactly three owned Root-held read-only descriptors reach ``InitOwner.handle``, in the order
INIT_INTENT, pins.json, INIT_BASIS. Each must be a single-link regular root 0400 file opened
read-only at its fixed path; no key descriptor, path, boolean or caller-expected hash is ever
authority, and the request JSON only correlates (state_id, the held intent's sha256).

The transaction: an existing FileVault must authenticate every entry. Only the first init of
an actually empty state directory may create an empty vault through FileVault.create; no
partial history or missing bound vault is recreated. Its binding is read before sbox.db is touched.
Only an unbound vault lets sbox.db get the
SBOX_INIT genesis as its first FULL row (or already hold exactly this intent's genesis: the same
transaction resuming); a bound vault only resumes the existing sbox.db whose verified row 1 is
exactly its bound genesis (anything else is STUCK). The binding is written through the
generation-CAS batch with the authenticated readback (``state_binding.write_binding``).
The BOUND answer is a correlation receipt only: Root rechecks its retained descriptors, role,
mount and session before its own durable completion. A crash at any point stays STUCK and only
the identical intent may resume it. No overwrite, reinitialisation, import or slot state here.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import stat
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from trader_safebox.gate.admission import AcceptedConnection
from trader_safebox.gate.peerauth import (
    PINS_MAX_BYTES,
    PeerAuthError,
    PinTable,
    parse_held_pins,
)
from trader_safebox.ledger import Ledger, LedgerKind
from trader_safebox.vault.errors import VaultFileAbsentError
from trader_safebox.vault.filekeys import FileKeys, derive_intake
from trader_safebox.vault.filevault import FileVault
from trader_safebox.vault.import_legacy import ImportRefusedError, _native_runtime
from trader_safebox.vault.state_binding import (
    MAX_RECORD_BYTES,
    InitIntent,
    InitResult,
    StateBinding,
    StateBindingError,
    bound_state,
    decode_init_request,
    decode_intent,
    encode_init_result,
    genesis_fields,
    read_binding,
    verified_genesis,
    write_binding,
)
from trader_safebox.vault.vaultkey import KeyIntake

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader_safebox.vault.clock import Clock

INTENT_PATH: Final = "/data/sb/releases/INIT_INTENT"
PINS_PATH: Final = "/data/sb/trust/pins.json"
BASIS_PATH: Final = "/data/sb/releases/INIT_BASIS"
HELD_PATHS: Final = (INTENT_PATH, PINS_PATH, BASIS_PATH)
TARGET: Final = Path("/data/sb/state")
LEDGER_NAME: Final = "sbox.db"
NAMESPACE: Final = "trader"
ROOT_UID: Final = 0
SBOX_UID: Final = 1010
HELD_MODE: Final = 0o400
STATE_MODE: Final = 0o700
HELD_DESCRIPTORS: Final = 3
BASIS_MAX_BYTES: Final = 65_536
BASIS_FORMAT: Final = "trader.sbox-bootstrap-source.v1"
BASIS_FIELDS: Final = frozenset({"format", "files", "source_files", "source_bytes"})
_READ_CHUNK: Final = 65_536


class InitRefusedError(ValueError):
    """Fixed refusal; never a key, a record's bytes, a native error or a completion claim."""


@dataclass(frozen=True, slots=True)
class HeldInit:
    """The three Root-held records, read once from their descriptors and cross-checked."""

    intent: InitIntent
    intent_sha256: str
    pins: bytes
    table: PinTable
    basis: bytes


def _snapshot(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _held_bytes(descriptor: int, *, owner: tuple[int, int], path: str, limit: int) -> bytes:
    """One single-link regular owner 0400 read-only file at its fixed path, read whole."""
    if type(descriptor) is not int or descriptor < 0:
        raise InitRefusedError("init descriptor refused")
    before = os.fstat(descriptor)
    flags = fcntl.fcntl(descriptor, fcntl.F_GETFL)
    if (
        not stat.S_ISREG(before.st_mode)
        or (before.st_uid, before.st_gid) != owner
        or stat.S_IMODE(before.st_mode) != HELD_MODE
        or before.st_nlink != 1
        or flags & os.O_ACCMODE != os.O_RDONLY
        or flags & getattr(os, "O_PATH", 0)
        or not 0 < before.st_size <= limit
        or Path(f"/proc/self/fd/{descriptor}").readlink().as_posix() != path
    ):
        raise InitRefusedError("init descriptor refused")
    data = bytearray()
    while len(data) <= limit:
        chunk = os.pread(descriptor, min(_READ_CHUNK, limit + 1 - len(data)), len(data))
        if not chunk:
            break
        data.extend(chunk)
    if len(data) != before.st_size or _snapshot(os.fstat(descriptor)) != _snapshot(before):
        raise InitRefusedError("init descriptor changed")
    return bytes(data)


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in items:
        if name in result:
            raise InitRefusedError("init basis refused")
        result[name] = value
    return result


def _not_number(_text: str) -> object:
    raise InitRefusedError("init basis refused")


def _basis(data: bytes) -> None:
    """The authenticated IMAGE source census bytes (format unchanged); DATA, never a slot."""
    try:
        value: object = json.loads(
            data.decode("ascii"),
            object_pairs_hook=_pairs,
            parse_float=_not_number,
            parse_constant=_not_number,
        )
    except (ValueError, RecursionError):
        raise InitRefusedError("init basis refused") from None
    if type(value) is not dict or set(value) != BASIS_FIELDS or value["format"] != BASIS_FORMAT:
        raise InitRefusedError("init basis refused")


def held_metadata(
    descriptors: tuple[int, ...],
    *,
    owner: tuple[int, int] = (ROOT_UID, ROOT_UID),
    paths: tuple[str, str, str] = HELD_PATHS,
) -> HeldInit:
    """Read and cross-check INIT_INTENT, pins.json and INIT_BASIS from their held descriptors.

    The intent hashes the exact held pins and basis bytes. PA-1 permits the empty pin table;
    any PA-2 rows retain closed peer/container validation. Production owners and paths are defaults.
    """
    if type(descriptors) is not tuple or len(descriptors) != HELD_DESCRIPTORS:
        raise InitRefusedError("init needs three descriptors")
    intent_fd, pins_fd, basis_fd = descriptors
    intent_path, pins_path, basis_path = paths
    raw_intent = _held_bytes(intent_fd, owner=owner, path=intent_path, limit=MAX_RECORD_BYTES)
    pins = _held_bytes(pins_fd, owner=owner, path=pins_path, limit=PINS_MAX_BYTES)
    basis = _held_bytes(basis_fd, owner=owner, path=basis_path, limit=BASIS_MAX_BYTES)
    try:
        intent = decode_intent(raw_intent)
        table = parse_held_pins(pins)
    except (StateBindingError, PeerAuthError):
        raise InitRefusedError("init metadata refused") from None
    if (
        hashlib.sha256(pins).hexdigest() != intent.pins_sha256
        or hashlib.sha256(basis).hexdigest() != intent.basis_sha256
    ):
        raise InitRefusedError("init metadata differs")
    _basis(basis)
    return HeldInit(intent, hashlib.sha256(raw_intent).hexdigest(), pins, table, basis)


def _image_charter(held: HeldInit) -> bytes:
    """Read the reviewed initial text bound by this IMAGE's held source census."""
    from trader_safebox.consent.charter import DEFAULT_CORE_BYTES  # noqa: PLC0415 -- Only initial IMAGE material.

    name = "trader_safebox/data/BRAIN_CHARTER_V1.txt"
    try:
        census = json.loads(held.basis)
        files = census["files"]
        entry = files[name]
        path = Path(__file__).resolve().parent.parent / "data" / "BRAIN_CHARTER_V1.txt"
        with path.open("rb") as source:
            core = source.read(DEFAULT_CORE_BYTES + 1)
    except (OSError, KeyError, TypeError, ValueError):
        raise InitRefusedError("init charter source unavailable") from None
    if (
        type(files) is not dict
        or type(entry) is not dict
        or set(entry) != {"sha256", "size"}
        or type(entry["size"]) is not int
        or entry["size"] != len(core)
        or type(entry["sha256"]) is not str
        or hashlib.sha256(core).hexdigest() != entry["sha256"]
        or not 0 < len(core) <= DEFAULT_CORE_BYTES
    ):
        raise InitRefusedError("init charter source differs")
    return core


def _genesis_ledger(path: Path, held: HeldInit, *, uid: int, clock: Clock) -> Ledger:
    """sbox.db with this intent's genesis as row 1: created, resumed, or refused."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        info = None
    if info is not None and (
        not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != uid
    ):
        raise InitRefusedError("init ledger refused")
    ledger = Ledger(path, clock=clock)
    try:
        if ledger.first_row() is None:
            from trader_safebox.consent.charter import _seed_initial_in  # noqa: PLC0415 -- Only first original IMAGE init writes the baseline.

            core = _image_charter(held)
            with ledger.transaction() as transaction:
                if transaction.rows("SELECT seq FROM ledger LIMIT 1"):
                    raise InitRefusedError("init genesis changed")  # noqa: TRY301 -- Keep concurrent change in owned transaction.
                transaction.record(LedgerKind.SBOX_INIT, genesis_fields(held.intent))
                _seed_initial_in(
                    transaction,
                    core,
                    basis_sha256=held.intent.basis_sha256,
                    at_ns=clock.now_utc_ns(),
                )
                from trader_safebox.gate.attest import seed_initial_schema  # noqa: PLC0415 -- First init only.

                seed_initial_schema(transaction)
        else:
            verified_genesis(ledger, held.intent)  # resuming: any other genesis is refused
    except BaseException:
        ledger.close()
        raise
    return ledger


def _same_ledger(path: Path, before: os.stat_result, *, uid: int) -> None:
    """After the open: the name is still the lstat'ed single-link regular file of ``uid``."""
    try:
        after = path.lstat()
    except OSError:
        raise InitRefusedError("init ledger refused") from None
    if (
        (after.st_dev, after.st_ino) != (before.st_dev, before.st_ino)
        or not stat.S_ISREG(after.st_mode)
        or after.st_nlink != 1
        or after.st_uid != uid
    ):
        raise InitRefusedError("init ledger refused")


def _open_existing_ledger(
    path: Path, *, uid: int, clock: Clock, refused: str, empty: str
) -> Ledger:
    """The EXISTING single-link sbox.db of ``uid``, opened existing-only and identity-checked.

    The ledger is opened with ``create=False`` (SQLite ``mode=rw``, no WAL switch, no CREATE
    TABLE), so a foreign SQLite file or a file unlinked after the lstat is refused unchanged, and
    the opened name must still be the lstat'ed single-link file of ``uid``. A wrong file is
    ``refused``, an empty one ``empty`` (never an SQLite file created here); a missing name is
    the lstat's FileNotFoundError for the caller.
    """
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != uid:
        raise InitRefusedError(refused)
    if info.st_size <= 0:
        raise InitRefusedError(empty)
    ledger = Ledger(path, clock=clock, create=False)
    try:
        _same_ledger(path, info, uid=uid)
    except BaseException:
        ledger.close()
        raise
    return ledger


def _bound_ledger(
    path: Path, intent: InitIntent, binding: StateBinding, *, uid: int, clock: Clock
) -> Ledger:
    """A vault that already holds a binding: only its existing sbox.db, never a new genesis.

    The binding must name this intent, and the EXISTING single-link sbox.db's verified row 1
    must be this intent's SBOX_INIT row with exactly the bound hash. A missing or empty sbox.db,
    a row-less ledger or any other genesis is STUCK: nothing is created or recorded here
    (``_open_existing_ledger``).
    """
    if binding.state_id != intent.state_id or binding.pins_sha256 != intent.pins_sha256:
        raise InitRefusedError("init binding differs")
    try:
        ledger = _open_existing_ledger(
            path,
            uid=uid,
            clock=clock,
            refused="init ledger refused",
            empty="init bound ledger missing",
        )
    except FileNotFoundError:
        raise InitRefusedError("init bound ledger missing") from None
    try:
        genesis = None if ledger.first_row() is None else verified_genesis(ledger, intent)
    except BaseException:
        ledger.close()
        raise
    if genesis != binding.sbox_db_genesis_sha256:
        ledger.close()
        raise InitRefusedError(
            "init bound ledger missing" if genesis is None else "init binding differs"
        )
    return ledger


def _first_init_vault(keys: FileKeys, *, state: Path, uid: int, clock: Clock) -> FileVault:
    try:
        return FileVault.open(str(state), keys, expected_uid=uid, namespace=NAMESPACE, clock=clock)
    except VaultFileAbsentError:
        pass
    descriptor = os.open(state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        held = os.fstat(descriptor)
        named = state.lstat()
        with os.scandir(descriptor) as entries:
            has_history = next(entries, None) is not None
        if (
            held.st_uid != uid
            or stat.S_IMODE(held.st_mode) != STATE_MODE
            or (held.st_dev, held.st_ino) != (named.st_dev, named.st_ino)
            or has_history
        ):
            raise InitRefusedError("init absent vault has state history")
        vault = FileVault.create(
            str(state), keys, expected_uid=uid, namespace=NAMESPACE, clock=clock
        )
        named = state.lstat()
        if (held.st_dev, held.st_ino) != (named.st_dev, named.st_ino):
            raise InitRefusedError("init state directory changed")
        return vault
    finally:
        primary = sys.exception()
        try:
            os.close(descriptor)
        except BaseException as cleanup:
            if primary is None:
                raise
            raise primary from BaseExceptionGroup("init state descriptor retirement", [cleanup])


def initialize(
    held: HeldInit, keys: FileKeys, *, state: Path, uid: int, clock: Clock
) -> InitResult:
    """Bind an existing vault, or create only the first empty state through its real writer.

    The vault's binding is read BEFORE sbox.db is touched: a bound vault only resumes the
    existing ledger that already carries exactly its genesis (``_bound_ledger``); sbox.db or a
    genesis row is created only while the authenticated vault holds no binding at all.
    """
    if type(held) is not HeldInit or type(keys) is not FileKeys:
        raise InitRefusedError("init inputs refused")
    vault = _first_init_vault(keys, state=state, uid=uid, clock=clock)
    vault.check()  # Every entry of an existing vault authenticates before any ledger effect.
    existing = read_binding(vault)  # a malformed stored binding is a refusal, never "none"
    path = state / LEDGER_NAME
    if existing is None:
        ledger = _genesis_ledger(path, held, uid=uid, clock=clock)
    else:
        ledger = _bound_ledger(path, held.intent, existing, uid=uid, clock=clock)
    try:
        receipt, genesis = write_binding(vault, ledger, held.intent)
    finally:
        ledger.close()
    return InitResult(
        state_id=held.intent.state_id,
        intent_sha256=held.intent_sha256,
        sbox_db_genesis_sha256=genesis,
        pins_sha256=held.intent.pins_sha256,
        vault_generation=receipt.generation,
    )


@dataclass(frozen=True, slots=True)
class BoundState:
    """An existing state whose authenticated binding matched every held fact (DATA, not READY).

    Built only by ``verify_bound_state``; the default start selects normal serve with it.
    """

    vault: FileVault
    binding: StateBinding


def verify_bound_state(
    descriptors: tuple[int, ...],
    keys: FileKeys,
    *,
    state: Path,
    uid: int,
    clock: Clock,
    owner: tuple[int, int] = (ROOT_UID, ROOT_UID),
    paths: tuple[str, str, str] = HELD_PATHS,
) -> BoundState:
    """The default-start binding verifier (supplement 1c5aa56b "delivery", ACK SF-P).

    The Root-finalized held records (slots 4/5/6), the EXISTING vault (every entry
    authenticates) and the EXISTING sbox.db (never created: its whole chain verifies) must agree:
    binding genesis = the actual first SBOX_INIT row hash, pins = the held pin table's hash,
    state_id = INIT_INTENT's. Any difference is a refusal (STUCK), never a re-initialisation.
    sbox.db is opened existing-only (``_open_existing_ledger``): an empty or foreign SQLite file,
    or one unlinked after the lstat, is refused with its bytes unchanged and nothing created.
    """
    if type(keys) is not FileKeys:
        raise InitRefusedError("bound inputs refused")
    held = held_metadata(descriptors, owner=owner, paths=paths)
    return verify_bound_held(held, keys, state=state, uid=uid, clock=clock)


def verify_bound_held(
    held: HeldInit, keys: FileKeys, *, state: Path, uid: int, clock: Clock
) -> BoundState:
    """``verify_bound_state`` for held records its caller already read once (``held_metadata``).

    The same verifier without a second read of the three descriptors: the existing vault (every
    entry authenticates), the existing sbox.db and the held facts must agree, else STUCK.
    """
    if type(held) is not HeldInit or type(keys) is not FileKeys:
        raise InitRefusedError("bound inputs refused")
    vault = FileVault.open(str(state), keys, expected_uid=uid, namespace=NAMESPACE, clock=clock)
    vault.check()
    # An absent sbox.db is a refusal (the lstat's FileNotFoundError), never a created ledger.
    ledger = _open_existing_ledger(
        state / LEDGER_NAME,
        uid=uid,
        clock=clock,
        refused="bound ledger refused",
        empty="bound ledger refused",
    )
    try:
        binding = bound_state(vault, ledger, held.intent, held.pins)
    finally:
        ledger.close()
    return BoundState(vault, binding)


class InitOwner:
    """Own the retained key intake for the explicit init; construction is never authority.

    Derivation is request-local; the bootstrap owner wipes both original masters after close.
    One init runs at a time.
    """

    def __init__(self, intake: KeyIntake, clock: Clock) -> None:
        if type(intake) is not KeyIntake:
            raise InitRefusedError("init intake refused")
        self._intake: KeyIntake | None = intake
        self._clock = clock
        self._state = threading.Condition()
        self._jobs: set[threading.Thread] = set()
        self._closed = False

    def close(self) -> None:
        with self._state:
            if threading.current_thread() in self._jobs:
                raise InitRefusedError("init owner self-close refused")
            self._closed = True
            while self._jobs:
                self._state.wait()
            self._intake = None

    def handle(
        self, lease: AcceptedConnection, payload: Mapping[str, object], descriptors: tuple[int, ...]
    ) -> Mapping[str, object]:
        thread = threading.current_thread()
        with self._state:
            if self._closed or self._intake is None or self._jobs:
                raise InitRefusedError("init owner unavailable")
            self._jobs.add(thread)
            intake = self._intake
        keys = None
        try:
            held = _admitted(lease, payload, descriptors)
            keys = derive_intake(intake)
            result = initialize(held, keys, state=TARGET, uid=SBOX_UID, clock=self._clock)
            return encode_init_result(result)
        finally:
            keys = None
            del intake
            with self._state:
                self._jobs.remove(thread)
                self._state.notify_all()


def _admitted(
    lease: AcceptedConnection, payload: Mapping[str, object], descriptors: tuple[int, ...]
) -> HeldInit:
    """The native Root lease, this native 1010 process and the correlated held records."""
    if type(lease) is not AcceptedConnection:
        raise InitRefusedError("native admitted init required")
    try:
        _native_runtime()
    except ImportRefusedError:
        raise InitRefusedError("init native process refused") from None
    lease.require_verb("init")
    if lease.uid != ROOT_UID or lease.pid <= 0 or os.getresuid() != (SBOX_UID,) * 3:
        raise InitRefusedError("init native owner refused")
    try:
        request = decode_init_request(payload)
    except StateBindingError:
        raise InitRefusedError("init request refused") from None
    held = held_metadata(descriptors)
    if request.intent_sha256 != held.intent_sha256 or request.state_id != held.intent.state_id:
        raise InitRefusedError("init request differs")
    return held
