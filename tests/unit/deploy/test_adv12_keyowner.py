# IMAGE standalone deploy namespace.
# ruff: noqa: INP001
"""ADV-12 first-start key owners (sbgk 1011, bench 1210): Linux DATA controls.

ROOT_SI9_KEY_OWNER_ABI_ACK a17c8d43. The owner rows' uids, Root's uid and the fixed paths are
module literals projected onto a tmp tree owned by the test uid; the probe interpreter is this
test Python (same ``cryptography`` raw32 Ed25519 calls as the bootstrap venv). The probes are
REAL child processes started through the real ``supervisor._fork_exec`` (bench: through the
kernel's real FD7 private-read seam ``supervisor.PRIVATE_READ_FD``). Crypto, no-follow checks,
descriptor slots and renameat2 no-replace are real. Nothing here is native Root/1011/1210
custody, DAC or production provenance; those native controls stay owed to the router
(C-SB-ADV12-1..4).
"""

from __future__ import annotations

import ast
import errno
import hashlib
import json
import os
import select
import signal
import sys
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from deploy.router import adv12_keyowner as keyowner
from deploy.router import safebox_state as state
from deploy.router import supervisor as sup
from deploy.router import supervisor_image as image

if TYPE_CHECKING:
    from collections.abc import Callable

DEPLOY = Path(__file__).resolve().parents[3] / "deploy/router"


def public_of(raw: bytes) -> str:
    return (
        Ed25519PrivateKey.from_private_bytes(raw)
        .public_key()
        .public_bytes(Encoding.Raw, PublicFormat.Raw)
        .hex()
    )


def fresh_public() -> str:
    return (
        Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    )


@dataclass
class Spec:
    """ServiceSpec stand-in: the argv is run unchanged as the test uid (DATA, not a drop)."""

    name: str
    argv: tuple[str, ...]
    cwd: Path

    def command(self) -> tuple[str, ...]:
        return self.argv

    def environment(self) -> dict[str, str]:
        return sup.ServiceSpec("sshd", (sys.executable,), self.cwd).environment()


@dataclass
class Kernel:
    """The kernel surface the owner uses; ``_fork_exec`` is the real supervisor spawner.

    ``PRIVATE_READ_FD`` is the real kernel's own declaration; ``forks`` records each spawn's
    keyword names and, for a private read, the (dev, ino, mode) of the descriptor handed over.
    """

    spawned: list[tuple[str, str, str]] = field(default_factory=list)
    forks: list[tuple[tuple[str, ...], tuple[int, int, int] | None]] = field(default_factory=list)
    fork: Callable[..., object] = sup._fork_exec
    NativeClock: type = sup.NativeClock
    SupervisorError: type = sup.SupervisorError
    PRIVATE_READ_FD: int | None = sup.PRIVATE_READ_FD

    def ServiceSpec(self, name: str, argv: tuple[str, ...], cwd: Path) -> Spec:  # noqa: N802 -- Kernel API name.
        program = argv[-1]
        kind = "keygen" if "generate()" in program else "derive"
        self.spawned.append((name, kind, str(cwd)))
        return Spec(name, argv, cwd)

    def _fork_exec(self, *args: object, **kwargs: object) -> object:
        private = kwargs.get("private_read")
        handed = None
        if type(private) is int:
            info = os.fstat(private)
            handed = (info.st_dev, info.st_ino, info.st_mode & 0o7777)
        self.forks.append((tuple(sorted(kwargs)), handed))
        return self.fork(*args, **kwargs)


@dataclass
class World:
    sb: Path
    si: Path

    @property
    def keys(self) -> Path:
        return self.sb / "keys"

    @property
    def directory(self) -> Path:
        return self.keys / "sbgk"

    @property
    def key(self) -> Path:
        return self.directory / "sbgk.key"

    @property
    def identity(self) -> Path:
        return self.sb / "trust" / "sbgk.identity"


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    uid = os.getuid()
    assert uid != 0  # the owner and Root uids are projected onto this non-root uid...
    assert uid == os.getgid()  # ...whose group id is the same number
    base = tmp_path.resolve()
    sb = base / "sb"
    sb.mkdir()
    sb.chmod(0o755)
    si = base / "si"
    for name in ("ROOT_UID", "SBGK_UID", "BENCH_UID"):
        monkeypatch.setattr(keyowner, name, uid)
    monkeypatch.setattr(keyowner, "SB", sb)
    monkeypatch.setattr(keyowner, "SI", si)
    monkeypatch.setattr(keyowner, "PYTHON", sys.executable)
    monkeypatch.setattr(state, "ROOT_UID", uid)
    monkeypatch.setattr(state, "MOUNT", sb)
    return World(sb, si)


def ensure(kernel: Kernel, *, generate: bool = True) -> str:
    return keyowner.ensure_identity(kernel, state, "sbgk", generate=generate)


def held(kernel: Kernel, word: str, *, generate: bool = True) -> None:
    with pytest.raises(keyowner.KeyOwnerHold) as excinfo:
        ensure(kernel, generate=generate)
    assert excinfo.value.word == word
    assert str(excinfo.value) == word


def mode(path: Path) -> int:
    return path.lstat().st_mode & 0o7777


def write_pins(world: World, sbgk: str, bench: str) -> None:
    raw = (
        b'{"format":1,"pins":{"bench":{"container":"trader-workshop","key":"'
        + bench.encode()
        + b'"},"sbgk":{"container":"trader-sbox","key":"'
        + sbgk.encode()
        + b'"}},"seq":1}'
    )
    path = world.sb / "trust" / "pins.json"
    path.write_bytes(raw)
    path.chmod(0o400)


# --- first start, restart, crash recovery ---------------------------------------------------------


