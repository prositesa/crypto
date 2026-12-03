# IMAGE standalone namespace; no Core or SafeBox package import.
# ruff: noqa: INP001
"""ADV-12 first-start identity owners: sbgk (1011, trader-sbox) and bench (1210, workshop).

Owner documents: ROOT_SI9_KEY_OWNER_ABI_ACK a17c8d43 (Q1-Q14, which override the proposal
25e1cd32 where they differ), ROOT_SI9_ENGINEERING_ACK c49baf55 "key_provenance" and its C1-C5
supplement 1c5aa56b "C5_complete_pins", .cache/si-design/PLAN.md ADV-12.

Custody (literal, never caller input):

- sbgk: /data/sb/keys root:root 0711, /data/sb/keys/sbgk root:1011 0750, sbgk.key 1011:1011
  0600 raw32 Ed25519 private; public identity /data/sb/trust/sbgk.identity root 0400 (trust
  root 0700). The key is created only when the key directory, the identity, any pinned sbgk
  row AND Root's /data/sb/releases/INIT_INTENT and INIT_RESULT (both hash the pinned table)
  are ALL absent, in the one fixed staging directory, by the owner itself; it is never
  regenerated, repaired, re-owned, chmodded or deleted afterwards. Once an init recorded
  either, a missing key (or its keys/trust directory) freezes and nothing is re-created.
- bench: /data/si/keys root 0700, /data/si/keys/bench root 0700, bench.key root:root 0400
  raw32 (Root adopts the owner-generated file after the generator is reaped and only holds an
  O_RDONLY descriptor, never reading it), identity /data/si/keys/bench.identity root 0400. The
  DERIVE child reads it only through the literal private descriptor 7 (Q3), which the kernel's
  own seam places there (``supervisor.PRIVATE_READ_FD`` and ``_fork_exec(private_read=)``: the
  one held O_RDONLY regular file, alone, never beside FD3, a readiness pipe or slots 4/5/6). A
  kernel that declares no or another slot HOLDs (HELD_DERIVE_SEAM_MISSING) before any effect.
- bench export (ROOT_BENCH_LEAF_ACK 5d2560fb, S4): ROLE=workshop's ``workshop_first_start``
  publishes the derived identity byte-identically as /data/si-out/bench.identity, root:root
  0444, single link, in the Root 0755 si-out mount root under the Root 0755 /data, with no
  replace through the one fixed temporary ``.bench.identity.new``. The key is generated only
  when the export is absent too; an export without the private key freezes
  (FROZEN_KEY_MISSING) and a different one freezes (FROZEN_KEY_CHANGED), never replaced: the
  existing export is the start's expected identity (ROOT_BENCH_REVIEW_ACK c00d7001), compared
  with the derive before the owner record or anything else is published. A
  wrong-custody si-out (a fresh 0777 mount root included) HOLDs, never chmodded or repaired.
  ``workshop_health`` is its bounded read-only health: the export and the owner's own custody
  only, no derive, generation, probe, key read or effect.
- Both: a creating start builds its probes' kernel ``ServiceSpec`` declarations BEFORE its first
  filesystem effect, so a service the kernel refuses (bench before its ``_UIDS`` row) HOLDs
  with no directory or file created and no staging leftover for the next start to HOLD on.

Every start derives the public key again in a fixed image-authenticated child running as the
owner uid (the census-authenticated bootstrap venv Python and its hash-locked ``cryptography``;
the same raw32 Ed25519 algorithm as the existing PA-2 generator, which is never invoked) and
compares it with the immutable identity record (and the pinned row, when a table exists). A
changed or missing-pinned key, a leftover staging directory or any custody anomaly HOLDs with
one fixed word; private bytes never reach argv, stdout, stderr, logs or JSON. Every publication
of this owner uses one FIXED temporary name, ``.<name>.new``: ``.keys.new``/``.trust.new``
beside the directories (in /data/sb or /data/si), the staging directory ``.sbgk.new``/
``.bench.new`` in keys, and ``.sbgk.identity.new``/``.bench.identity.new`` beside the identity
record. A crash-time leftover of any of them HOLDs and is kept: never ignored, reused or
deleted. Leftovers are found only by a no-follow lstat of those exact names; only the literal
owned directories (keys, the staging and the key directory) are ever listed, never the base
mount or trust (Q5 "No scan outside the literal owned directory"). Root decision point:
adv12_pins' own crash-time temporary of pins.json in trust (the shared ``_immutable``'s random
``.<32 hex>.tmp``) is not this owner's publication and is not held here; whether Root's pin
publication HOLDs on it is Root's to decide. Generation stdout alone is never the committed
identity (Q13). Nothing here writes sbox.db, pins.json, the vault or STATE, and nothing is
READY.

The identity record is the closed four-field IMAGE canonical form with one trailing LF, at most
1024 bytes: {"container", "format": "trader.adv12-identity.v1", "id", "key": 64 lowerhex}.
"""

from __future__ import annotations

import json
import os
import re
import select
import signal
import stat
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from types import ModuleType