def test_first_start_generates_one_owner_key_and_publishes_its_derived_identity(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    kernel = Kernel()
    public = ensure(kernel)
    raw = world.key.read_bytes()
    assert len(raw) == keyowner.KEY_BYTES
    assert public == public_of(raw)
    assert (mode(world.keys), mode(world.directory), mode(world.key)) == (0o711, 0o750, 0o600)
    assert mode(world.sb / "trust") == 0o700
    assert sorted(item.name for item in world.keys.iterdir()) == ["sbgk"]
    assert sorted(item.name for item in world.directory.iterdir()) == ["sbgk.key"]
    record = world.identity.read_bytes()
    assert record == (
        b'{"container":"trader-sbox","format":"trader.adv12-identity.v1","id":"sbgk","key":"'
        + public.encode()
        + b'"}\n'
    )
    assert (mode(world.identity), world.identity.stat().st_nlink) == (0o400, 1)
    assert [(name, kind) for name, kind, _cwd in kernel.spawned] == [
        ("sbgk", "keygen"),
        ("sbgk", "derive"),
    ]
    assert kernel.spawned[0][2] == str(world.keys / ".sbgk.new")
    assert kernel.spawned[1][2] == str(world.directory)
    captured = capsys.readouterr()
    for secret in (raw.hex(), raw.hex().upper()):
        assert secret not in record.decode()
        assert secret not in captured.out + captured.err


def test_restart_rederives_and_never_runs_the_generator(world: World) -> None:
    public = ensure(Kernel())
    before = (world.key.stat(), world.key.read_bytes(), world.identity.read_bytes())
    restart = Kernel()
    assert ensure(restart) == public
    assert [kind for _name, kind, _cwd in restart.spawned] == ["derive"]
    after = world.key.stat()
    assert (after.st_ino, after.st_mtime_ns) == (before[0].st_ino, before[0].st_mtime_ns)
    assert (world.key.read_bytes(), world.identity.read_bytes()) == before[1:]


def test_crash_after_key_publication_recovers_the_same_identity(world: World) -> None:
    ensure(Kernel())
    record = world.identity.read_bytes()
    world.identity.unlink()  # power cut after the NOREPLACE rename, before the identity
    restart = Kernel()
    ensure(restart)
    assert world.identity.read_bytes() == record
    assert [kind for _name, kind, _cwd in restart.spawned] == ["derive"]


# --- frozen: changed or missing-pinned keys are never regenerated -----------------------------


def test_identity_without_key_freezes_and_never_regenerates(world: World, tmp_path: Path) -> None:
    ensure(Kernel())
    world.directory.rename(tmp_path / "moved-away")
    kernel = Kernel()
    held(kernel, keyowner.FROZEN_KEY_MISSING)
    assert kernel.spawned == []
    assert sorted(item.name for item in world.keys.iterdir()) == []


def test_pins_row_without_key_or_identity_freezes_and_never_regenerates(world: World) -> None:
    for name, wanted in (("keys", 0o711), ("trust", 0o700)):
        (world.sb / name).mkdir()
        (world.sb / name).chmod(wanted)
    write_pins(world, fresh_public(), fresh_public())
    kernel = Kernel()
    held(kernel, keyowner.FROZEN_KEY_MISSING)
    assert kernel.spawned == []
    assert not world.directory.exists()
    assert not world.identity.exists()


def test_key_rewritten_in_place_freezes(world: World) -> None:
    ensure(Kernel())
    record = world.identity.read_bytes()
    world.key.chmod(0o600)
    world.key.write_bytes(Ed25519PrivateKey.generate().private_bytes_raw())
    held(Kernel(), keyowner.FROZEN_KEY_CHANGED)
    assert world.identity.read_bytes() == record


def test_a_different_pinned_row_freezes(world: World) -> None:
    ensure(Kernel())
    write_pins(world, fresh_public(), fresh_public())
    held(Kernel(), keyowner.FROZEN_KEY_CHANGED)


def test_the_matching_pinned_row_is_accepted(world: World) -> None:
    public = ensure(Kernel())
    write_pins(world, public, fresh_public())
    assert ensure(Kernel()) == public


# --- custody anomalies HOLD and are never repaired -------------------------------------------


def _damage(world: World, tmp_path: Path, damage: str) -> Callable[[], object]:  # noqa: PLR0911 -- One closed anomaly table.
    """Apply one anomaly; return an observation that must be unchanged by the refusal."""
    if damage == "key-symlink":
        world.key.rename(tmp_path / "real.key")
        world.key.symlink_to(tmp_path / "real.key")
        return world.key.readlink
    if damage == "key-second-link":
        os.link(world.key, tmp_path / "alias.key")
        return lambda: world.key.stat().st_nlink
    if damage == "key-mode":
        world.key.chmod(0o640)
        return lambda: mode(world.key)
    if damage == "key-size":
        world.key.write_bytes(world.key.read_bytes()[:31])
        return world.key.read_bytes
    if damage == "extra-entry":
        (world.directory / "extra").write_bytes(b"")
        return lambda: sorted(item.name for item in world.directory.iterdir())
    if damage == "directory-mode":
        world.directory.chmod(0o755)
        return lambda: mode(world.directory)
    if damage == "keys-mode":
        world.keys.chmod(0o755)
        return lambda: mode(world.keys)
    if damage == "foreign-entry":
        (world.keys / "stranger").mkdir()
        return lambda: sorted(item.name for item in world.keys.iterdir())
    record = world.identity.read_bytes()
    replacement = {
        "identity-noncanonical": record.replace(b'","', b'", "', 1),
        "identity-wrong-id": record.replace(b'"id":"sbgk"', b'"id":"bench"'),
        "identity-wrong-container": record.replace(b"trader-sbox", b"trader-vps"),
        "identity-no-lf": record[:-1],
        "identity-extra-field": record.replace(b'{"container"', b'{"by":"x","container"'),
        "identity-oversize": record[:-1] + b" " * 1024 + b"\n",
    }.get(damage)
    if replacement is not None:
        world.identity.unlink()
        world.identity.write_bytes(replacement)
        world.identity.chmod(0o400)
        return world.identity.read_bytes
    assert damage == "identity-mode"
    world.identity.chmod(0o444)
    return lambda: mode(world.identity)


@pytest.mark.parametrize(
    "damage",
    [
        "key-symlink",
        "key-second-link",
        "key-mode",
        "key-size",
        "extra-entry",
        "directory-mode",
        "keys-mode",
        "foreign-entry",
        "identity-noncanonical",
        "identity-wrong-id",
        "identity-wrong-container",
        "identity-no-lf",
        "identity-extra-field",
        "identity-oversize",
        "identity-mode",
    ],
)
def test_custody_anomalies_are_held_never_repaired(
    world: World, tmp_path: Path, damage: str
) -> None:
    ensure(Kernel())
    observe = _damage(world, tmp_path, damage)
    before = observe()
    kernel = Kernel()
    held(kernel, keyowner.HELD_CUSTODY)
    assert observe() == before  # never chmodded, chowned, rewritten or deleted
    assert all(kind != "keygen" for _name, kind, _cwd in kernel.spawned)


def test_a_leftover_staging_directory_holds_and_is_preserved(world: World) -> None:
    (world.sb / "keys").mkdir()
    (world.sb / "keys").chmod(0o711)
    staging = world.keys / ".sbgk.new"
    staging.mkdir()
    (staging / "sbgk.key").write_bytes(b"\x01" * 32)
    kernel = Kernel()
    held(kernel, keyowner.HELD_LEFTOVER)
    assert kernel.forks == []  # no process ran
    # Only the start's declarations (review S1 A1): the absent trust directory is this start's
    # first effect, so both probes are declared before it and the staging HOLD comes after.
    assert [(name, kind) for name, kind, _cwd in kernel.spawned] == [
        ("sbgk", "keygen"),
        ("sbgk", "derive"),
    ]
    assert (staging / "sbgk.key").read_bytes() == b"\x01" * 32  # preserved for recovery


def test_missing_private_data_creates_nothing(world: World) -> None:
    world.sb.rmdir()
    kernel = Kernel()
    held(kernel, keyowner.MISSING_IDENTITY)
    assert kernel.spawned == []
    assert not world.sb.exists()


def test_init_step_zero_never_generates(world: World) -> None:
    kernel = Kernel()
    held(kernel, keyowner.MISSING_IDENTITY, generate=False)
    assert kernel.spawned == []
    assert sorted(item.name for item in world.sb.iterdir()) == []


# --- the fixed probes: output, lifetime and DERIVE equality --------------------------------------


@pytest.mark.parametrize(
    "program",
    [
        "import sys; sys.exit(3)",
        "import sys; sys.stdout.write('not hex' + chr(10))",
        "import sys; sys.stdout.write('0' * 64 + chr(10))",
        "import sys; sys.stdout.write('ab' * 33)",
        "import sys; sys.stdout.write('ab' * 32)",
        "import sys; sys.stdout.write('AB' * 32 + chr(10))",
        "import sys; sys.stdout.write('ab' * 32 + chr(10)); sys.exit(1)",
        "import time; time.sleep(30)",
    ],
)
def test_probe_output_and_lifetime_refusals_publish_nothing(
    world: World, monkeypatch: pytest.MonkeyPatch, program: str
) -> None:
    monkeypatch.setattr(keyowner, "PROBE_SECONDS", 2)
    monkeypatch.setattr(keyowner, "keygen_program", lambda _row: program)
    started = sup.NativeClock.mono_ns()
    held(Kernel(), keyowner.HELD_PROBE)
    assert sup.NativeClock.mono_ns() - started < 10 * keyowner.NS  # killed and reaped
    assert not world.directory.exists()
    assert not world.identity.exists()
    assert (world.keys / ".sbgk.new").exists()  # the next start HOLDs on it (Q5)


def test_generation_stdout_alone_is_never_the_identity(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = fresh_public()
    monkeypatch.setattr(
        keyowner,
        "derive_program",
        lambda _row: f"import sys; sys.stdout.write({other!r} + chr(10))",
    )
    held(Kernel(), keyowner.HELD_PROBE)
    assert not world.identity.exists()


# --- literal rows, codec and import boundary ------------------------------------------------------


def test_owner_rows_are_the_acknowledged_literals() -> None:
    sbgk = keyowner.owner("sbgk")
    assert (sbgk.peer, sbgk.container, sbgk.service, sbgk.uid) == (
        "sbgk",
        "trader-sbox",
        "sbgk",
        1011,
    )
    assert (sbgk.base, sbgk.keys, sbgk.keys_mode) == (Path("/data/sb"), "keys", 0o711)
    assert (sbgk.directory, sbgk.directory_owner, sbgk.directory_mode) == ("sbgk", (0, 1011), 0o750)
    assert (sbgk.key_name, sbgk.key_owner, sbgk.key_mode) == ("sbgk.key", (1011, 1011), 0o600)
    assert (sbgk.identity_parent, sbgk.identity_name) == (("trust",), "sbgk.identity")
    bench = keyowner.owner("bench")
    assert (bench.peer, bench.container, bench.service, bench.uid) == (
        "bench",
        "trader-workshop",
        "bench",
        1210,
    )
    assert (bench.base, bench.keys, bench.keys_mode) == (Path("/data/si"), "keys", 0o700)
    assert (bench.directory, bench.directory_owner, bench.directory_mode) == (
        "bench",
        (0, 0),
        0o700,
    )
    assert (bench.key_name, bench.key_owner, bench.key_mode) == ("bench.key", (0, 0), 0o400)
    assert (bench.identity_parent, bench.identity_name) == (("keys",), "bench.identity")
    assert (sbgk.adopt_private, bench.adopt_private) == (False, True)
    assert keyowner.PRIVATE_READ_FD == 7
    for caller_chosen in ("core", "root", "../sbgk", "SBGK"):
        with pytest.raises(keyowner.KeyOwnerHold):
            keyowner.owner(caller_chosen)


def test_identity_codec_is_the_closed_canonical_record() -> None:
    row = keyowner.owner("sbgk")
    public = fresh_public()
    raw = keyowner.encode_identity(row, public)
    assert raw.endswith(b"}\n")
    assert keyowner.parse_identity(raw, row) == public
    with pytest.raises(keyowner.KeyOwnerHold):
        keyowner.parse_identity(raw, keyowner.owner("bench"))
    for bad in ("0" * 64, public.upper(), public[:-1], public + "\n"):
        with pytest.raises(keyowner.KeyOwnerHold):
            keyowner.encode_identity(row, bad)
    for damaged in (
        raw.replace(b'"key":', b'"key":"x","key":', 1),
        raw.replace(b'"format":"trader.adv12-identity.v1"', b'"format":1'),
        raw + b"\n",
    ):
        with pytest.raises(keyowner.KeyOwnerHold):
            keyowner.parse_identity(damaged, row)


def test_module_imports_no_trader_package_and_no_pa2_generator() -> None:
    for name in ("adv12_keyowner.py", "adv12_pins.py"):
        tree = ast.parse((DEPLOY / name).read_text(encoding="utf-8"))
        imported = {
            alias.name.split(".")[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        } | {
            (node.module or "").split(".")[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
        }
        assert imported <= {
            "__future__",
            "contextlib",
            "dataclasses",
            "json",
            "os",
            "pathlib",
            "re",
            "select",
            "signal",
            "stat",
            "sys",
            "types",
            "typing",
        }, name
        source = (DEPLOY / name).read_text(encoding="utf-8")
        for forbidden in ("trader_safebox", "peerauth", "_new_key", "write_offer", "pin_offers"):
            assert forbidden not in source, (name, forbidden)
    for program in (
        keyowner.keygen_program(keyowner.owner("sbgk")),
        keyowner.derive_program(keyowner.owner("sbgk")),
        keyowner.derive_program(keyowner.owner("bench")),
    ):
        compile(program, "<probe>", "exec")
        assert "trader" not in program
        assert "argv" not in program
        assert "print(" not in program  # one fixed stdout line written explicitly


# --- the real kernel: the sbgk and bench rows (S2) and the FD7 private-read seam (S1) -----------


def test_the_kernel_declares_the_literal_sbgk_service_row() -> None:
    spec = sup.ServiceSpec("sbgk", ("/opt/sbox-bootstrap/venv/bin/python",), Path("/"))
    command = spec.command()
    assert command[:3] == ("/usr/bin/setpriv", "--reuid=1011", "--regid=1011")
    assert "--clear-groups" in command
    assert spec.environment()["HOME"] == "/"
    with pytest.raises(sup.SupervisorError, match=r"^sbgk groups refused$"):
        sup.ServiceSpec("sbgk", ("/bin/true",), Path("/"), supplementary_groups=(1010,))
    with pytest.raises(sup.SupervisorError, match=r"^service declaration refused$"):
        sup.ServiceSpec("bench2", ("/bin/true",), Path("/"))  # bench's row: the test below


@pytest.mark.parametrize("groups", [(1210,), (0,), (1011,)])
def test_the_kernel_declares_the_literal_bench_service_row(groups: tuple[int, ...]) -> None:
    """ROOT_BENCH_LEAF_ACK S2: bench is the literal 1210 row, no groups, HOME "/"."""
    spec = sup.ServiceSpec("bench", ("/opt/sbox-bootstrap/venv/bin/python",), Path("/"))
    command = spec.command()
    assert command[:3] == ("/usr/bin/setpriv", "--reuid=1210", "--regid=1210")
    assert "--clear-groups" in command
    assert not any(word.startswith("--groups=") for word in command)
    assert {"--no-new-privs", "--bounding-set=-all", "--ambient-caps=-all"} <= set(command)
    assert spec.environment()["HOME"] == "/"  # no home is created, no writable fallback
    assert keyowner.owner("bench").uid == keyowner.BENCH_UID == 1210 == sup._UIDS["bench"]
    with pytest.raises(sup.SupervisorError, match=r"^bench groups refused$"):
        sup.ServiceSpec("bench", ("/bin/true",), Path("/"), supplementary_groups=groups)
    for name in ("bench2", "workshop", "bench@1210"):
        with pytest.raises(sup.SupervisorError, match=r"^service declaration refused$"):
            sup.ServiceSpec(name, ("/bin/true",), Path("/"))


def test_the_kernel_declares_the_literal_private_read_slot_apart_from_every_other_slot() -> None:
    assert sup.PRIVATE_READ_FD == keyowner.PRIVATE_READ_FD == 7
    assert sup.PRIVATE_READ_FD not in {sup.KEY_FD, sup.HELPER_READY_FD, *sup.SBOX_METADATA_FDS}
    assert "fd = 7\n" in keyowner.derive_program(keyowner.owner("bench"))  # the slot, no path
    assert "fd = 7\n" not in keyowner.derive_program(keyowner.owner("sbgk"))
    assert Kernel().PRIVATE_READ_FD == sup.PRIVATE_READ_FD  # the DATA kernel uses the real one


_SLOT_PROBE = """
import fcntl, hashlib, json, os
rows = {}
for name in sorted(os.listdir('/proc/self/fd'), key=int):
    fd = int(name)
    if fd > 2:
        try:
            os.fstat(fd)
        except OSError:
            continue
        flags = fcntl.fcntl(fd, fcntl.F_GETFL)
        link = os.readlink(f'/proc/self/fd/{fd}')
        rows[fd] = [link, flags & os.O_ACCMODE, bool(flags & os.O_PATH)]
print(json.dumps({'rows': rows, 'digest': hashlib.sha256(os.pread(7, 1024, 0)).hexdigest()}))
"""


def _fds() -> set[int]:
    return {int(entry.name) for entry in Path("/proc/self/fd").iterdir()}


def _forbidden_fork() -> int:
    raise AssertionError("a refused private read must never reach the fork")


def _environment(cwd: Path) -> dict[str, str]:
    return sup.ServiceSpec("sshd", (sys.executable,), cwd).environment()


def _private_file(path: Path, data: bytes = b"\x01" * 32) -> int:
    path.write_bytes(data)
    path.chmod(0o400)
    return os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)


def _drain(child: sup.Child) -> tuple[bytes, int]:
    """One real child's whole output and exit code within a bounded 5 s."""
    output = bytearray()
    deadline = sup.NativeClock.mono_ns() + 5 * sup.NS
    try:
        while True:
            remaining = (deadline - sup.NativeClock.mono_ns()) / sup.NS
            assert remaining > 0, "synthetic child exceeded its bounded deadline"
            if not select.select([child.log_fd], [], [], remaining)[0]:
                continue
            try:
                part = os.read(child.log_fd, 65536)
            except BlockingIOError:
                continue
            if not part:
                break
            output.extend(part)
        _, status = os.waitpid(child.pid, 0)
        return bytes(output), os.waitstatus_to_exitcode(status)
    except BaseException:
        os.kill(child.pid, signal.SIGKILL)
        os.waitpid(child.pid, 0)
        raise
    finally:
        os.close(child.log_fd)


def test_a_real_child_keeps_exactly_the_private_read_slot_7_read_only(tmp_path: Path) -> None:
    """S1: the held O_RDONLY file reaches the child ONLY as slot 7; no FD3, 4, 5, 6 or other."""
    data = b"\x02" * 32
    path = tmp_path / "private.key"
    private = _private_file(path, data)
    try:
        before = _fds()
        child = sup._fork_exec(
            (sys.executable, "-I", "-c", _SLOT_PROBE),
            tmp_path,
            _environment(tmp_path),
            None,
            private_read=private,
        )
        output, code = _drain(child)
        assert _fds() == before  # the kernel's own duplicate, pipe and /dev/null are closed
        held = os.fstat(private)  # the caller's descriptor stays open and unchanged
    finally:
        os.close(private)
    assert code == 0
    report = json.loads(output)
    rows = {int(fd): row for fd, row in report["rows"].items()}
    assert rows == {7: [str(path.resolve()), os.O_RDONLY, False]}
    assert report["digest"] == hashlib.sha256(data).hexdigest()
    assert (held.st_ino, held.st_size) == (path.stat().st_ino, len(data))


def test_a_real_child_without_a_private_read_has_no_slot_7(tmp_path: Path) -> None:
    program = "import os\ntry:\n    os.fstat(7)\nexcept OSError:\n    print('absent')\n"
    child = sup._fork_exec(
        (sys.executable, "-I", "-c", program), tmp_path, _environment(tmp_path), None
    )
    assert _drain(child) == (b"absent\n", 0)


@pytest.mark.parametrize("beside", ["key", "readiness", "metadata"])
def test_a_private_read_beside_the_key_readiness_or_metadata_slots_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, beside: str
) -> None:
    private = _private_file(tmp_path / "private.key")
    extra: list[int] = []
    argv = (sys.executable,)
    env = _environment(tmp_path)
    if beside == "key":
        reader, writer = os.pipe2(os.O_CLOEXEC)
        extra += [reader, writer]
        spawn = partial(sup._fork_exec, argv, tmp_path, env, reader, private_read=private)
    elif beside == "readiness":
        spawn = partial(
            sup._fork_exec,
            argv,
            tmp_path,
            env,
            None,
            ready_fd=sup.HELPER_READY_FD,
            private_read=private,
        )
    else:
        extra += [_private_file(tmp_path / name) for name in ("INIT_INTENT", "pins", "BASIS")]
        spawn = partial(
            sup._fork_exec, argv, tmp_path, env, None, metadata=tuple(extra), private_read=private
        )
    monkeypatch.setattr(os, "fork", _forbidden_fork)
    try:
        before = _fds()
        with pytest.raises(sup.SupervisorError, match=r"^private read descriptor refused$"):
            spawn()
        assert _fds() == before  # refused before any pipe, duplicate or child
    finally:
        for descriptor in (private, *extra):
            os.close(descriptor)


def _descriptor(path: Path, kind: str) -> int:
    """One descriptor the slot-7 seam must refuse; each kind fails exactly one of its checks."""
    if kind == "directory":
        path.mkdir()
        path.chmod(0o500)  # no write bit: only the regular-file check refuses it
        return os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    if kind == "fifo":
        os.mkfifo(path, 0o400)
        return os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    path.write_bytes(b"\x01" * 32)
    if kind in {"read-write", "write-only"}:
        path.chmod(0o600)
        flags = os.O_RDWR if kind == "read-write" else os.O_WRONLY
        descriptor = os.open(path, flags | os.O_CLOEXEC)
        os.fchmod(descriptor, 0o400)  # the file has no write bit; only the descriptor writes
        return descriptor
    if kind == "o-path":
        path.chmod(0o400)
        return os.open(path, os.O_PATH | os.O_CLOEXEC)  # access mode 0 reads as O_RDONLY
    path.chmod({"owner-writable": 0o600, "group-writable": 0o420, "other-writable": 0o402}[kind])
    return os.open(path, os.O_RDONLY | os.O_CLOEXEC)


@pytest.mark.parametrize(
    "kind",
    [
        "directory",
        "fifo",
        "owner-writable",
        "group-writable",
        "other-writable",
        "read-write",
        "write-only",
        "o-path",
    ],
)
def test_a_non_regular_writable_or_non_rdonly_private_descriptor_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    descriptor = _descriptor(tmp_path / "private.key", kind)
    monkeypatch.setattr(os, "fork", _forbidden_fork)
    try:
        before = _fds()
        with pytest.raises(sup.SupervisorError, match=r"^private read descriptor refused$"):
            sup._fork_exec(
                (sys.executable,), tmp_path, _environment(tmp_path), None, private_read=descriptor
            )
        assert _fds() == before
    finally:
        os.close(descriptor)


@pytest.mark.parametrize("value", [True, -1, "7", 7.0, "closed"])
def test_a_malformed_or_closed_private_read_value_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, value: object
) -> None:
    if value == "closed":
        value = _private_file(tmp_path / "private.key")
        os.close(value)  # EBADF at fstat: a closed refusal, never a raw native error
    monkeypatch.setattr(os, "fork", _forbidden_fork)
    with pytest.raises(sup.SupervisorError, match=r"^private read descriptor refused$"):
        sup._fork_exec(
            (sys.executable,),
            tmp_path,
            _environment(tmp_path),
            None,
            private_read=value,  # type: ignore[arg-type]  # Deliberate DATA.
        )


# --- bench through the real kernel seam --------------------------------------------------------


def _bench_base(world: World) -> None:
    world.si.mkdir()
    world.si.chmod(0o755)


def test_bench_adopts_root_0400_and_derives_through_the_real_kernel_fd7_seam(
    world: World,
) -> None:
    _bench_base(world)
    kernel = Kernel()  # the real supervisor._fork_exec and its own PRIVATE_READ_FD
    public = keyowner.ensure_identity(kernel, state, "bench", generate=True)
    key = world.si / "keys" / "bench" / "bench.key"
    assert public == public_of(key.read_bytes())
    assert (mode(world.si / "keys"), mode(key.parent), mode(key)) == (0o700, 0o700, 0o400)
    identity = world.si / "keys" / "bench.identity"
    assert keyowner.parse_identity(identity.read_bytes(), keyowner.owner("bench")) == public
    assert mode(identity) == 0o400
    assert [(name, kind) for name, kind, _cwd in kernel.spawned] == [
        ("bench", "keygen"),
        ("bench", "derive"),
    ]
    info = key.stat()
    assert kernel.forks == [
        (("track_pidfd",), None),  # the generator gets no private descriptor
        (("private_read", "track_pidfd"), (info.st_dev, info.st_ino, 0o400)),  # Root's held key
    ]
    restart = Kernel()
    assert keyowner.ensure_identity(restart, state, "bench", generate=True) == public
    assert [kind for _name, kind, _cwd in restart.spawned] == ["derive"]
    assert restart.forks == [(("private_read", "track_pidfd"), (info.st_dev, info.st_ino, 0o400))]


def test_bench_with_the_real_seam_holds_only_on_a_missing_key_never_on_the_seam(
    world: World,
) -> None:
    """The changed word: HELD_DERIVE_SEAM_MISSING is gone with the real seam; a key is not."""
    _bench_base(world)
    missing = Kernel()
    with pytest.raises(keyowner.KeyOwnerHold) as excinfo:
        keyowner.ensure_identity(missing, state, "bench", generate=False)
    assert excinfo.value.word == keyowner.MISSING_IDENTITY  # never a local/fake key, no seam word
    assert missing.spawned == []
    assert sorted(world.si.iterdir()) == []  # a non-generating call never creates a directory
    public = keyowner.ensure_identity(Kernel(), state, "bench", generate=True)
    existing = Kernel()
    assert keyowner.ensure_identity(existing, state, "bench", generate=False) == public
    assert [kind for _name, kind, _cwd in existing.spawned] == ["derive"]


@pytest.mark.parametrize("seam", [None, 8, 3])
def test_a_kernel_without_the_literal_fd7_seam_still_holds_bench_before_any_effect(
    world: World, seam: int | None
) -> None:
    _bench_base(world)
    kernel = Kernel(PRIVATE_READ_FD=seam)
    with pytest.raises(keyowner.KeyOwnerHold) as excinfo:
        keyowner.ensure_identity(kernel, state, "bench", generate=True)
    assert excinfo.value.word == keyowner.HELD_SEAM
    assert (kernel.spawned, kernel.forks) == ([], [])
    assert sorted(world.si.iterdir()) == []  # no keys, staging or identity was made


@dataclass
class DeclaringKernel(Kernel):
    """The DATA kernel whose declarations pass the REAL ``supervisor.ServiceSpec`` first.

    The real class refuses a service with no ``_UIDS`` row ("service declaration refused":
    bench until S2) before anything is recorded; an accepted declaration is then run by the
    stand-in as the test uid exactly like ``Kernel``.
    """

    def ServiceSpec(self, name: str, argv: tuple[str, ...], cwd: Path) -> Spec:  # noqa: N802 -- Kernel API name.
        sup.ServiceSpec(name, argv, cwd)  # the real kernel's own declaration check
        return super().ServiceSpec(name, argv, cwd)


def _tree(root: Path) -> list[tuple[str, int]]:
    return sorted((str(path.relative_to(root)), path.lstat().st_mode) for path in root.rglob("*"))


@pytest.mark.parametrize("layout", ["keys-absent", "keys-present"])
def test_a_refused_bench_service_declaration_holds_before_any_effect_and_leaves_no_leftover(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, layout: str
) -> None:
    """Review S1 A1: the real kernel's bench refusal comes BEFORE the first filesystem effect.

    keys-absent: before the keys publication; keys-present: before the staging directory. The
    real ``ServiceSpec`` refuses with the bench ``_UIDS`` row removed (the pre-S2 kernel); with
    S2's real row the very same declaring kernel then starts the same tree cleanly.
    """
    _bench_base(world)
    if layout == "keys-present":
        (world.si / "keys").mkdir()
        (world.si / "keys").chmod(0o700)
    before = _tree(tmp_path)
    with monkeypatch.context() as pre_s2:
        pre_s2.delitem(sup._UIDS, "bench")
        for _start in range(2):  # the next start answers the same refusal, never HELD_LEFTOVER
            kernel = DeclaringKernel()
            with pytest.raises(keyowner.KeyOwnerHold) as excinfo:
                keyowner.ensure_identity(kernel, state, "bench", generate=True)
            assert excinfo.value.word == keyowner.HELD_CUSTODY
            assert (kernel.spawned, kernel.forks) == ([], [])
            assert _tree(tmp_path) == before  # no keys, staging, key, identity or temporary made
    declared = DeclaringKernel()  # S2: the real kernel now declares the literal bench row
    public = keyowner.ensure_identity(declared, state, "bench", generate=True)
    assert public == public_of((world.si / "keys" / "bench" / "bench.key").read_bytes())
    assert [(name, kind) for name, kind, _cwd in declared.spawned] == [
        ("bench", "keygen"),
        ("bench", "derive"),
    ]


def test_the_real_declaration_accepts_the_literal_sbgk_row_through_the_owner(world: World) -> None:
    """Control: the same DATA kernel accepts sbgk (and, since S2, bench)."""
    kernel = DeclaringKernel()
    public = ensure(kernel)
    assert public == public_of(world.key.read_bytes())
    assert [(name, kind) for name, kind, _cwd in kernel.spawned] == [
        ("sbgk", "keygen"),
        ("sbgk", "derive"),
    ]


# --- review R1: the REAL IMAGE start wiring supervisor_image._sbgk_identity ----------------------


def _route_image_modules(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Path, str]]:
    """Route DATA: the IMAGE loader hands back these very modules (no held bytes executed)."""
    loaded: list[tuple[Path, str]] = []

    def route(path: Path, name: str) -> object:
        loaded.append((path, name))
        return {"_trader_sbox_state": state, "_trader_adv12_keyowner": keyowner}[name]

    monkeypatch.setattr(image, "_image_module", route)
    return loaded