ROOT_UID = 0
SBGK_UID = 1011
BENCH_UID = 1210
SB = Path("/data/sb")
SI = Path("/data/si")
SI_OUT = Path("/data/si-out")
PYTHON = "/opt/sbox-bootstrap/venv/bin/python"
KEY_BYTES: Final = 32
IDENTITY_FORMAT: Final = "trader.adv12-identity.v1"
IDENTITY_LIMIT: Final = 1024
PROBE_SECONDS: Final = 60
PROBE_OUTPUT: Final = 65
PRIVATE_READ_FD: Final = 7
BASE_MODE: Final = 0o755
RECORD_MODE: Final = 0o400
OWNER_KEY_MODE: Final = 0o600
STAGING_MODE: Final = 0o710
EXPORT_MODE: Final = 0o444
EXPORT_PARENT_MODE: Final = 0o755
PINS_LIMIT: Final = 16384
RELEASES: Final = "releases"
INIT_RECORDS: Final = ("INIT_INTENT", "INIT_RESULT")  # Root's init records under releases
NS: Final = 1_000_000_000
_HEX64: Final = re.compile(r"[0-9a-f]{64}\n?")
_ZERO: Final = "0" * 64

READY: Final = "IDENTITY_READY"
FROZEN_KEY_CHANGED: Final = "FROZEN_KEY_CHANGED"
FROZEN_KEY_MISSING: Final = "FROZEN_KEY_MISSING"
HELD_CUSTODY: Final = "HELD_CUSTODY_REFUSED"
HELD_EXPORT_CUSTODY: Final = "HELD_EXPORT_CUSTODY_REFUSED"
HELD_EXPORT_TRANSPORT: Final = "HELD_EXPORT_TRANSPORT_REFUSED"
HELD_LEFTOVER: Final = "HELD_LEFTOVER_TEMPORARY"
HELD_PROBE: Final = "HELD_PROBE_REFUSED"
HELD_SEAM: Final = "HELD_DERIVE_SEAM_MISSING"
MISSING_IDENTITY: Final = "MISSING_IDENTITY"
WORDS: Final = frozenset(
    {
        FROZEN_KEY_CHANGED,
        FROZEN_KEY_MISSING,
        HELD_CUSTODY,
        HELD_EXPORT_CUSTODY,
        HELD_EXPORT_TRANSPORT,
        HELD_LEFTOVER,
        HELD_PROBE,
        HELD_SEAM,
        MISSING_IDENTITY,
    }
)


class KeyOwnerHold(Exception):  # noqa: N818 -- A fixed HOLD word, not a programming error.
    """One fixed HOLD/FROZEN word; never a key, path, native error or completion claim."""

    def __init__(self, word: str) -> None:
        if word not in WORDS:
            word = HELD_CUSTODY
        super().__init__(word)
        self.word = word


@dataclass(frozen=True, slots=True)
class Owner:
    """One literal ADV-12 identity owner row (image literal, never caller input)."""

    peer: str
    container: str
    service: str
    uid: int
    base: Path
    keys: str
    keys_mode: int
    directory: str
    directory_owner: tuple[int, int]
    directory_mode: int
    key_name: str
    key_owner: tuple[int, int]
    key_mode: int
    identity_parent: tuple[str, ...]
    identity_name: str
    staging: str
    adopt_private: bool


def owner(peer: str) -> Owner:
    """The literal row of ``peer`` ("sbgk" or "bench"), read from the module literals."""
    if peer == "sbgk":
        return Owner(
            peer="sbgk",
            container="trader-sbox",
            service="sbgk",
            uid=SBGK_UID,
            base=SB,
            keys="keys",
            keys_mode=0o711,
            directory="sbgk",
            directory_owner=(ROOT_UID, SBGK_UID),
            directory_mode=0o750,
            key_name="sbgk.key",
            key_owner=(SBGK_UID, SBGK_UID),
            key_mode=0o600,
            identity_parent=("trust",),
            identity_name="sbgk.identity",
            staging=".sbgk.new",
            adopt_private=False,
        )
    if peer == "bench":
        return Owner(
            peer="bench",
            container="trader-workshop",
            service="bench",
            uid=BENCH_UID,
            base=SI,
            keys="keys",
            keys_mode=0o700,
            directory="bench",
            directory_owner=(ROOT_UID, ROOT_UID),
            directory_mode=0o700,
            key_name="bench.key",
            key_owner=(ROOT_UID, ROOT_UID),
            key_mode=0o400,
            identity_parent=("keys",),
            identity_name="bench.identity",
            staging=".bench.new",
            adopt_private=True,
        )
    raise KeyOwnerHold(HELD_CUSTODY)


# --- the identity record --------------------------------------------------------------------------


def _canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def _public(value: object) -> bool:
    return type(value) is str and _HEX64.fullmatch(value) is not None and "\n" not in value


def encode_identity(row: Owner, key: str) -> bytes:
    """The canonical identity record of ``row`` (one trailing LF)."""
    if not _public(key) or key == _ZERO:
        raise KeyOwnerHold(HELD_PROBE)
    return (
        _canonical(
            {"container": row.container, "format": IDENTITY_FORMAT, "id": row.peer, "key": key}
        )
        + b"\n"
    )


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in items:
        if name in result:
            raise KeyOwnerHold(HELD_CUSTODY)
        result[name] = value
    return result


def _not_text(_text: str) -> object:
    raise KeyOwnerHold(HELD_CUSTODY)


def parse_identity(raw: object, row: Owner) -> str:
    """The public key of an exact closed canonical identity record of ``row``, else HOLD."""
    if type(raw) is not bytes or not 0 < len(raw) <= IDENTITY_LIMIT or not raw.endswith(b"\n"):
        raise KeyOwnerHold(HELD_CUSTODY)
    try:
        value: object = json.loads(
            raw[:-1].decode("ascii"),
            object_pairs_hook=_pairs,
            parse_float=_not_text,
            parse_int=_not_text,
            parse_constant=_not_text,
        )
    except (ValueError, RecursionError):
        raise KeyOwnerHold(HELD_CUSTODY) from None
    if (
        type(value) is not dict
        or set(value) != {"container", "format", "id", "key"}
        or value["format"] != IDENTITY_FORMAT
        or value["id"] != row.peer
        or value["container"] != row.container
        or not _public(value["key"])
        or value["key"] == _ZERO
        or encode_identity(row, value["key"]) != raw
    ):
        raise KeyOwnerHold(HELD_CUSTODY)
    return str(value["key"])


# --- native custody helpers ----------------------------------------------------------------------


def _identity(info: os.stat_result) -> tuple[int, ...]:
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


def _dir_identity(info: os.stat_result) -> tuple[int, ...]:
    # Creating children changes a directory's nlink/times; its owner and inode may not.
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _hold_dir(parent: int | None, name: str | Path, owned: tuple[int, int], mode: int) -> int:
    """A no-follow directory descriptor of exact owner/mode whose name still names it."""
    try:
        fd = os.open(
            name,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=parent,
        )
    except FileNotFoundError:
        raise
    except OSError:
        raise KeyOwnerHold(HELD_CUSTODY) from None
    try:
        info = os.fstat(fd)
        named = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if (
            not stat.S_ISDIR(info.st_mode)
            or (info.st_uid, info.st_gid) != owned
            or stat.S_IMODE(info.st_mode) != mode
            or _dir_identity(info) != _dir_identity(named)
        ):
            raise KeyOwnerHold(HELD_CUSTODY)  # noqa: TRY301 -- Close the held descriptor first.
    except BaseException:
        os.close(fd)
        raise
    return fd


def _temporary(name: str) -> str:
    """The one fixed crash-time temporary name of the publication of ``name`` (never random)."""
    return "." + name + ".new"


def _leftover(parent: int, name: str) -> None:
    """A no-follow lstat of one exact fixed temporary: any entry there HOLDs (Q5) and is kept."""
    try:
        os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise KeyOwnerHold(HELD_LEFTOVER)


def _publish_dir(
    state: ModuleType, parent: int, name: str, owned: tuple[int, int], mode: int
) -> None:
    """Publish one finalized directory with no replace (the original renameat2 helper)."""
    temporary = _temporary(name)
    os.mkdir(temporary, 0o700, dir_fd=parent)
    fd = os.open(
        temporary, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent
    )
    published = False
    try:
        os.fchmod(fd, mode)  # while Root still owns it (no CAP_FOWNER needed)
        os.fchown(fd, *owned)
        os.fsync(fd)
        with suppress(FileExistsError):
            state._rename_owned_entry(parent, temporary, name)  # noqa: SLF001 -- Same IMAGE owner.
            published = True
        os.fsync(parent)
    finally:
        try:
            if not published:
                os.rmdir(temporary, dir_fd=parent)
                os.fsync(parent)
        finally:
            os.close(fd)


def _child_dir(
    state: ModuleType,
    parent: int,
    name: str,
    owned: tuple[int, int],
    mode: int,
    *,
    create: bool,
    declared: _Declared,
) -> int:
    try:
        return _hold_dir(parent, name, owned, mode)
    except FileNotFoundError:
        if not create:
            raise
    declared.declare()  # the kernel declarations come before this first effect (review S1 A1)
    _publish_dir(state, parent, name, owned, mode)
    return _hold_dir(parent, name, owned, mode)


def _read_record(parent: int, name: str, limit: int) -> bytes | None:
    """A root 0400 single-link regular record read whole, or None when absent."""
    try:
        fd = os.open(
            name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=parent
        )
    except FileNotFoundError:
        return None
    except OSError:
        raise KeyOwnerHold(HELD_CUSTODY) from None
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid) != (ROOT_UID, ROOT_UID)
            or stat.S_IMODE(info.st_mode) != RECORD_MODE
            or info.st_nlink != 1
            or not 0 < info.st_size <= limit
            or _identity(info) != _identity(os.stat(name, dir_fd=parent, follow_symlinks=False))
        ):
            raise KeyOwnerHold(HELD_CUSTODY)
        raw = os.pread(fd, limit + 1, 0)
        if len(raw) != info.st_size or _identity(os.fstat(fd)) != _identity(info):
            raise KeyOwnerHold(HELD_CUSTODY)
        return raw
    finally:
        os.close(fd)


def _entries(directory: int) -> list[str]:
    """The sorted names of one held directory (only the literal owned directory is listed)."""
    with os.scandir(directory) as found:
        return sorted(entry.name for entry in found)


def _publish_leftovers(base: int, row: Owner) -> None:
    """A leftover ``_publish_dir`` temporary of this owner's directories HOLDs (Q5), kept.

    Only the exact fixed names are lstat'ed; the base mount itself is never listed.
    """
    for name in dict.fromkeys((row.keys, *row.identity_parent)):
        _leftover(base, _temporary(name))


def _init_started(base: int) -> bool:
    """Root's init recorded INIT_INTENT or INIT_RESULT under releases (lstat only, never read)."""
    try:
        releases = os.open(
            RELEASES, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=base
        )
    except FileNotFoundError:
        return False
    except OSError:
        raise KeyOwnerHold(HELD_CUSTODY) from None
    try:
        for name in INIT_RECORDS:
            try:
                os.stat(name, dir_fd=releases, follow_symlinks=False)
            except FileNotFoundError:
                continue
            return True
        return False
    finally:
        os.close(releases)