def test_the_start_wiring_creates_the_key_on_the_first_start_and_rederives_after(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real _sbgk_identity and the real owner: ``generate=True`` is the first-start creation."""
    loaded = _route_image_modules(monkeypatch)
    first = Kernel()
    assert image._sbgk_identity(first) is None  # type: ignore[arg-type]  # Ready: no HOLD word.
    assert loaded == [
        (image.LIB / "safebox_state.py", "_trader_sbox_state"),
        (image.ADV12_KEYOWNER, "_trader_adv12_keyowner"),
    ]
    assert [(name, kind) for name, kind, _cwd in first.spawned] == [
        ("sbgk", "keygen"),
        ("sbgk", "derive"),
    ]
    raw = world.key.read_bytes()
    recorded = keyowner.parse_identity(world.identity.read_bytes(), keyowner.owner("sbgk"))
    assert recorded == public_of(raw)
    restart = Kernel()
    assert image._sbgk_identity(restart) is None  # type: ignore[arg-type]  # The DATA kernel.
    assert [kind for _name, kind, _cwd in restart.spawned] == ["derive"]
    assert world.key.read_bytes() == raw


class _KernelRefused(Exception):  # noqa: N818 -- The kernel's own refusal type (DATA stand-in).
    """A kernel SupervisorError outside OSError/ValueError/RuntimeError."""


@pytest.mark.parametrize(
    ("raised", "word"),
    [
        *((keyowner.KeyOwnerHold(word), word) for word in sorted(keyowner.WORDS)),
        (OSError(5, "native text"), keyowner.HELD_CUSTODY),
        (ValueError("parser text"), keyowner.HELD_CUSTODY),
        (RuntimeError("probe text"), keyowner.HELD_CUSTODY),
        (_KernelRefused("kernel text"), keyowner.HELD_CUSTODY),
    ],
)
def test_the_start_wiring_answers_one_fixed_word_for_every_owner_failure(
    monkeypatch: pytest.MonkeyPatch, raised: Exception, word: str
) -> None:
    _route_image_modules(monkeypatch)
    kernel = SimpleNamespace(SupervisorError=_KernelRefused)
    calls: list[tuple[object, ...]] = []

    def owner_start(k: object, module: object, peer: str, *, generate: bool) -> str:
        calls.append((k, module, peer, generate))
        raise raised

    monkeypatch.setattr(keyowner, "ensure_identity", owner_start)
    assert image._sbgk_identity(kernel) == word
    assert calls == [(kernel, state, "sbgk", True)]


# --- review R2: a generator that exits 0 with a valid line but leaves bad custody ----------------


class OsView:
    """keyowner's own view of ``os`` (DATA): every name is the real one unless overridden."""

    def __init__(self, **override: object) -> None:
        self.__dict__.update(override)

    def __getattr__(self, name: str) -> object:
        return getattr(os, name)


@dataclass(frozen=True)
class Leftover:
    """One generator outcome: ``body`` runs after the key file is written (cwd = staging)."""

    peer: str
    size: int = 32
    mode: int = 0o600
    body: str = ""
    faked: str = ""  # "st_uid"/"st_gid": Root's stat of the key reports another owner (DATA)
    swapped: bool = False  # the staging name is replaced between Root's mkdir and open


GENERATED = {
    "staging-replaced-before-the-generator": Leftover("sbgk", swapped=True),
    "extra-entry": Leftover("bench", body="open('stray', 'wb').close()\n"),
    "key-uid": Leftover("bench", faked="st_uid"),
    "key-gid": Leftover("bench", faked="st_gid"),
    "key-mode": Leftover("bench", mode=0o640),
    "key-nlink": Leftover("bench", body="os.link(NAME, ALIAS)\n"),
    "key-size": Leftover("bench", size=31),
    "held-directory-replaced": Leftover(
        "sbgk", body="os.rename('../' + STAGING, '../.moved')\nos.mkdir('../' + STAGING, 0o750)\n"
    ),
    "no-replace-rename": Leftover("sbgk", body="os.mkdir('../' + DIRECTORY, 0o750)\n"),
}


def _generator(row: keyowner.Owner, outcome: Leftover, alias: Path) -> str:
    return (
        "import os, sys\n"
        "from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey\n"
        "from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat\n"
        f"NAME, STAGING, DIRECTORY = {row.key_name!r}, {row.staging!r}, {row.directory!r}\n"
        f"ALIAS = {str(alias)!r}\n"
        "key = Ed25519PrivateKey.generate()\n"
        "fd = os.open(NAME, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)\n"
        f"os.write(fd, key.private_bytes_raw()[:{outcome.size}])\n"
        "os.close(fd)\n"
        f"os.chmod(NAME, {oct(outcome.mode)})\n"
        f"{outcome.body}"
        "public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)\n"
        "sys.stdout.write(public.hex() + chr(10))\n"
    )


def _faked_stat(name: str, field: str) -> Callable[..., object]:
    def faked(path: str, *, dir_fd: int | None = None, follow_symlinks: bool = True) -> object:
        info = os.stat(path, dir_fd=dir_fd, follow_symlinks=follow_symlinks)
        if path != name:
            return info
        fields = {item: getattr(info, item) for item in dir(info) if item.startswith("st_")}
        fields[field] += 1
        return SimpleNamespace(**fields)

    return faked


def _swapping_open(staging: str) -> Callable[..., int]:
    swapped: list[str] = []

    def opened(name: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        fd = os.open(name, flags, mode, dir_fd=dir_fd)
        parent = dir_fd
        if name == staging and parent is not None and not swapped:
            swapped.append(staging)
            os.rename(staging, ".moved", src_dir_fd=parent, dst_dir_fd=parent)
            os.mkdir(staging, 0o700, dir_fd=parent)
        return fd

    return opened


@pytest.mark.parametrize("leftover", sorted(GENERATED))
def test_a_generator_exiting_0_with_valid_output_but_bad_custody_is_held(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, leftover: str
) -> None:
    """Every post-generator check of _generate HOLDs before adoption or publication (Q5/Q13)."""
    del world  # the projected uids and paths only
    outcome = GENERATED[leftover]
    row = keyowner.owner(outcome.peer)
    keys = row.base / row.keys
    row.base.mkdir(exist_ok=True)
    row.base.chmod(0o755)
    keys.mkdir()
    keys.chmod(row.keys_mode)
    program = _generator(row, outcome, tmp_path / "alias.key")
    monkeypatch.setattr(keyowner, "keygen_program", lambda _row: program)
    chowned: list[object] = []

    def chown(
        path: str, uid: int, gid: int, *, dir_fd: int | None = None, follow_symlinks: bool = True
    ) -> None:
        chowned.append(path)
        os.chown(path, uid, gid, dir_fd=dir_fd, follow_symlinks=follow_symlinks)

    override: dict[str, object] = {"chown": chown}
    if outcome.faked:
        override["stat"] = _faked_stat(row.key_name, outcome.faked)
    if outcome.swapped:
        override["open"] = _swapping_open(row.staging)
    monkeypatch.setattr(keyowner, "os", OsView(**override))
    kernel = Kernel()
    descriptor = os.open(keys, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with pytest.raises(keyowner.KeyOwnerHold) as excinfo:
            keyowner._generate(kernel, state, descriptor, row)
    finally:
        os.close(descriptor)
    assert excinfo.value.word == keyowner.HELD_CUSTODY
    assert chowned == []  # Root never adopted (chowned, then chmodded 0400) the refused file
    names = sorted(item.name for item in keys.iterdir())
    if outcome.swapped:
        assert kernel.spawned == []  # held before the owner ran at all
        assert names == [".moved", row.staging]
        return
    assert [kind for _name, kind, _cwd in kernel.spawned] == ["keygen"]
    if leftover == "held-directory-replaced":
        assert names == [".moved", row.staging]  # never renamed onto the published name
        kept = keys / ".moved" / row.key_name
    elif leftover == "no-replace-rename":
        assert names == [row.staging, row.directory]
        assert sorted((keys / row.directory).iterdir()) == []  # the existing name is untouched
        kept = keys / row.staging / row.key_name
    else:
        assert names == [row.staging]  # preserved for explicit recovery (Q5), never published
        kept = keys / row.staging / row.key_name
    assert mode(kept) == outcome.mode  # never made Root 0400
    assert kept.stat().st_size == outcome.size


# --- review R5: the smaller refusal branches of the owner -----------------------------------------


@pytest.mark.parametrize(
    "table",
    [
        b"{",
        b'{"format": 1, "pins": {}, "seq": 1}',
        b'{"format":1,"pins":{},"seq":1}',
        b'{"format":1,"pins":{"sbgk":{"container":"trader-sbox","key":"'
        + b"ab" * 32
        + b'"}},"seq":1}',
    ],
    ids=["malformed", "non-canonical", "empty", "incomplete"],
)
def test_a_malformed_or_incomplete_pin_table_holds_and_is_never_rewritten(
    world: World, table: bytes
) -> None:
    ensure(Kernel())
    record = world.identity.read_bytes()
    path = world.sb / "trust" / "pins.json"
    path.write_bytes(table)
    path.chmod(0o400)
    held(Kernel(), keyowner.HELD_CUSTODY)
    assert path.read_bytes() == table
    assert world.identity.read_bytes() == record


@pytest.mark.parametrize(
    ("name", "wanted"), [("keys", 0o711), ("keys/sbgk", 0o750), ("trust", 0o700)]
)
def test_a_symlinked_owner_directory_is_held_and_never_followed(
    world: World, tmp_path: Path, name: str, wanted: int
) -> None:
    ensure(Kernel())
    target = world.sb / name
    real = tmp_path / "real"
    target.rename(real)
    target.symlink_to(real)
    before = sorted(item.name for item in real.iterdir())
    kernel = Kernel()
    held(kernel, keyowner.HELD_CUSTODY)  # never MISSING_IDENTITY: a symlink is not an absence
    assert kernel.spawned == []
    assert target.readlink() == real
    assert sorted(item.name for item in real.iterdir()) == before
    parent = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with pytest.raises(keyowner.KeyOwnerHold) as excinfo:
            keyowner._hold_dir(parent, target.name, (os.getuid(), os.getuid()), wanted)
    finally:
        os.close(parent)
    assert excinfo.value.word == keyowner.HELD_CUSTODY


@pytest.mark.parametrize("damage", ["second-link", "symlink"])
def test_an_identity_record_with_a_second_link_or_as_a_symlink_is_held(
    world: World, tmp_path: Path, damage: str
) -> None:
    ensure(Kernel())
    record = world.identity.read_bytes()
    kept = tmp_path / "kept.identity"
    if damage == "second-link":
        os.link(world.identity, kept)
    else:
        world.identity.rename(kept)
        world.identity.symlink_to(kept)
    held(Kernel(), keyowner.HELD_CUSTODY)
    assert kept.read_bytes() == record
    assert world.identity.is_symlink() == (damage == "symlink")
    trust = os.open(world.sb / "trust", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with pytest.raises(keyowner.KeyOwnerHold) as excinfo:
            keyowner._read_record(trust, "sbgk.identity", keyowner.IDENTITY_LIMIT)
    finally:
        os.close(trust)
    assert excinfo.value.word == keyowner.HELD_CUSTODY


@pytest.mark.parametrize("damage", ["second-link", "short", "not-regular"])
def test_bench_adoption_refuses_a_file_root_would_not_hold(
    world: World, tmp_path: Path, damage: str
) -> None:
    del world  # the projected uids only
    directory = tmp_path / "bench"
    directory.mkdir()
    key = directory / "bench.key"
    if damage == "not-regular":
        os.mkfifo(key, 0o600)
    else:
        key.write_bytes(b"\x01" * (31 if damage == "short" else 32))
    key.chmod(0o600)
    if damage == "second-link":
        os.link(key, tmp_path / "alias.key")
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with pytest.raises(keyowner.KeyOwnerHold) as excinfo:
            keyowner._adopt_private(descriptor, keyowner.owner("bench"))
    finally:
        os.close(descriptor)
    assert excinfo.value.word == keyowner.HELD_CUSTODY
    assert mode(key) == 0o600  # never made Root 0400


def test_bench_private_descriptor_refuses_a_key_replaced_after_its_open(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    del world  # the projected uids only
    directory = tmp_path / "bench"
    directory.mkdir()
    key = directory / "bench.key"
    key.write_bytes(b"\x01" * 32)
    key.chmod(0o400)

    def replacing(name: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        fd = os.open(name, flags, mode, dir_fd=dir_fd)
        if name == "bench.key":
            key.rename(tmp_path / "opened.key")
            key.write_bytes(b"\x02" * 32)
        return fd

    monkeypatch.setattr(keyowner, "os", OsView(open=replacing))
    before = sorted(entry.name for entry in Path("/proc/self/fd").iterdir())
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with pytest.raises(keyowner.KeyOwnerHold) as excinfo:
            keyowner._private_fd(descriptor, keyowner.owner("bench"))
    finally:
        os.close(descriptor)
    assert excinfo.value.word == keyowner.HELD_CUSTODY
    after = sorted(entry.name for entry in Path("/proc/self/fd").iterdir())
    assert after == before  # the refused descriptor was closed


# --- review R6: no sbgk generation once Root's init recorded INIT_INTENT or INIT_RESULT ---------


def _releases(world: World, *names: str) -> Path:
    releases = world.sb / "releases"
    releases.mkdir()
    releases.chmod(0o700)
    for name in names:
        (releases / name).write_bytes(b"{}\n")
        (releases / name).chmod(0o400)
    return releases


@pytest.mark.parametrize("layout", ["directories-kept", "directories-gone"])
@pytest.mark.parametrize("record", ["INIT_INTENT", "INIT_RESULT"])
def test_a_started_init_freezes_a_missing_key_and_never_generates_or_recreates(
    world: World, record: str, layout: str
) -> None:
    """keys/sbgk, the identity and pins.json gone after an init: FROZEN, nothing made again."""
    if layout == "directories-kept":
        for name, wanted in (("keys", 0o711), ("trust", 0o700)):
            (world.sb / name).mkdir()
            (world.sb / name).chmod(wanted)
    _releases(world, record)
    before = sorted(item.name for item in world.sb.iterdir())
    kernel = Kernel()
    held(kernel, keyowner.FROZEN_KEY_MISSING)
    assert kernel.spawned == []
    assert sorted(item.name for item in world.sb.iterdir()) == before  # no keys/trust re-created
    if layout == "directories-kept":
        assert sorted(item.name for item in world.keys.iterdir()) == []  # no staging, no key
        assert sorted(item.name for item in (world.sb / "trust").iterdir()) == []


def test_an_ordinary_restart_after_the_init_still_derives_the_same_key(world: World) -> None:
    public = ensure(Kernel())
    _releases(world, "INIT_INTENT", "INIT_RESULT")
    restart = Kernel()
    assert ensure(restart) == public
    assert [kind for _name, kind, _cwd in restart.spawned] == ["derive"]


def test_releases_without_init_records_still_allows_the_first_start(world: World) -> None:
    _releases(world)  # e.g. a releases directory published before any init record
    kernel = Kernel()
    public = ensure(kernel)
    assert public == public_of(world.key.read_bytes())
    assert [kind for _name, kind, _cwd in kernel.spawned] == ["keygen", "derive"]


def test_a_symlinked_releases_directory_holds_before_any_effect(
    world: World, tmp_path: Path
) -> None:
    real = tmp_path / "real-releases"
    real.mkdir()
    (world.sb / "releases").symlink_to(real)
    kernel = Kernel()
    held(kernel, keyowner.HELD_CUSTODY)
    assert kernel.spawned == []
    assert sorted(item.name for item in world.sb.iterdir()) == ["releases"]
    assert sorted(real.iterdir()) == []


# --- review R7: this owner's own crash-time temporaries HOLD like the staging directory ---------
# Round 3 finding 1: each publication has ONE fixed temporary name, found only by an exact
# no-follow lstat; the base mount and trust are never listed (ACK Q5 "No scan outside the
# literal owned directory").


def _bench_kernel() -> Kernel:
    return Kernel()  # the real supervisor._fork_exec and its own FD7 private-read seam


def _bench_start() -> str:
    return keyowner.ensure_identity(_bench_kernel(), state, "bench", generate=True)


def _bench_held(word: str) -> Kernel:
    kernel = _bench_kernel()
    with pytest.raises(keyowner.KeyOwnerHold) as excinfo:
        keyowner.ensure_identity(kernel, state, "bench", generate=True)
    assert excinfo.value.word == word
    return kernel


def _plant(path: Path, kind: str) -> Callable[[], object]:
    """One leftover entry of ``kind`` at ``path``; return an observation the HOLD must keep."""
    if kind == "directory":
        path.mkdir()
        path.chmod(0o700)
        (path / "kept").write_bytes(b"partial")
        return (path / "kept").read_bytes
    if kind == "file":
        path.write_bytes(b"partial")
        path.chmod(0o400)
        return path.read_bytes
    assert kind == "dangling-symlink"  # found by an lstat, never by a stat that follows it
    path.symlink_to(path.parent / "absent-target")
    return path.readlink


@pytest.mark.parametrize("kind", ["directory", "file", "dangling-symlink"])
@pytest.mark.parametrize("name", [".keys.new", ".trust.new"])
def test_a_leftover_directory_publication_temporary_holds_and_is_kept(
    world: World, name: str, kind: str
) -> None:
    observe = _plant(world.sb / name, kind)
    before = observe()
    kernel = Kernel()
    held(kernel, keyowner.HELD_LEFTOVER)
    assert kernel.spawned == []
    assert sorted(item.name for item in world.sb.iterdir()) == [name]  # nothing made
    assert observe() == before


def test_a_leftover_identity_record_temporary_holds_and_is_kept(world: World) -> None:
    ensure(Kernel())
    record = world.identity.read_bytes()
    world.identity.unlink()  # power cut inside the identity's publication, before its rename
    leftover = world.sb / "trust" / ".sbgk.identity.new"
    leftover.write_bytes(record)
    leftover.chmod(0o400)
    kernel = Kernel()
    held(kernel, keyowner.HELD_LEFTOVER)
    assert kernel.spawned == []
    assert not world.identity.exists()  # never republished past the leftover
    assert leftover.read_bytes() == record


def test_a_leftover_bench_identity_record_temporary_holds_before_any_probe(world: World) -> None:
    world.si.mkdir()
    world.si.chmod(0o755)
    _bench_start()
    identity = world.si / "keys" / "bench.identity"
    record = identity.read_bytes()
    identity.unlink()
    leftover = world.si / "keys" / ".bench.identity.new"
    leftover.write_bytes(record)
    leftover.chmod(0o400)
    kernel = _bench_held(keyowner.HELD_LEFTOVER)  # never the generic custody word
    assert kernel.spawned == []
    assert not identity.exists()
    assert leftover.read_bytes() == record


def test_a_leftover_bench_key_directory_temporary_holds_before_any_probe(world: World) -> None:
    world.si.mkdir()
    world.si.chmod(0o755)
    leftover = world.si / ".keys.new"
    leftover.mkdir()
    kernel = _bench_held(keyowner.HELD_LEFTOVER)
    assert kernel.spawned == []
    assert sorted(item.name for item in world.si.iterdir()) == [leftover.name]


def _recording_renames(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    real = state._rename_owned_entry
    renamed: list[tuple[str, str]] = []

    def recording(parent: int, source: str, target: str) -> None:
        renamed.append((source, target))
        real(parent, source, target)

    monkeypatch.setattr(state, "_rename_owned_entry", recording)
    return renamed


def _names(path: Path) -> list[str]:
    return sorted(item.name for item in path.iterdir())


def test_every_sbgk_publication_uses_its_one_fixed_temporary_name(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    renamed = _recording_renames(monkeypatch)
    ensure(Kernel())
    assert renamed == [
        (".keys.new", "keys"),
        (".trust.new", "trust"),
        (".sbgk.new", "sbgk"),
        (".sbgk.identity.new", "sbgk.identity"),
    ]
    assert (_names(world.sb), _names(world.keys)) == (["keys", "trust"], ["sbgk"])
    assert _names(world.sb / "trust") == ["sbgk.identity"]  # no temporary survives


def test_every_bench_publication_uses_its_one_fixed_temporary_name(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.si.mkdir()
    world.si.chmod(0o755)
    renamed = _recording_renames(monkeypatch)
    _bench_start()
    assert renamed == [
        (".keys.new", "keys"),
        (".bench.new", "bench"),
        (".bench.identity.new", "bench.identity"),
    ]
    assert (_names(world.si), _names(world.si / "keys")) == (["keys"], ["bench", "bench.identity"])


def _same(info: os.stat_result, path: Path) -> bool:
    try:
        return os.path.samestat(info, path.stat())
    except FileNotFoundError:
        return False


@pytest.mark.parametrize("peer", ["sbgk", "bench"])
def test_the_owner_never_lists_its_base_mount_or_trust(
    world: World, monkeypatch: pytest.MonkeyPatch, peer: str
) -> None:
    """Q5: a first start and a restart list only keys, the staging and the key directory."""
    base = world.sb if peer == "sbgk" else world.si
    if peer == "bench":
        base.mkdir()
        base.chmod(0o755)
    forbidden = (base, base / "trust")
    listed: list[str] = []

    def guarded(real: Callable[[int], object]) -> Callable[[int], object]:
        def listing(target: int) -> object:  # keyowner lists only held descriptors
            info = os.fstat(target)
            if any(_same(info, path) for path in forbidden):
                raise AssertionError("a directory outside the literal owned ones was listed")
            listed.append(str(Path(f"/proc/self/fd/{target}").readlink()))
            return real(target)

        return listing

    view = OsView(scandir=guarded(os.scandir), listdir=guarded(os.listdir))
    monkeypatch.setattr(keyowner, "os", view)
    first = ensure(Kernel()) if peer == "sbgk" else _bench_start()
    keys = base / "keys"
    owned = {str(keys), str(keys / ("." + peer + ".new")), str(keys / peer)}
    assert set(listed) == owned  # the staging directory is listed by the generation only
    listed.clear()
    assert (ensure(Kernel()) if peer == "sbgk" else _bench_start()) == first
    assert set(listed) == {str(keys), str(keys / peer)}


def _publication_failing(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> bytes:
    """The identity's NOREPLACE rename fails in one way; every other publication is real."""
    real = state._rename_owned_entry
    temporary = world.sb / "trust" / ".sbgk.identity.new"
    foreign = b"another entry took the fixed name\n"

    def failing(parent: int, source: str, target: str) -> None:
        if source != temporary.name:
            real(parent, source, target)
            return
        if failure == "exists":
            world.identity.write_bytes(foreign)  # appears just before the NOREPLACE rename
            real(parent, source, target)
        if failure == "replaced":
            temporary.rename(tmp_path / "moved.identity")
            temporary.write_bytes(foreign)
        elif failure == "vanished":
            temporary.unlink()
        raise OSError(errno.EIO, "native text")

    monkeypatch.setattr(state, "_rename_owned_entry", failing)
    return foreign


@pytest.mark.parametrize("failure", ["refused", "exists", "replaced", "vanished"])
def test_an_identity_publication_failure_removes_only_its_own_temporary(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    real = state._rename_owned_entry
    foreign = _publication_failing(world, tmp_path, monkeypatch, failure)
    kernel = Kernel()
    held(kernel, keyowner.HELD_CUSTODY)  # never MISSING_IDENTITY, never a raw native error
    assert [kind for _name, kind, _cwd in kernel.spawned] == ["keygen", "derive"]
    trust = world.sb / "trust"
    monkeypatch.setattr(state, "_rename_owned_entry", real)
    if failure == "replaced":
        assert _names(trust) == [".sbgk.identity.new"]
        assert (trust / ".sbgk.identity.new").read_bytes() == foreign  # not its inode: kept
        held(Kernel(), keyowner.HELD_LEFTOVER)  # the kept entry holds the next start
        return
    if failure == "exists":
        assert _names(trust) == ["sbgk.identity"]
        assert world.identity.read_bytes() == foreign  # never replaced
        return
    assert _names(trust) == []  # its own temporary removed (refused) or already gone (vanished)
    restart = Kernel()
    assert ensure(restart) == public_of(world.key.read_bytes())  # nothing stale blocks a restart
    assert [kind for _name, kind, _cwd in restart.spawned] == ["derive"]
    assert _names(trust) == ["sbgk.identity"]


def test_the_identity_temporary_is_created_exclusively(world: World) -> None:
    """A racing entry at the fixed name is never opened, written or published (O_EXCL)."""
    public = ensure(Kernel())
    world.identity.unlink()
    planted = world.sb / "trust" / ".sbgk.identity.new"
    planted.write_bytes(b"racing entry\n")
    planted.chmod(0o600)  # writable: only O_CREAT|O_EXCL keeps it from being reused
    trust = os.open(world.sb / "trust", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with pytest.raises(FileExistsError):
            keyowner._publish_identity(state, trust, keyowner.owner("sbgk"), public)
    finally:
        os.close(trust)
    assert planted.read_bytes() == b"racing entry\n"
    assert not world.identity.exists()


# --- ROLE=workshop: the bench first start and its Root export (ROOT_BENCH_LEAF_ACK S3/S4) --------
# SI_OUT is projected onto tmp/transport/si-out ("transport" stands for the image's /data).


@dataclass
class Workshop:
    si: Path
    si_out: Path

    @property
    def keys(self) -> Path:
        return self.si / "keys"

    @property
    def directory(self) -> Path:
        return self.keys / "bench"

    @property
    def key(self) -> Path:
        return self.directory / "bench.key"

    @property
    def identity(self) -> Path:
        return self.keys / "bench.identity"

    @property
    def export(self) -> Path:
        return self.si_out / "bench.identity"

    @property
    def temporary(self) -> Path:
        return self.si_out / ".bench.identity.new"


@pytest.fixture
def workshop(world: World, monkeypatch: pytest.MonkeyPatch) -> Workshop:
    world.si.mkdir()
    world.si.chmod(0o755)
    transport = world.sb.parent / "transport"
    transport.mkdir()
    transport.chmod(0o755)
    si_out = transport / "si-out"
    si_out.mkdir()
    si_out.chmod(0o755)
    monkeypatch.setattr(keyowner, "SI_OUT", si_out)
    return Workshop(world.si, si_out)


def first_start(kernel: Kernel | None = None) -> str:
    return keyowner.workshop_first_start(kernel or Kernel(), state)


def workshop_held(word: str) -> Kernel:
    kernel = Kernel()
    with pytest.raises(keyowner.KeyOwnerHold) as excinfo:
        first_start(kernel)
    assert excinfo.value.word == word
    assert str(excinfo.value) == word
    return kernel


def _all_names(root: Path) -> list[str]:
    return sorted(str(path.relative_to(root)) for path in root.rglob("*"))


def test_workshop_first_start_creates_one_key_and_exports_the_identical_record_root_0444(
    workshop: Workshop, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    renamed = _recording_renames(monkeypatch)
    kernel = Kernel()
    public = first_start(kernel)
    raw = workshop.key.read_bytes()
    assert public == public_of(raw)
    record = keyowner.encode_identity(keyowner.owner("bench"), public)
    assert workshop.export.read_bytes() == workshop.identity.read_bytes() == record
    assert record == (
        b'{"container":"trader-workshop","format":"trader.adv12-identity.v1","id":"bench","key":"'
        + public.encode()
        + b'"}\n'
    )
    assert len(record) == 154
    info = workshop.export.lstat()
    assert (mode(workshop.export), info.st_nlink, info.st_uid) == (0o444, 1, keyowner.ROOT_UID)
    assert (mode(workshop.key), mode(workshop.identity)) == (0o400, 0o400)
    assert renamed == [
        (".keys.new", "keys"),
        (".bench.new", "bench"),
        (".bench.identity.new", "bench.identity"),  # the owner's record in /data/si/keys
        (".bench.identity.new", "bench.identity"),  # the export in /data/si-out
    ]
    assert _names(workshop.si_out) == ["bench.identity"]  # no temporary survives
    assert (mode(workshop.si_out), mode(workshop.si_out.parent)) == (0o755, 0o755)
    assert [(name, kind) for name, kind, _cwd in kernel.spawned] == [
        ("bench", "keygen"),
        ("bench", "derive"),
    ]
    captured = capsys.readouterr()
    assert raw.hex() not in captured.out + captured.err + record.decode()


def test_workshop_restart_rederives_and_keeps_the_export_byte_and_inode_identical(
    workshop: Workshop, monkeypatch: pytest.MonkeyPatch
) -> None:
    public = first_start()
    before = workshop.export.lstat()
    raw = workshop.export.read_bytes()
    renamed = _recording_renames(monkeypatch)
    restart = Kernel()
    assert first_start(restart) == public
    assert [kind for _name, kind, _cwd in restart.spawned] == ["derive"]  # never a generator
    after = workshop.export.lstat()
    assert (after.st_ino, after.st_mtime_ns, after.st_ctime_ns) == (
        before.st_ino,
        before.st_mtime_ns,
        before.st_ctime_ns,
    )
    assert workshop.export.read_bytes() == raw
    assert renamed == []


def test_a_crash_before_the_export_publishes_the_same_key_without_a_generator(
    workshop: Workshop,
) -> None:
    """Key and owner record exist, the export does not: derive and export, never generate."""
    public = first_start()
    workshop.export.unlink()  # power cut after the owner's record, before the export rename
    restart = Kernel()
    assert first_start(restart) == public
    assert [kind for _name, kind, _cwd in restart.spawned] == ["derive"]
    assert workshop.export.read_bytes() == workshop.identity.read_bytes()


@pytest.mark.parametrize(
    "layout", ["key-directory-moved", "keys-absent", "si-emptied", "si-missing"]
)
def test_an_export_without_the_private_key_freezes_and_never_generates(
    workshop: Workshop, tmp_path: Path, layout: str
) -> None:
    """ACK Q-B8 / PLAN:369: an export whose private owner is gone is FROZEN, never a new key."""
    first_start()
    if layout == "key-directory-moved":
        workshop.directory.rename(tmp_path / "moved-away")
    elif layout == "keys-absent":
        workshop.keys.rename(tmp_path / "moved-away")
    else:
        workshop.si.rename(tmp_path / "old-si")
        if layout == "si-emptied":
            workshop.si.mkdir()
            workshop.si.chmod(0o755)
    exported = workshop.export.lstat()
    raw = workshop.export.read_bytes()
    under = _all_names(workshop.si) if workshop.si.exists() else None
    kernel = workshop_held(keyowner.FROZEN_KEY_MISSING)
    assert kernel.spawned == []
    assert (_all_names(workshop.si) if workshop.si.exists() else None) == under  # nothing made
    assert (workshop.export.read_bytes(), workshop.export.lstat().st_ino) == (raw, exported.st_ino)


def test_a_refused_bench_declaration_holds_the_workshop_before_any_key_or_export(
    workshop: Workshop, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ACK exact_source_scope: the bench ServiceSpec is validated before ANY directory write."""
    before = _tree(tmp_path)
    with monkeypatch.context() as pre_s2:
        pre_s2.delitem(sup._UIDS, "bench")  # a kernel without the literal bench row
        kernel = DeclaringKernel()
        with pytest.raises(keyowner.KeyOwnerHold) as excinfo:
            first_start(kernel)
    assert excinfo.value.word == keyowner.HELD_CUSTODY
    assert (kernel.spawned, kernel.forks) == ([], [])
    assert _tree(tmp_path) == before  # no keys, staging, identity, export or temporary
    assert first_start(DeclaringKernel()) == public_of(workshop.key.read_bytes())  # S2's row


def test_a_different_existing_export_freezes_and_is_never_replaced(workshop: Workshop) -> None:
    first_start()
    workshop.export.unlink()
    workshop.export.write_bytes(keyowner.encode_identity(keyowner.owner("bench"), fresh_public()))
    workshop.export.chmod(0o444)
    before = (workshop.export.read_bytes(), workshop.export.lstat().st_ino)
    kernel = workshop_held(keyowner.FROZEN_KEY_CHANGED)
    assert [kind for _name, kind, _cwd in kernel.spawned] == ["derive"]  # the derive, no keygen
    assert (workshop.export.read_bytes(), workshop.export.lstat().st_ino) == before
    assert _names(workshop.si_out) == ["bench.identity"]


def _snapshot(root: Path) -> list[tuple[str, tuple[int, ...], bytes | None]]:
    """Every entry below ``root``: its name, inode/mode/owner/nlink/size/times, a file's bytes."""
    rows = []
    for path in sorted(root.rglob("*")):
        info = path.lstat()
        data = path.read_bytes() if path.is_file() and not path.is_symlink() else None
        rows.append((str(path.relative_to(root)), keyowner._identity(info), data))
    return rows


def _replace_export(workshop: Workshop, key: str) -> None:
    workshop.export.unlink()
    workshop.export.write_bytes(keyowner.encode_identity(keyowner.owner("bench"), key))
    workshop.export.chmod(0o444)


def test_an_export_of_another_key_without_the_owner_record_freezes_before_any_publication(
    workshop: Workshop, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ROOT_BENCH_REVIEW_ACK c00d7001 decision1 (review finding 1): export A, key B, no record.

    A mis-restored /data/si: the export holds A, the custody-valid private key is B and the
    owner record is absent. The existing export is the start's expected identity, compared
    with the derive (B) BEFORE the owner record is published: FROZEN_KEY_CHANGED, no record of
    B, and every byte, inode, mode and time below sb, si and si-out unchanged.
    """
    first_start()
    key = public_of(workshop.key.read_bytes())  # B, kept in Root's custody
    exported = fresh_public()  # A
    assert exported != key
    _replace_export(workshop, exported)
    workshop.identity.unlink()
    before = _snapshot(tmp_path)
    renamed = _recording_renames(monkeypatch)
    kernel = workshop_held(keyowner.FROZEN_KEY_CHANGED)
    assert [kind for _name, kind, _cwd in kernel.spawned] == ["derive"]  # never a generator
    assert renamed == []  # nothing published: no owner record, no export
    assert not workshop.identity.exists()  # no immutable record of the changed key B
    assert _snapshot(tmp_path) == before
    workshop_held(keyowner.FROZEN_KEY_CHANGED)  # the next start freezes the same way


def test_an_export_of_the_same_key_without_the_owner_record_publishes_only_the_record(
    workshop: Workshop, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Control of decision1: a matching export is accepted; the record is published once."""
    public = first_start()
    workshop.identity.unlink()  # power cut before the owner record of a restored export
    exported = workshop.export.lstat()
    renamed = _recording_renames(monkeypatch)
    restart = Kernel()
    assert first_start(restart) == public
    assert [kind for _name, kind, _cwd in restart.spawned] == ["derive"]
    assert renamed == [(".bench.identity.new", "bench.identity")]  # the owner record only
    assert workshop.identity.read_bytes() == workshop.export.read_bytes()
    assert keyowner._identity(workshop.export.lstat()) == keyowner._identity(exported)


@pytest.mark.parametrize(
    ("layout", "word"),
    [("keys-present", keyowner.FROZEN_KEY_MISSING), ("keys-absent", keyowner.MISSING_IDENTITY)],
)
def test_an_expected_identity_never_lets_a_missing_key_be_generated(
    world: World, layout: str, word: str
) -> None:
    """decision1: ``expected`` plays the pinned row's part even when generation is allowed."""
    _bench_base(world)
    if layout == "keys-present":
        (world.si / "keys").mkdir()
        (world.si / "keys").chmod(0o700)
    before = _tree(world.si)
    kernel = Kernel()
    with pytest.raises(keyowner.KeyOwnerHold) as excinfo:
        keyowner.ensure_identity(kernel, state, "bench", generate=True, expected=fresh_public())
    assert excinfo.value.word == word
    assert (kernel.spawned, kernel.forks) == ([], [])  # no declaration, generator or staging
    assert _tree(world.si) == before  # no keys directory, key or record was created


@pytest.mark.parametrize("kind", ["directory", "file", "dangling-symlink"])
def test_a_leftover_export_temporary_holds_before_any_probe(workshop: Workshop, kind: str) -> None:
    observe = _plant(workshop.temporary, kind)
    before = observe()
    kernel = workshop_held(keyowner.HELD_LEFTOVER)
    assert (kernel.spawned, kernel.forks) == ([], [])
    assert observe() == before  # kept for explicit recovery, never deleted or reused
    assert _names(workshop.si) == []  # no key, keys or staging was made
    assert _names(workshop.si_out) == [workshop.temporary.name]


def _transport_damage(workshop: Workshop, tmp_path: Path, damage: str) -> Callable[[], object]:
    """One si-out or /data custody anomaly; return an observation the HOLD must keep."""
    if damage == "si-out-symlink":
        real = tmp_path / "elsewhere"
        real.mkdir()
        real.chmod(0o755)
        workshop.si_out.rmdir()
        workshop.si_out.symlink_to(real)
        return workshop.si_out.readlink
    if damage == "data-group-writable":
        workshop.si_out.parent.chmod(0o775)
        return lambda: mode(workshop.si_out.parent)
    wanted = {"si-out-0775": 0o775, "si-out-0777-empty": 0o777, "si-out-0777-nonempty": 0o777}
    if damage == "si-out-0777-nonempty":
        (workshop.si_out / "stranger").write_bytes(b"kept")
    workshop.si_out.chmod(wanted[damage])
    return lambda: (mode(workshop.si_out), _names(workshop.si_out))


@pytest.mark.parametrize(
    "damage",
    [
        "si-out-symlink",
        "si-out-0775",
        "si-out-0777-empty",  # a fresh RouterOS mount root (ACK Q-B1: HOLD, never chmodded)
        "si-out-0777-nonempty",
        "data-group-writable",
    ],
)
def test_si_out_custody_anomalies_hold_before_any_key_and_are_never_repaired(
    workshop: Workshop, tmp_path: Path, damage: str
) -> None:
    observe = _transport_damage(workshop, tmp_path, damage)
    before = observe()
    kernel = workshop_held(keyowner.HELD_EXPORT_TRANSPORT)
    assert (kernel.spawned, kernel.forks) == ([], [])
    assert observe() == before
    assert _names(workshop.si) == []  # the custody check precedes ensure_identity


@pytest.mark.parametrize("field", ["st_uid", "st_gid"])
@pytest.mark.parametrize("target", ["si-out", "data"])
def test_a_foreign_owned_si_out_or_data_holds(
    workshop: Workshop, monkeypatch: pytest.MonkeyPatch, target: str, field: str
) -> None:
    """A non-Root owner (DATA fstat: a non-root test cannot chown) is never Root custody."""
    wanted = (workshop.si_out if target == "si-out" else workshop.si_out.parent).stat()

    def fstat(descriptor: int) -> object:
        info = os.fstat(descriptor)
        if (info.st_dev, info.st_ino) != (wanted.st_dev, wanted.st_ino):
            return info
        fields = {item: getattr(info, item) for item in dir(info) if item.startswith("st_")}
        fields[field] += 1
        return SimpleNamespace(**fields)

    monkeypatch.setattr(keyowner, "os", OsView(fstat=fstat))
    kernel = workshop_held(keyowner.HELD_EXPORT_TRANSPORT)
    assert kernel.spawned == []
    assert _names(workshop.si) == []


def test_a_missing_si_out_holds_and_creates_nothing(workshop: Workshop) -> None:
    workshop.si_out.rmdir()
    kernel = workshop_held(keyowner.HELD_EXPORT_TRANSPORT)
    assert kernel.spawned == []
    assert not workshop.si_out.exists()  # never created
    assert _names(workshop.si) == []  # no key generated before the transport exists


@pytest.mark.parametrize("wrong", [0o777, 0o775], ids=["0777", "0775"])
def test_a_fresh_wrong_mode_si_root_holds_the_first_start_and_is_never_repaired(
    workshop: Workshop, wrong: int
) -> None:
    """Review finding 4 / ACK Q-B1: an empty 0777 /data/si mount root HOLDs, never chmodded."""
    workshop.si.chmod(wrong)
    kernel = workshop_held(keyowner.HELD_CUSTODY)
    assert (kernel.spawned, kernel.forks) == ([], [])
    assert (mode(workshop.si), _names(workshop.si)) == (wrong, [])  # still empty and wrong-mode
    assert _names(workshop.si_out) == []  # no export without the owner's custody


def _export_damage(workshop: Workshop, tmp_path: Path, damage: str) -> None:
    record = keyowner.encode_identity(keyowner.owner("bench"), fresh_public())
    if damage == "export-symlink":
        real = tmp_path / "real.identity"
        real.write_bytes(record)
        real.chmod(0o444)
        workshop.export.symlink_to(real)
        return
    if damage == "export-fifo":
        os.mkfifo(workshop.export, 0o444)
        return
    if damage == "export-second-link":
        workshop.export.write_bytes(record)
        workshop.export.chmod(0o444)
        os.link(workshop.export, tmp_path / "alias.identity")
        return
    replacement = {
        "export-mode-0644": record,
        "export-mode-0400": record,
        "export-oversize": record[:-1] + b" " * 1024 + b"\n",
        "export-noncanonical": record.replace(b'","', b'", "', 1),
        "export-no-lf": record[:-1],
        "export-wrong-id": record.replace(b'"id":"bench"', b'"id":"sbgk"'),
        "export-wrong-container": record.replace(b"trader-workshop", b"trader-sbox"),
        "export-empty": b"",
    }[damage]
    workshop.export.write_bytes(replacement)
    workshop.export.chmod({"export-mode-0644": 0o644, "export-mode-0400": 0o400}.get(damage, 0o444))


@pytest.mark.parametrize(
    "damage",
    [
        "export-symlink",
        "export-fifo",
        "export-second-link",
        "export-mode-0644",
        "export-mode-0400",
        "export-oversize",
        "export-noncanonical",
        "export-no-lf",
        "export-wrong-id",
        "export-wrong-container",
        "export-empty",
    ],
)
def test_export_custody_anomalies_hold_before_any_key_and_are_never_repaired(
    workshop: Workshop, tmp_path: Path, damage: str
) -> None:
    _export_damage(workshop, tmp_path, damage)
    before = (workshop.export.lstat(), _names(workshop.si_out))
    kernel = workshop_held(keyowner.HELD_EXPORT_CUSTODY)
    assert (kernel.spawned, kernel.forks) == ([], [])
    after = (workshop.export.lstat(), _names(workshop.si_out))
    assert _identity_of(after[0]) == _identity_of(before[0])  # never chmodded or rewritten
    assert after[1] == before[1]
    assert _names(workshop.si) == []  # an unreadable export is never a reason to generate


def _identity_of(info: os.stat_result) -> tuple[int, ...]:
    return (info.st_ino, info.st_mode, info.st_nlink, info.st_size, info.st_mtime_ns)


def _export_rename_failing(
    workshop: Workshop, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> bytes:
    """The export's NOREPLACE rename fails in one way; every other publication is real."""
    real = state._rename_owned_entry
    foreign = b"another entry took the fixed name\n"
    si_out = workshop.si_out.stat()

    def failing(parent: int, source: str, target: str) -> None:
        held_at = os.fstat(parent)
        if (held_at.st_dev, held_at.st_ino) != (si_out.st_dev, si_out.st_ino):
            real(parent, source, target)
            return
        if failure == "exists":
            workshop.export.write_bytes(foreign)  # appears just before the NOREPLACE rename
            real(parent, source, target)
        if failure == "replaced":
            workshop.temporary.rename(tmp_path / "moved.identity")
            workshop.temporary.write_bytes(foreign)
        elif failure == "vanished":
            workshop.temporary.unlink()
        raise OSError(errno.EIO, "native text")

    monkeypatch.setattr(state, "_rename_owned_entry", failing)
    return foreign


@pytest.mark.parametrize("failure", ["refused", "exists", "replaced", "vanished"])
def test_an_export_publication_failure_removes_only_its_own_temporary(
    workshop: Workshop, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    real = state._rename_owned_entry
    foreign = _export_rename_failing(workshop, tmp_path, monkeypatch, failure)
    kernel = workshop_held(keyowner.HELD_EXPORT_CUSTODY)  # never a raw native error
    assert [kind for _name, kind, _cwd in kernel.spawned] == ["keygen", "derive"]
    monkeypatch.setattr(state, "_rename_owned_entry", real)
    if failure == "replaced":
        assert _names(workshop.si_out) == [workshop.temporary.name]
        assert workshop.temporary.read_bytes() == foreign  # not its inode: kept
        workshop_held(keyowner.HELD_LEFTOVER)  # the kept entry holds the next start
        return
    if failure == "exists":
        assert _names(workshop.si_out) == ["bench.identity"]
        assert workshop.export.read_bytes() == foreign  # the racing bytes, never replaced
        workshop_held(keyowner.HELD_EXPORT_CUSTODY)  # and never accepted as the export
        return
    assert _names(workshop.si_out) == []  # its own temporary removed or already gone
    restart = Kernel()
    assert first_start(restart) == public_of(workshop.key.read_bytes())  # nothing stale blocks
    assert [kind for _name, kind, _cwd in restart.spawned] == ["derive"]
    assert _names(workshop.si_out) == ["bench.identity"]


def test_the_export_temporary_is_created_exclusively(workshop: Workshop) -> None:
    """A racing entry at the fixed name is never opened, written or published (O_EXCL)."""
    public = first_start()
    workshop.export.unlink()
    workshop.temporary.write_bytes(b"racing entry\n")
    workshop.temporary.chmod(0o600)  # writable: only O_CREAT|O_EXCL keeps it from being reused
    directory = os.open(workshop.si_out, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with pytest.raises(FileExistsError):
            keyowner._publish_export(state, directory, keyowner.owner("bench"), public)
    finally:
        os.close(directory)
    assert workshop.temporary.read_bytes() == b"racing entry\n"
    assert not workshop.export.exists()


@pytest.mark.parametrize("swap", ["another-key", "mode-0644"])
def test_an_export_that_reads_back_differently_after_its_rename_holds_and_is_kept(
    workshop: Workshop, monkeypatch: pytest.MonkeyPatch, swap: str
) -> None:
    """Review finding 3: the published export must read back as exactly the derived key."""
    real = state._rename_owned_entry
    si_out = workshop.si_out.stat()
    other = fresh_public()

    def swapping(parent: int, source: str, target: str) -> None:
        real(parent, source, target)
        held_at = os.fstat(parent)
        if (held_at.st_dev, held_at.st_ino) == (si_out.st_dev, si_out.st_ino):
            if swap == "another-key":
                _replace_export(workshop, other)  # another valid Root 0444 record
            else:
                workshop.export.chmod(0o644)

    monkeypatch.setattr(state, "_rename_owned_entry", swapping)
    kernel = workshop_held(keyowner.HELD_EXPORT_CUSTODY)
    assert [kind for _name, kind, _cwd in kernel.spawned] == ["keygen", "derive"]
    monkeypatch.setattr(state, "_rename_owned_entry", real)
    kept = (workshop.export.read_bytes(), keyowner._identity(workshop.export.lstat()))
    assert _names(workshop.si_out) == ["bench.identity"]  # never repaired, replaced or deleted
    workshop_held(
        keyowner.FROZEN_KEY_CHANGED if swap == "another-key" else keyowner.HELD_EXPORT_CUSTODY
    )
    assert (workshop.export.read_bytes(), keyowner._identity(workshop.export.lstat())) == kept


def test_an_export_changed_while_it_is_read_holds_before_any_probe(
    workshop: Workshop, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review finding 3: the export's identity is re-checked after its read (a race, DATA)."""
    public = first_start()
    export = workshop.export.lstat()

    def racing_pread(descriptor: int, length: int, offset: int) -> bytes:
        data = os.pread(descriptor, length, offset)
        info = os.fstat(descriptor)
        if (info.st_dev, info.st_ino) == (export.st_dev, export.st_ino):
            os.utime(workshop.export, ns=(info.st_atime_ns, info.st_mtime_ns + 1))
        return data

    monkeypatch.setattr(keyowner, "os", OsView(pread=racing_pread))
    kernel = workshop_held(keyowner.HELD_EXPORT_CUSTODY)
    assert (kernel.spawned, kernel.forks) == ([], [])
    monkeypatch.setattr(keyowner, "os", os)
    assert first_start() == public  # the export's bytes were never the problem


def test_the_workshop_never_lists_si_out_its_parent_or_the_base(
    workshop: Workshop, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Q5/Q-B9: only keys, the staging and the key directory are listed; si-out never."""
    forbidden = (workshop.si, workshop.si_out, workshop.si_out.parent)
    listed: list[str] = []

    def guarded(real: Callable[[int], object]) -> Callable[[int], object]:
        def listing(target: int) -> object:
            info = os.fstat(target)
            if any(_same(info, path) for path in forbidden):
                raise AssertionError("a directory outside the literal owned ones was listed")
            listed.append(str(Path(f"/proc/self/fd/{target}").readlink()))
            return real(target)

        return listing

    monkeypatch.setattr(
        keyowner, "os", OsView(scandir=guarded(os.scandir), listdir=guarded(os.listdir))
    )
    first = first_start()
    keys = workshop.keys
    assert set(listed) == {str(keys), str(keys / ".bench.new"), str(keys / "bench")}
    listed.clear()
    assert first_start() == first
    assert keyowner.workshop_health() == first
    assert set(listed) == {str(keys), str(keys / "bench")}


# --- review: the REAL IMAGE workshop wiring supervisor_image._bench_identity --------------------


def test_the_workshop_wiring_exports_on_the_first_start_through_the_real_owner(
    workshop: Workshop, monkeypatch: pytest.MonkeyPatch
) -> None:
    loaded = _route_image_modules(monkeypatch)
    first = Kernel()
    assert image._bench_identity(first) is None  # type: ignore[arg-type]  # Exported: no word.
    assert loaded == [
        (image.LIB / "safebox_state.py", "_trader_sbox_state"),
        (image.ADV12_KEYOWNER, "_trader_adv12_keyowner"),
    ]
    assert [kind for _name, kind, _cwd in first.spawned] == ["keygen", "derive"]
    public = keyowner.parse_identity(workshop.export.read_bytes(), keyowner.owner("bench"))
    assert public == public_of(workshop.key.read_bytes())
    restart = Kernel()
    assert image._bench_identity(restart) is None  # type: ignore[arg-type]  # The DATA kernel.
    assert [kind for _name, kind, _cwd in restart.spawned] == ["derive"]


@pytest.mark.parametrize(
    ("raised", "word"),
    [
        *((keyowner.KeyOwnerHold(word), word) for word in sorted(keyowner.WORDS)),
        (OSError(5, "native text"), keyowner.HELD_CUSTODY),
        (ValueError("parser text"), keyowner.HELD_CUSTODY),
        (RuntimeError("probe text"), keyowner.HELD_CUSTODY),
        (_KernelRefused("kernel text"), keyowner.HELD_CUSTODY),
    ],
)
def test_the_workshop_wiring_answers_one_fixed_word_for_every_owner_failure(
    monkeypatch: pytest.MonkeyPatch, raised: Exception, word: str
) -> None:
    _route_image_modules(monkeypatch)
    kernel = SimpleNamespace(SupervisorError=_KernelRefused)
    calls: list[tuple[object, ...]] = []

    def owner_start(k: object, module: object) -> str:
        calls.append((k, module))
        raise raised

    monkeypatch.setattr(keyowner, "workshop_first_start", owner_start)
    assert image._bench_identity(kernel) == word
    assert calls == [(kernel, state)]


def test_the_export_words_are_fixed_closed_words() -> None:
    assert keyowner.HELD_EXPORT_TRANSPORT == "HELD_EXPORT_TRANSPORT_REFUSED"
    assert keyowner.HELD_EXPORT_CUSTODY == "HELD_EXPORT_CUSTODY_REFUSED"
    assert {keyowner.HELD_EXPORT_TRANSPORT, keyowner.HELD_EXPORT_CUSTODY} <= keyowner.WORDS
    assert Path("/data/si-out") == keyowner.SI_OUT  # the module literal (unpatched here)
    assert (keyowner.EXPORT_MODE, keyowner.EXPORT_PARENT_MODE) == (0o444, 0o755)
    assert keyowner.READY not in keyowner.WORDS  # nothing here is READY


# --- ROLE=workshop health: the existing export and the owner's custody, read only (ACK Q-B7) ----


def test_workshop_health_reports_the_export_without_any_probe_effect_or_key_read(
    workshop: Workshop, monkeypatch: pytest.MonkeyPatch
) -> None:
    public = first_start()
    before = (_tree(workshop.si), _tree(workshop.si_out.parent))
    opened: list[str] = []

    def recording_open(name: object, flags: int, *args: object, **kwargs: object) -> int:
        opened.append(Path(str(name)).name)
        return os.open(name, flags, *args, **kwargs)  # type: ignore[arg-type]  # Real call.

    def forbidden(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("health never forks, writes, renames, chmods or chowns")

    monkeypatch.setattr(
        keyowner,
        "os",
        OsView(
            open=recording_open,
            fork=forbidden,
            write=forbidden,
            fchmod=forbidden,
            fchown=forbidden,
            chown=forbidden,
            mkdir=forbidden,
            unlink=forbidden,
            rmdir=forbidden,
        ),
    )
    monkeypatch.setattr(state, "_rename_owned_entry", forbidden)
    assert keyowner.workshop_health() == public
    assert "bench.key" not in opened  # presence and custody by stat only: never its bytes
    assert {"bench.identity"} <= set(opened)
    assert (_tree(workshop.si), _tree(workshop.si_out.parent)) == before


def _health_damage(workshop: Workshop, tmp_path: Path, damage: str) -> None:  # noqa: C901, PLR0912 -- One closed anomaly table.
    if damage == "export-missing":
        workshop.export.unlink()
    elif damage == "export-changed":
        workshop.export.unlink()
        workshop.export.write_bytes(
            keyowner.encode_identity(keyowner.owner("bench"), fresh_public())
        )
        workshop.export.chmod(0o444)
    elif damage == "export-mode":
        workshop.export.chmod(0o644)
    elif damage == "export-leftover":
        workshop.temporary.write_bytes(b"partial")
    elif damage == "si-out-0777":
        workshop.si_out.chmod(0o777)
    elif damage == "key-directory-moved":
        workshop.directory.rename(tmp_path / "moved-away")
    elif damage == "keys-absent":
        workshop.keys.rename(tmp_path / "moved-away")
    elif damage == "si-missing":
        workshop.si.rename(tmp_path / "old-si")
    elif damage == "key-mode":
        workshop.key.chmod(0o440)
    elif damage == "key-missing":
        workshop.key.unlink()
    elif damage == "staging-leftover":
        (workshop.keys / ".bench.new").mkdir()
    elif damage == "identity-leftover":
        (workshop.keys / ".bench.identity.new").write_bytes(b"partial")
    elif damage == "identity-missing":
        workshop.identity.unlink()
    elif damage == "keys-publication-leftover":
        (workshop.si / ".keys.new").mkdir()
    elif damage == "si-mode":
        workshop.si.chmod(0o777)
    else:
        assert damage == "foreign-entry"
        (workshop.keys / "stranger").mkdir()


HEALTH_WORDS = {
    "export-missing": keyowner.MISSING_IDENTITY,
    "export-changed": keyowner.FROZEN_KEY_CHANGED,
    "export-mode": keyowner.HELD_EXPORT_CUSTODY,
    "export-leftover": keyowner.HELD_LEFTOVER,
    "si-out-0777": keyowner.HELD_EXPORT_TRANSPORT,
    "key-directory-moved": keyowner.FROZEN_KEY_MISSING,
    "keys-absent": keyowner.FROZEN_KEY_MISSING,
    "si-missing": keyowner.FROZEN_KEY_MISSING,
    "key-mode": keyowner.HELD_CUSTODY,
    "key-missing": keyowner.HELD_CUSTODY,
    "staging-leftover": keyowner.HELD_LEFTOVER,
    "identity-leftover": keyowner.HELD_LEFTOVER,
    "identity-missing": keyowner.MISSING_IDENTITY,
    "keys-publication-leftover": keyowner.HELD_LEFTOVER,
    "si-mode": keyowner.HELD_CUSTODY,
    "foreign-entry": keyowner.HELD_CUSTODY,
}


@pytest.mark.parametrize("damage", sorted(HEALTH_WORDS))
def test_workshop_health_refuses_a_missing_or_changed_publication_or_key_and_changes_nothing(
    workshop: Workshop, tmp_path: Path, damage: str
) -> None:
    first_start()
    _health_damage(workshop, tmp_path, damage)
    before = (_tree(tmp_path), _tree(workshop.si_out.parent))
    with pytest.raises(keyowner.KeyOwnerHold) as excinfo:
        keyowner.workshop_health()
    assert excinfo.value.word == HEALTH_WORDS[damage]
    assert (_tree(tmp_path), _tree(workshop.si_out.parent)) == before  # no repair, no effect


def test_adv12_keyowner_pins_its_subject_constants() -> None:
    assert keyowner.FROZEN_KEY_CHANGED == "FROZEN_KEY_CHANGED"
    assert keyowner.FROZEN_KEY_MISSING == "FROZEN_KEY_MISSING"
    assert keyowner.HELD_CUSTODY == "HELD_CUSTODY_REFUSED"
    assert keyowner.HELD_LEFTOVER == "HELD_LEFTOVER_TEMPORARY"
    assert keyowner.HELD_SEAM == "HELD_DERIVE_SEAM_MISSING"
    assert keyowner.KEY_BYTES == 32
    assert keyowner.MISSING_IDENTITY == "MISSING_IDENTITY"
    assert keyowner.NS == 1000000000
    assert keyowner.READY == "IDENTITY_READY"
    assert keyowner.ROOT_UID == 0
    assert (
        frozenset(
            {
                "FROZEN_KEY_CHANGED",
                "FROZEN_KEY_MISSING",
                "HELD_CUSTODY_REFUSED",
                "HELD_DERIVE_SEAM_MISSING",
                "HELD_EXPORT_CUSTODY_REFUSED",
                "HELD_EXPORT_TRANSPORT_REFUSED",
                "HELD_LEFTOVER_TEMPORARY",
                "HELD_PROBE_REFUSED",
                "MISSING_IDENTITY",
            }
        )
        == keyowner.WORDS
    )
    assert sup.HELPER_READY_FD == 4
    assert sup.KEY_FD == 3
    assert sup.NS == 1000000000
    assert sup.SBOX_METADATA_FDS == (4, 5, 6)
    assert Path("/usr/local/lib/trader-vps") == image.LIB
    assert Path("/usr/local/lib/trader-vps/adv12_keyowner.py") == image.ADV12_KEYOWNER