def _key_custody(directory: int, row: Owner) -> None:
    """Stat-only custody of the published key directory: exactly the one key file."""
    if _entries(directory) != [row.key_name]:
        raise KeyOwnerHold(HELD_CUSTODY)
    info = os.stat(row.key_name, dir_fd=directory, follow_symlinks=False)
    if (
        not stat.S_ISREG(info.st_mode)
        or (info.st_uid, info.st_gid) != row.key_owner
        or stat.S_IMODE(info.st_mode) != row.key_mode
        or info.st_nlink != 1
        or info.st_size != KEY_BYTES
    ):
        raise KeyOwnerHold(HELD_CUSTODY)


# --- the fixed owner probes -----------------------------------------------------------------------

_KEYGEN: Final = r"""
import os, stat, sys
def main():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    here = os.open('.', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    info = os.fstat(here)
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o710 or os.listdir(here)):
        raise ValueError
    key = Ed25519PrivateKey.generate()
    raw = key.private_bytes_raw()
    public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    fd = os.open(@NAME@, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                 0o600, dir_fd=here)
    try:
        view = memoryview(raw)
        while view:
            view = view[os.write(fd, view):]
        os.fsync(fd)
    finally:
        os.close(fd)
    del raw, key
    os.fsync(here)
    os.close(here)
    sys.stdout.write(public.hex() + '\n')
    sys.stdout.flush()
try:
    main()
except BaseException:
    os._exit(1)
"""

_DERIVE: Final = r"""
import fcntl, os, stat, sys
def main():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    fd = @OPEN@
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != 32
            or (info.st_uid, info.st_gid) != @OWNER@ or stat.S_IMODE(info.st_mode) != @MODE@
            or fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY):
        raise ValueError
    raw = os.pread(fd, 33, 0)
    if len(raw) != 32:
        raise ValueError
    public = Ed25519PrivateKey.from_private_bytes(raw).public_key().public_bytes(
        Encoding.Raw, PublicFormat.Raw)
    del raw
    sys.stdout.write(public.hex() + '\n')
    sys.stdout.flush()
try:
    main()
except BaseException:
    os._exit(1)
"""


def keygen_program(row: Owner) -> str:
    """The fixed generator run by the owner in its one empty owned staging directory (cwd)."""
    return _KEYGEN.replace("@NAME@", repr(row.key_name))


def derive_program(row: Owner) -> str:
    """The fixed DERIVE child: sbgk opens its own file by name; bench reads only FD 7."""
    if row.peer == "sbgk":
        opened = (
            f"os.open({row.key_name!r}, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)"
        )
        owned = "(os.getuid(), os.getgid())"
    else:
        opened = str(PRIVATE_READ_FD)
        owned = repr(row.key_owner)
    return (
        _DERIVE.replace("@OPEN@", opened)
        .replace("@OWNER@", owned)
        .replace("@MODE@", oct(row.key_mode))
    )


def _spec(k: Any, row: Owner, program: str, cwd: Path) -> Any:  # noqa: ANN401 -- Native kernel object.
    """The owner's own kernel declaration of one fixed probe (the kernel validates the service)."""
    return k.ServiceSpec(row.service, (PYTHON, "-I", "-B", "-c", program), cwd)


class _Declared:
    """The kernel seen by ONE owner start: each fixed probe's ``ServiceSpec`` is built once.

    Review S1 finding A1: ``declare`` builds this owner's generator and DERIVE declarations
    through the kernel's own ``ServiceSpec`` BEFORE the start's first filesystem effect (the
    keys/trust publication or the staging directory). A service the kernel refuses (bench
    before S2's ``_UIDS`` row: "service declaration refused") therefore HOLDs with nothing
    created, never leaving a staging directory that would HOLD every later start. The probes
    then run those very declarations; every other name is the kernel's own.
    """

    __slots__ = ("_kernel", "_row", "_specs")

    def __init__(self, kernel: Any, row: Owner) -> None:  # noqa: ANN401 -- Native kernel object.
        self._kernel = kernel
        self._row = row
        self._specs: dict[tuple[str, tuple[str, ...], Path], Any] = {}

    def __getattr__(self, name: str) -> Any:  # noqa: ANN401 -- The kernel's own attribute.
        return getattr(self._kernel, name)

    def ServiceSpec(self, name: str, argv: tuple[str, ...], cwd: Path) -> Any:  # noqa: ANN401, N802 -- Kernel API name and object.
        key = (name, argv, cwd)
        if key not in self._specs:
            self._specs[key] = self._kernel.ServiceSpec(name, argv, cwd)
        return self._specs[key]

    def declare(self) -> None:
        """Build the generator's and the DERIVE child's declarations (a refusal raises here)."""
        row = self._row
        keys = row.base / row.keys
        _spec(self, row, keygen_program(row), keys / row.staging)
        _spec(self, row, derive_program(row), keys / row.directory)


def _probe(k: Any, row: Owner, program: str, cwd: Path, *, private: int | None = None) -> str:  # noqa: ANN401, C901, PLR0912, PLR0915 -- One fixed native child lifetime (registry probe shape).
    """Run one fixed probe as the owner; exactly ``<64 lowerhex>\\n`` within 60 s, else HOLD."""
    spec = _spec(k, row, program, cwd)
    options: dict[str, object] = {"track_pidfd": True}
    if private is not None:
        if getattr(k, "PRIVATE_READ_FD", None) != PRIVATE_READ_FD:
            raise KeyOwnerHold(HELD_SEAM)
        options["private_read"] = private
    clock = k.NativeClock.mono_ns()
    deadline = clock + PROBE_SECONDS * NS
    child = k._fork_exec(spec.command(), spec.cwd, spec.environment(), None, **options)  # noqa: SLF001 -- Same native kernel owner.
    reaped = False
    status = None
    output = bytearray()
    eof = False
    try:
        if child.pid_fd is None:
            raise KeyOwnerHold(HELD_PROBE)
        while not (reaped and eof):
            now = k.NativeClock.mono_ns()
            if now < clock or now >= deadline:
                raise KeyOwnerHold(HELD_PROBE)
            clock = now
            if not reaped:
                found, observed = os.waitpid(child.pid, os.WNOHANG)
                if found == child.pid:
                    reaped, status = True, observed
            watched = child.pid_fd if eof else child.log_fd
            readable = select.select([watched], [], [], min((deadline - now) / NS, 0.1))[0]
            if not eof and readable:
                try:
                    data = os.read(child.log_fd, PROBE_OUTPUT + 1 - len(output))
                except BlockingIOError:
                    continue
                eof = not data
                output.extend(data)
                if len(output) > PROBE_OUTPUT:
                    raise KeyOwnerHold(HELD_PROBE)
    finally:
        if not reaped:
            with suppress(ProcessLookupError):
                if child.pid_fd is not None:
                    signal.pidfd_send_signal(child.pid_fd, signal.SIGKILL)
                else:
                    os.kill(child.pid, signal.SIGKILL)
            with suppress(ChildProcessError):
                os.waitpid(child.pid, 0)
        for fd in (child.log_fd, child.pid_fd):
            if fd is not None:
                with suppress(OSError):
                    os.close(fd)
    text = bytes(output).decode("ascii", "replace")
    if (
        status != 0
        or len(output) != PROBE_OUTPUT
        or not text.endswith("\n")
        or not _public(text[:-1])
        or text[:-1] == _ZERO
    ):
        raise KeyOwnerHold(HELD_PROBE)
    return text[:-1]


# --- generation (first start only) ----------------------------------------------------------------


def _generate(k: Any, state: ModuleType, keys: int, row: Owner) -> str:  # noqa: ANN401 -- Native kernel object.
    """Create the key ONCE in the fixed staging directory, adopt it, publish with no replace.

    A failure leaves the staging directory in place: the next start HOLDs on it (Q5), it is
    never deleted, retried or regenerated automatically.
    """
    os.mkdir(row.staging, 0o700, dir_fd=keys)
    fd = os.open(
        row.staging, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=keys
    )
    try:
        created = os.stat(row.staging, dir_fd=keys, follow_symlinks=False)
        if _dir_identity(os.fstat(fd))[:2] != _dir_identity(created)[:2]:
            raise KeyOwnerHold(HELD_CUSTODY)
        os.fchmod(fd, STAGING_MODE)  # while Root still owns it
        os.fchown(fd, row.uid, ROOT_UID)  # owner rwx; Root's group may only search (chdir)
        os.fsync(fd)
        public = _probe(k, row, keygen_program(row), row.base / row.keys / row.staging)
        # The owner is reaped: Root adopts the directory (CAP_CHOWN only, no DAC override).
        os.fchown(fd, *row.directory_owner)
        os.fchmod(fd, row.directory_mode)
        if _entries(fd) != [row.key_name]:
            raise KeyOwnerHold(HELD_CUSTODY)
        info = os.stat(row.key_name, dir_fd=fd, follow_symlinks=False)
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid) != (row.uid, row.uid)
            or stat.S_IMODE(info.st_mode) != OWNER_KEY_MODE
            or info.st_nlink != 1
            or info.st_size != KEY_BYTES
        ):
            raise KeyOwnerHold(HELD_CUSTODY)
        if row.adopt_private:
            _adopt_private(fd, row)
        _key_custody(fd, row)
        os.fsync(fd)
        held = os.fstat(fd)
        if _dir_identity(held) != _dir_identity(
            os.stat(row.staging, dir_fd=keys, follow_symlinks=False)
        ):
            raise KeyOwnerHold(HELD_CUSTODY)
        try:
            state._rename_owned_entry(keys, row.staging, row.directory)  # noqa: SLF001
        except FileExistsError:
            raise KeyOwnerHold(HELD_CUSTODY) from None
        os.fsync(keys)
        return public
    finally:
        os.close(fd)


def _adopt_private(directory: int, row: Owner) -> None:
    """bench: the reaped owner's file becomes Root 0400; Root never reads its contents."""
    os.chown(row.key_name, *row.key_owner, dir_fd=directory, follow_symlinks=False)
    fd = os.open(
        row.key_name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=directory
    )
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != KEY_BYTES:
            raise KeyOwnerHold(HELD_CUSTODY)
        os.fchmod(fd, row.key_mode)
        os.fsync(fd)
    finally:
        os.close(fd)


def _private_fd(directory: int, row: Owner) -> int:
    """bench: Root's held O_RDONLY no-follow descriptor of the adopted key (never read here)."""
    fd = os.open(
        row.key_name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=directory
    )
    info = os.fstat(fd)
    if _identity(info) != _identity(os.stat(row.key_name, dir_fd=directory, follow_symlinks=False)):
        os.close(fd)
        raise KeyOwnerHold(HELD_CUSTODY)
    return fd


# --- the owner start ------------------------------------------------------------------------------


def _pinned(state: ModuleType, parent: int, row: Owner) -> str | None:
    """sbgk's row of Root's existing pin table in trust (None: no table yet)."""
    if row.peer != "sbgk":
        return None  # the workshop never sees trader-sbox's table
    raw = _read_record(parent, "pins.json", PINS_LIMIT)
    if raw is None:
        return None
    pins = state.parse_init_pins(raw)  # Root's genuine complete table only, else HOLD
    container, key = pins[row.peer]
    if container != row.container or not _public(key) or key == _ZERO:
        raise KeyOwnerHold(HELD_CUSTODY)
    return str(key)


def ensure_identity(
    k: Any,  # noqa: ANN401 -- Native kernel object (ServiceSpec, _fork_exec, NativeClock).
    state: ModuleType,
    peer: str,
    *,
    generate: bool,
    expected: str | None = None,
) -> str:
    """Derive and compare this start's identity of ``peer``; return its public key, else HOLD.

    Runs only after the caller observed the owner's private data mount and authenticated the
    image census. ``generate`` allows the one first-start creation (ordinary owner start);
    explicit init step 0 passes False. For sbgk, an existing Root pin table's sbgk row is
    compared too (a changed or missing-pinned key freezes). ``expected`` is an already
    published public identity of the owner (the workshop's existing bench export,
    ROOT_BENCH_REVIEW_ACK c00d7001 decision1): it plays the pinned row's part, so nothing is
    generated or created (``generate`` is ignored), a missing key freezes (FROZEN_KEY_MISSING;
    a missing keys directory or base stays MISSING_IDENTITY) and a derive that differs freezes
    (FROZEN_KEY_CHANGED) BEFORE the owner record or anything else is published. The default
    None leaves every original sbgk and bench path unchanged.
    """
    row = owner(peer)
    if row.peer == "bench" and getattr(k, "PRIVATE_READ_FD", None) != PRIVATE_READ_FD:
        raise KeyOwnerHold(HELD_SEAM)  # before any filesystem effect (Q3: no literal FD7 seam)
    owned: list[int] = []
    try:
        create = generate and expected is None  # a published identity is never generated
        return _ensure(k, state, row, owned, generate=create, expected=expected)
    except KeyOwnerHold:
        raise
    except FileNotFoundError:
        raise KeyOwnerHold(MISSING_IDENTITY) from None
    except (OSError, ValueError, RuntimeError):
        raise KeyOwnerHold(HELD_CUSTODY) from None
    finally:
        for fd in reversed(owned):
            with suppress(OSError):
                os.close(fd)


def _directories(
    declared: _Declared,
    state: ModuleType,
    base: int,
    row: Owner,
    owned: list[int],
    *,
    generate: bool,
) -> tuple[int, int, bool]:
    """The held keys and identity-parent directories, and whether Root's init has started.

    Leftover directory temporaries HOLD before any directory is published, and the identity
    record's own temporary before the record is read (exact lstats, nothing listed). Once Root's
    init recorded the pinned table's hash (INIT_INTENT or INIT_RESULT), the sbgk key is never
    generated again and a missing keys or trust directory is a missing pinned identity, never
    re-created. A publication is preceded by the start's kernel declarations (review S1 A1).
    """
    _publish_leftovers(base, row)
    started = row.peer == "sbgk" and _init_started(base)
    create = generate and not started
    root = (ROOT_UID, ROOT_UID)
    try:
        keys = _child_dir(
            state, base, row.keys, root, row.keys_mode, create=create, declared=declared
        )
        owned.append(keys)
        parent = keys
        if row.identity_parent == ("trust",):
            parent = _child_dir(state, base, "trust", root, 0o700, create=create, declared=declared)
            owned.append(parent)
    except FileNotFoundError:
        if started:
            raise KeyOwnerHold(FROZEN_KEY_MISSING) from None
        raise
    _leftover(parent, _temporary(row.identity_name))
    return keys, parent, started


def _ensure(
    k: Any,  # noqa: ANN401 -- Native kernel object.
    state: ModuleType,
    row: Owner,
    owned: list[int],
    *,
    generate: bool,
    expected: str | None,
) -> str:
    declared = _Declared(k, row)
    base = _hold_dir(None, row.base, (ROOT_UID, ROOT_UID), BASE_MODE)
    owned.append(base)
    keys, parent, started = _directories(declared, state, base, row, owned, generate=generate)
    if row.identity_parent == ("trust",):
        entries = set(_entries(keys))
    else:
        entries = set(_entries(keys)) - {row.identity_name}
    if row.staging in entries:
        raise KeyOwnerHold(HELD_LEFTOVER)  # preserved for explicit recovery, never deleted
    if entries - {row.directory}:
        raise KeyOwnerHold(HELD_CUSTODY)
    raw = _read_record(parent, row.identity_name, IDENTITY_LIMIT)
    recorded = None if raw is None else parse_identity(raw, row)
    pinned = _pinned(state, parent, row)
    generated = None
    if row.directory not in entries:
        if recorded is not None or pinned is not None or expected is not None or started:
            raise KeyOwnerHold(FROZEN_KEY_MISSING)  # never regenerate a published key
        if not generate:
            raise KeyOwnerHold(MISSING_IDENTITY)
        declared.declare()  # before the staging directory, this start's first effect (S1 A1)
        generated = _generate(declared, state, keys, row)
    directory = _hold_dir(keys, row.directory, row.directory_owner, row.directory_mode)
    owned.append(directory)
    _key_custody(directory, row)
    private = None
    if row.peer == "bench":
        private = _private_fd(directory, row)
        owned.append(private)
    derived = _probe(
        declared, row, derive_program(row), row.base / row.keys / row.directory, private=private
    )
    if generated is not None and derived != generated:
        raise KeyOwnerHold(HELD_PROBE)  # generation stdout alone is never the identity
    if any(known is not None and known != derived for known in (recorded, pinned, expected)):
        raise KeyOwnerHold(FROZEN_KEY_CHANGED)  # before the record is published (decision1)
    _key_custody(directory, row)
    if recorded is None:
        _publish_identity(state, parent, row, derived)
    return derived


def _publish_identity(state: ModuleType, parent: int, row: Owner, key: str) -> None:
    """The derived identity, written once as a root 0400 single-link record (no replace).

    The bytes go to the one fixed temporary ``.<identity>.new`` (the exact name the next start
    lstats) and are published by renameat2 no-replace. On this call's own failure only the very
    inode it created is unlinked; a crash leaves it in place to HOLD (Q5).
    """
    raw = encode_identity(row, key)
    temporary = _temporary(row.identity_name)
    fd = os.open(
        temporary,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        RECORD_MODE,
        dir_fd=parent,
    )
    created = os.fstat(fd)
    published = False
    try:
        view = memoryview(raw)
        while view:
            view = view[os.write(fd, view) :]
        os.fsync(fd)
        state._rename_owned_entry(parent, temporary, row.identity_name)  # noqa: SLF001 -- Same IMAGE owner.
        published = True
        os.fsync(parent)
    finally:
        try:
            if not published:
                _discard(parent, temporary, created)
        finally:
            os.close(fd)
    stored = _read_record(parent, row.identity_name, IDENTITY_LIMIT)
    if stored is None or parse_identity(stored, row) != key:
        raise KeyOwnerHold(HELD_CUSTODY)


def _discard(parent: int, name: str, created: os.stat_result) -> None:
    """Unlink this call's own unpublished temporary: only the very inode it created, else HOLD."""
    try:
        named = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        raise KeyOwnerHold(HELD_CUSTODY) from None  # never MISSING_IDENTITY for a vanished temp
    if (named.st_dev, named.st_ino) != (created.st_dev, created.st_ino):
        raise KeyOwnerHold(HELD_CUSTODY)  # another entry took the fixed name: kept, never unlinked
    os.unlink(name, dir_fd=parent)
    os.fsync(parent)


# --- ROLE=workshop: the bench first start and its Root export (ROOT_BENCH_LEAF_ACK S3/S4) --------


def _export_directory(owned: list[int]) -> int:
    """The held si-out: a Root 0755 directory under the Root 0755 /data, else HOLD.

    Never created, listed, chmodded, chowned or repaired: a fresh RouterOS 0777 mount root HOLDs
    (ACK Q-B1), as does a missing one.
    """
    try:
        parent = _hold_dir(None, SI_OUT.parent, (ROOT_UID, ROOT_UID), BASE_MODE)
        owned.append(parent)
        directory = _hold_dir(parent, SI_OUT.name, (ROOT_UID, ROOT_UID), EXPORT_PARENT_MODE)
        owned.append(directory)
    except (KeyOwnerHold, FileNotFoundError):
        raise KeyOwnerHold(HELD_EXPORT_TRANSPORT) from None
    return directory


def _existing_export(directory: int, row: Owner) -> str | None:
    """The exported key of an exact Root 0444 single-link closed record, None when absent.

    Any other entry at the export name HOLDs; it is never repaired, chmodded or deleted.
    """
    try:
        fd = os.open(
            row.identity_name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=directory,
        )
    except FileNotFoundError:
        return None
    except OSError:
        raise KeyOwnerHold(HELD_EXPORT_CUSTODY) from None
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid) != (ROOT_UID, ROOT_UID)
            or stat.S_IMODE(info.st_mode) != EXPORT_MODE
            or info.st_nlink != 1
            or not 0 < info.st_size <= IDENTITY_LIMIT
            or _identity(info)
            != _identity(os.stat(row.identity_name, dir_fd=directory, follow_symlinks=False))
        ):
            raise KeyOwnerHold(HELD_EXPORT_CUSTODY)  # noqa: TRY301 -- One fixed export word.
        raw = os.pread(fd, IDENTITY_LIMIT + 1, 0)
        if len(raw) != info.st_size or _identity(os.fstat(fd)) != _identity(info):
            raise KeyOwnerHold(HELD_EXPORT_CUSTODY)  # noqa: TRY301
        return parse_identity(raw, row)
    except (KeyOwnerHold, OSError):
        raise KeyOwnerHold(HELD_EXPORT_CUSTODY) from None
    finally:
        os.close(fd)


def _publish_export(state: ModuleType, directory: int, row: Owner, key: str) -> None:
    """The derived identity, published once as the Root 0444 export (no replace).

    The ``_publish_identity`` discipline with the export mode: the bytes go to the one fixed
    temporary (O_EXCL, 0400 until written), Root fchmods its own file to 0444 before the
    renameat2 no-replace, and the published record must read back as exactly ``key``. On this
    call's own failure only the very inode it created is unlinked; a crash leaves it to HOLD.
    """
    raw = encode_identity(row, key)
    temporary = _temporary(row.identity_name)
    fd = os.open(
        temporary,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        RECORD_MODE,
        dir_fd=directory,
    )
    created = os.fstat(fd)
    published = False
    try:
        view = memoryview(raw)
        while view:
            view = view[os.write(fd, view) :]
        os.fsync(fd)
        os.fchmod(fd, EXPORT_MODE)  # Root owns it: no CAP_FOWNER needed
        os.fsync(fd)
        state._rename_owned_entry(directory, temporary, row.identity_name)  # noqa: SLF001 -- Same IMAGE owner.
        published = True
        os.fsync(directory)
    finally:
        try:
            if not published:
                _discard(directory, temporary, created)
        finally:
            os.close(fd)
    if _existing_export(directory, row) != key:
        raise KeyOwnerHold(HELD_EXPORT_CUSTODY)


def workshop_first_start(
    k: Any,  # noqa: ANN401 -- Native kernel object (ServiceSpec, _fork_exec, NativeClock, FD7).
    state: ModuleType,
) -> str:
    """ROLE=workshop: derive bench (the first start creates it once), then export it (S4).

    Order: si-out custody and its export leftover, the existing export (read only), then
    ``ensure_identity(bench)``, which may generate ONLY when the export is absent too (ACK
    Q-B8); an export without the private key is FROZEN_KEY_MISSING, never a new key. An
    existing export is passed in as ``expected`` (ROOT_BENCH_REVIEW_ACK c00d7001 decision1,
    sbgk's pinned-row discipline), so a derive that differs freezes (FROZEN_KEY_CHANGED) before
    the owner record is published or anything else changes, every byte and inode kept. Then
    the export is published, or the existing one must equal the derive (else
    FROZEN_KEY_CHANGED, never replaced). Returns the exported public key, else one fixed
    HOLD/FROZEN word. Caller: the image Root after the observed mounts and the census; nothing
    here is READY or a job.
    """
    row = owner("bench")
    owned: list[int] = []
    try:
        directory = _export_directory(owned)
        _leftover(directory, _temporary(row.identity_name))
        exported = _existing_export(directory, row)
        try:
            key = ensure_identity(k, state, "bench", generate=exported is None, expected=exported)
        except KeyOwnerHold as hold:
            if exported is not None and hold.word == MISSING_IDENTITY:
                raise KeyOwnerHold(FROZEN_KEY_MISSING) from None  # PLAN:369: never a new key
            raise
        if exported is None:
            try:
                _publish_export(state, directory, row, key)
            except (KeyOwnerHold, OSError):
                raise KeyOwnerHold(HELD_EXPORT_CUSTODY) from None
        elif exported != key:
            raise KeyOwnerHold(FROZEN_KEY_CHANGED)  # noqa: TRY301 -- Never replaced or re-pinned here.
    except KeyOwnerHold:
        raise
    except FileNotFoundError:
        raise KeyOwnerHold(HELD_EXPORT_TRANSPORT) from None
    except (OSError, ValueError, RuntimeError):
        raise KeyOwnerHold(HELD_CUSTODY) from None
    else:
        return key
    finally:
        for fd in reversed(owned):
            with suppress(OSError):
                os.close(fd)


def _owner_record(row: Owner, owned: list[int]) -> str:
    """bench's immutable identity record over exactly its Root 0400 key (stat only, never read).

    Read only: the base, keys and key directory custody, the fixed leftovers and the record.
    A missing key directory (or keys) raises FileNotFoundError or FROZEN_KEY_MISSING.
    """
    base = _hold_dir(None, row.base, (ROOT_UID, ROOT_UID), BASE_MODE)
    owned.append(base)
    _publish_leftovers(base, row)
    keys = _hold_dir(base, row.keys, (ROOT_UID, ROOT_UID), row.keys_mode)
    owned.append(keys)
    _leftover(keys, _temporary(row.identity_name))
    entries = set(_entries(keys)) - {row.identity_name}
    if row.staging in entries:
        raise KeyOwnerHold(HELD_LEFTOVER)
    if entries - {row.directory}:
        raise KeyOwnerHold(HELD_CUSTODY)
    if row.directory not in entries:
        raise KeyOwnerHold(FROZEN_KEY_MISSING)
    directory = _hold_dir(keys, row.directory, row.directory_owner, row.directory_mode)
    owned.append(directory)
    _key_custody(directory, row)
    raw = _read_record(keys, row.identity_name, IDENTITY_LIMIT)
    if raw is None:
        raise KeyOwnerHold(MISSING_IDENTITY)
    return parse_identity(raw, row)


def workshop_health() -> str:
    """ROLE=workshop health (ACK Q-B7): the existing export and the owner's custody, read only.

    No derive, generation, repair, probe, key read, publication or first-start re-entry: the
    si-out custody, the export (present, Root 0444, closed record) and the owner's immutable
    identity record over exactly its Root 0400 key must agree. It reports exported metadata
    only, never a cryptographic re-derivation, READY or job readiness. A missing export is
    MISSING_IDENTITY, a missing key FROZEN_KEY_MISSING, a differing one FROZEN_KEY_CHANGED.
    """
    row = owner("bench")
    owned: list[int] = []
    try:
        directory = _export_directory(owned)
        _leftover(directory, _temporary(row.identity_name))
        exported = _existing_export(directory, row)
        if exported is None:
            raise KeyOwnerHold(MISSING_IDENTITY)  # noqa: TRY301 -- One fixed health word.
        if _owner_record(row, owned) != exported:
            raise KeyOwnerHold(FROZEN_KEY_CHANGED)  # noqa: TRY301
    except KeyOwnerHold:
        raise
    except FileNotFoundError:
        raise KeyOwnerHold(FROZEN_KEY_MISSING) from None
    except (OSError, ValueError, RuntimeError):
        raise KeyOwnerHold(HELD_CUSTODY) from None
    else:
        return exported
    finally:
        for fd in reversed(owned):
            with suppress(OSError):
                os.close(fd)
