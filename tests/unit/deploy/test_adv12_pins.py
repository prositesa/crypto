# IMAGE standalone deploy namespace.
# ruff: noqa: INP001
"""Current empty PA-1 publication and retained legacy ADV-12 component controls (Linux DATA).

ROOT_SI9_KEY_OWNER_ABI_ACK a17c8d43 Q4/Q7-Q10 and supplement 1c5aa56b "C5_complete_pins".
The Root uid, the owner uids and the fixed paths are module literals projected onto a tmp tree
owned by the test uid; the sbgk identity comes from the REAL owner path (actual derive probes
through the real supervisor spawner); the bench identity stands in for the workshop Root's
export as fixture DATA. The read-only si-out mount, the native Root operator and the
/data/sb mount observation are stubbed DATA here; none of this is production provenance,
native Root custody, an init or READY.
"""

from __future__ import annotations

import hashlib
import os
import sys
from dataclasses import dataclass
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from deploy.router import adv12_keyowner as keyowner
from deploy.router import adv12_pins as pins
from deploy.router import safebox_state as state
from deploy.router import supervisor as sup
from tests.unit.deploy.test_adv12_keyowner import Kernel, OsView

from trader_safebox.gate import peerauth

if TYPE_CHECKING:
    from pathlib import Path

REAL_READONLY = pins._readonly


def fresh_public() -> str:
    return (
        Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    )


@dataclass
class World:
    sb: Path
    si_out: Path
    sbgk: str
    bench: str

    @property
    def table(self) -> Path:
        return self.sb / "trust" / "pins.json"

    @property
    def export(self) -> Path:
        return self.si_out / "bench.identity"


def export_bench(si_out: Path, key: str) -> None:
    path = si_out / "bench.identity"
    path.write_bytes(keyowner.encode_identity(keyowner.owner("bench"), key))
    path.chmod(0o444)


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    uid = os.getuid()
    assert uid != 0  # Root and owner uids are projected onto this non-root uid...
    assert uid == os.getgid()  # ...whose group id is the same number
    base = tmp_path.resolve()
    sb = base / "sb"
    sb.mkdir()
    sb.chmod(0o755)
    transport = base / "transport"
    transport.mkdir()
    transport.chmod(0o755)
    si_out = transport / "si-out"
    si_out.mkdir()
    si_out.chmod(0o755)
    for name in ("ROOT_UID", "SBGK_UID", "BENCH_UID"):
        monkeypatch.setattr(keyowner, name, uid)
    monkeypatch.setattr(keyowner, "SB", sb)
    monkeypatch.setattr(keyowner, "PYTHON", sys.executable)
    monkeypatch.setattr(state, "ROOT_UID", uid)
    monkeypatch.setattr(state, "MOUNT", sb)
    monkeypatch.setattr(pins, "ROOT_UID", uid)
    monkeypatch.setattr(pins, "SI_OUT", si_out)
    sbgk = keyowner.ensure_identity(Kernel(), state, "sbgk", generate=True)  # ordinary start
    bench = fresh_public()
    export_bench(si_out, bench)
    return World(sb, si_out, sbgk, bench)


@pytest.fixture
def operator(world: World, monkeypatch: pytest.MonkeyPatch) -> World:
    """Stubbed native observations (DATA): Root operator, /data/sb mount, read-only si-out."""
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    monkeypatch.setattr(os, "getresgid", lambda: (0, 0, 0))
    monkeypatch.setattr(state, "_state_mount", lambda: ["36", "259:3", "/sb", "rw"])
    monkeypatch.setattr(pins, "_readonly", lambda _fd: True)
    return world


def publish(kernel: Kernel | None = None, *, peer_auth: str = "uid") -> bytes:
    """The retained legacy component; never the current native init publisher."""
    return pins.publish_pins(
        kernel or Kernel(), state=state, keyowner=keyowner, peer_auth=peer_auth
    )


def holds(word: str, *, peer_auth: str = "uid") -> None:
    with pytest.raises(pins.PinsHold) as excinfo:
        publish(peer_auth=peer_auth)
    assert excinfo.value.word == word


def publish_current(world: World) -> bytes:
    """Run the original current native PA-1 constructor on the ordinary-UID custody fixture."""
    state.publish_init_pins()
    return world.table.read_bytes()


def current_conflict(world: World) -> None:
    with pytest.raises(state.ImportControlError) as failure:
        publish_current(world)
    assert failure.value.args == ("import immutable metadata differs",)


# --- the bytes ------------------------------------------------------------------------------------


def test_legacy_format1_bytes_are_preserved_and_refused_by_current_native_init() -> None:
    sbgk, bench = fresh_public(), fresh_public()
    raw = pins.pins_bytes(sbgk, bench)
    assert raw == (
        b'{"format":1,"pins":{"bench":{"container":"trader-workshop","key":"'
        + bench.encode()
        + b'"},"sbgk":{"container":"trader-sbox","key":"'
        + sbgk.encode()
        + b'"}},"seq":1}'
    )
    assert not raw.endswith(b"\n")
    with pytest.raises(peerauth.PeerAuthError) as held:
        peerauth.parse_held_pins(raw)
    assert held.value.args == ("pins refused",)
    with pytest.raises(state.InitControlError) as refused:
        state.parse_init_pins(raw)
    assert refused.value.args == ("init pins refused",)


def test_current_empty_pa1_table_is_accepted_by_both_original_native_parsers() -> None:
    raw = b'{"format":1,"pins":{},"seq":1}'
    table = peerauth.parse_held_pins(raw)
    assert peerauth._pins_bytes(table) == raw
    assert table.seq == 1
    assert dict(table.pins) == {}
    assert state.parse_init_pins(raw) == {}


@pytest.mark.parametrize(
    ("sbgk", "bench"),
    [("0" * 64, "ab" * 32), ("ab" * 32, "ab" * 32), ("AB" * 32, "cd" * 32), ("ab" * 31, "cd" * 32)],
)
def test_zero_equal_or_malformed_keys_never_make_a_table(sbgk: str, bench: str) -> None:
    with pytest.raises(pins.PinsHold) as excinfo:
        pins.pins_bytes(sbgk, bench)
    assert excinfo.value.word == pins.HELD_PINS_REFUSED


# --- publication ----------------------------------------------------------------------------------


def test_publication_is_root0400_single_link_no_replace_and_idempotent(operator: World) -> None:
    raw = publish_current(operator)
    assert raw == b'{"format":1,"pins":{},"seq":1}'
    info = operator.table.stat()
    assert (info.st_mode & 0o7777, info.st_nlink) == (0o400, 1)
    assert operator.table.read_bytes() == raw
    assert publish_current(operator) == raw
    assert operator.table.stat().st_ino == info.st_ino  # held, never replaced
    assert sorted(p.name for p in (operator.sb / "trust").iterdir()) == [
        "pins.json",
        "sbgk.identity",
    ]


BASIS = b'{"files":{},"format":"trader.sbox-bootstrap-source.v1","source_bytes":0,"source_files":0}'


def test_pins_sha256_is_over_the_exact_held_bytes_without_lf(
    operator: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The published table satisfies Root's init hold: intent.pins_sha256 hashes these bytes."""
    raw = publish_current(operator)
    target = operator.sb / "state"
    target.mkdir()
    target.chmod(0o700)
    (target / "vault.tv1").write_bytes(b"public ciphertext fixture")
    (target / "vault.tv1").chmod(0o600)
    monkeypatch.setattr(state, "SBOX_UID", os.getuid())
    descriptors: list[int] = []
    try:
        _releases, _held, intent, _hash, _finished = state._prepare_init(
            BASIS, sup.NativeClock(), descriptors
        )
    finally:
        state._close_owned(descriptors)
    assert intent["pins_sha256"] == hashlib.sha256(raw).hexdigest()
    assert (operator.sb / "releases" / "INIT_INTENT").exists()


def test_current_init_preserves_a_legacy_table_with_another_bench_key(
    operator: World,
) -> None:
    other = pins.pins_bytes(operator.sbgk, fresh_public())
    operator.table.write_bytes(other)
    operator.table.chmod(0o400)
    current_conflict(operator)
    assert operator.table.read_bytes() == other


def test_current_init_preserves_a_legacy_table_with_another_sbgk_key(operator: World) -> None:
    other = pins.pins_bytes(fresh_public(), operator.bench)
    operator.table.write_bytes(other)
    operator.table.chmod(0o400)
    current_conflict(operator)
    assert operator.table.read_bytes() == other


def test_current_empty_table_under_another_sequence_is_never_resequenced(operator: World) -> None:
    other = b'{"format":1,"pins":{},"seq":2}'
    operator.table.write_bytes(other)
    operator.table.chmod(0o400)
    current_conflict(operator)
    assert operator.table.read_bytes() == other


def test_a_concurrent_different_publication_is_never_replaced(
    operator: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = pins.pins_bytes(operator.sbgk, fresh_public())
    real = state._immutable

    def racing(parent: int, name: str, raw: bytes) -> bytes:
        operator.table.write_bytes(other)  # appears between the check and the NOREPLACE rename
        operator.table.chmod(0o400)
        return real(parent, name, raw)

    monkeypatch.setattr(state, "_immutable", racing)
    current_conflict(operator)
    assert operator.table.read_bytes() == other


# --- HOLDs that write nothing -----------------------------------------------------------------


def _nothing_written(world: World) -> None:
    assert not world.table.exists()
    assert not (world.sb / "releases").exists()


def test_key_mode_holds_without_any_io(operator: World, monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> str:
        raise AssertionError("no owner probe or Root IO in unqualified key mode")

    monkeypatch.setattr(keyowner, "ensure_identity", forbidden)
    holds(pins.HELD_KEY_MODE, peer_auth="key")
    _nothing_written(operator)


def test_the_operator_check_precedes_any_io(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    assert os.getresuid() != (0, 0, 0)

    def forbidden(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("no mount, owner or record IO before the native Root check")

    monkeypatch.setattr(state, "_state_mount", forbidden)
    monkeypatch.setattr(keyowner, "ensure_identity", forbidden)
    holds(pins.HELD_OPERATOR)
    _nothing_written(world)


def test_a_missing_sbgk_identity_holds_and_step_zero_never_generates(
    operator: World, tmp_path: Path
) -> None:
    (operator.sb / "keys" / "sbgk").rename(tmp_path / "moved-away")
    (operator.sb / "trust" / "sbgk.identity").unlink()
    kernel = Kernel()
    with pytest.raises(keyowner.KeyOwnerHold) as excinfo:
        publish(kernel)
    assert excinfo.value.word == keyowner.MISSING_IDENTITY
    assert kernel.spawned == []
    assert not (operator.sb / "keys" / "sbgk").exists()
    _nothing_written(operator)


def _bench_damage(
    world: World, tmp_path: Path, damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = world.export.read_bytes()
    if damage == "missing-file":
        world.export.unlink()
    elif damage == "missing-transport":
        world.export.unlink()
        world.si_out.rmdir()
    elif damage == "pa2-mapped-owner":
        monkeypatch.setattr(pins, "OVERFLOW_UID", os.getuid())  # DATA: the 65534 overflow owner
    elif damage == "writable-transport":
        monkeypatch.setattr(pins, "_readonly", REAL_READONLY)  # this tmp tree is writable
    elif damage == "group-writable-transport":
        world.si_out.chmod(0o775)
    elif damage == "symlink":
        world.export.rename(tmp_path / "real.identity")
        world.export.symlink_to(tmp_path / "real.identity")
    elif damage == "second-link":
        os.link(world.export, tmp_path / "alias.identity")
    elif damage == "mode":
        world.export.chmod(0o644)
    else:
        replacement = {
            "zero-key": record.replace(world.bench.encode(), b"0" * 64),
            "wrong-id": record.replace(b'"id":"bench"', b'"id":"sbgk"'),
            "wrong-container": record.replace(b"trader-workshop", b"trader-sbox"),
            "no-lf": record[:-1],
            "extra-field": record.replace(b'{"container"', b'{"by":"bench","container"'),
            "oversize": record[:-1] + b" " * 1024 + b"\n",
            "same-as-sbgk": record.replace(world.bench.encode(), world.sbgk.encode()),
        }[damage]
        world.export.unlink()
        world.export.write_bytes(replacement)
        world.export.chmod(0o444)


@pytest.mark.parametrize(
    ("damage", "word"),
    [
        ("missing-file", pins.MISSING_BENCH),
        ("missing-transport", pins.MISSING_BENCH),
        ("pa2-mapped-owner", pins.HELD_BENCH_PA2),
        ("writable-transport", pins.HELD_BENCH_TRANSPORT),
        ("group-writable-transport", pins.HELD_BENCH_TRANSPORT),
        ("symlink", pins.HELD_BENCH_TRANSPORT),
        ("second-link", pins.HELD_BENCH_CUSTODY),
        ("mode", pins.HELD_BENCH_CUSTODY),
        ("zero-key", pins.HELD_BENCH_CUSTODY),
        ("wrong-id", pins.HELD_BENCH_CUSTODY),
        ("wrong-container", pins.HELD_BENCH_CUSTODY),
        ("no-lf", pins.HELD_BENCH_CUSTODY),
        ("extra-field", pins.HELD_BENCH_CUSTODY),
        ("oversize", pins.HELD_BENCH_CUSTODY),
        ("same-as-sbgk", pins.HELD_PINS_REFUSED),
    ],
)
def test_a_missing_or_unqualified_bench_identity_holds_and_writes_nothing(
    operator: World,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    damage: str,
    word: str,
) -> None:
    """Never a fake, local or sbox-generated bench key; PA-2 content-only is no provenance."""
    _bench_damage(operator, tmp_path, damage, monkeypatch)
    holds(word)
    _nothing_written(operator)
    assert not (operator.sb / "keys" / "bench").exists()


@pytest.mark.parametrize("field", ["st_uid", "st_gid"])
@pytest.mark.parametrize("directory", ["transport", "si-out"])
def test_a_transport_directory_alone_owned_by_the_overflow_id_holds_as_pa2(
    operator: World, monkeypatch: pytest.MonkeyPatch, directory: str, field: str
) -> None:
    """Review R4: the directory-level PA-2 branch (the record itself keeps a native owner).

    The 65534 overflow id is a mapped owner a non-root test cannot create: Root's fstat of that
    one directory reports it (DATA); every other observation is the real one.
    """
    target = operator.si_out if directory == "si-out" else operator.si_out.parent
    wanted = target.stat()
    assert pins.OVERFLOW_UID == 65534  # the module literal, not patched here
    assert pins.OVERFLOW_UID not in (operator.export.stat().st_uid, operator.export.stat().st_gid)

    def fstat(descriptor: int) -> object:
        info = os.fstat(descriptor)
        if (info.st_dev, info.st_ino) != (wanted.st_dev, wanted.st_ino):
            return info
        fields = {item: getattr(info, item) for item in dir(info) if item.startswith("st_")}
        fields[field] = pins.OVERFLOW_UID
        return SimpleNamespace(**fields)

    monkeypatch.setattr(pins, "os", OsView(fstat=fstat))
    holds(pins.HELD_BENCH_PA2)  # never the generic transport word: PA-2 is named as such
    _nothing_written(operator)


def test_a_local_bench_key_derivable_through_the_real_seam_never_replaces_the_export(
    operator: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Legacy export custody is real; neither that key nor a local key enters PA-1 pins."""
    si = tmp_path.resolve() / "si"
    si.mkdir()
    si.chmod(0o755)
    monkeypatch.setattr(keyowner, "SI", si)
    local = keyowner.ensure_identity(Kernel(), state, "bench", generate=True)  # the real seam
    assert local != operator.bench
    operator.export.unlink()
    holds(pins.MISSING_BENCH)  # never the local key, never a fake one
    _nothing_written(operator)
    export_bench(operator.si_out, operator.bench)
    assert pins.read_bench_identity(keyowner) == operator.bench
    raw = publish_current(operator)
    assert raw == b'{"format":1,"pins":{},"seq":1}'
    assert local.encode() not in operator.table.read_bytes()
    assert operator.bench.encode() not in raw


def test_legacy_workshop_export_is_read_exactly_and_current_pa1_pins_stay_empty(
    operator: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The original legacy exporter and reader agree; current native init adds no Part B key.

    The real ``workshop_first_start`` (real bench probes through the FD7 seam) writes the export
    into the very si-out projection the pins reader holds; nothing is stubbed between them.
    """
    si = tmp_path.resolve() / "si"
    si.mkdir()
    si.chmod(0o755)
    monkeypatch.setattr(keyowner, "SI", si)
    monkeypatch.setattr(keyowner, "SI_OUT", operator.si_out)
    operator.export.unlink()
    exported = keyowner.workshop_first_start(Kernel(), state)
    assert exported != operator.bench
    assert operator.export.read_bytes() == (si / "keys" / "bench.identity").read_bytes()
    assert pins.read_bench_identity(keyowner) == exported
    raw = publish_current(operator)
    assert raw == b'{"format":1,"pins":{},"seq":1}'
    assert operator.table.read_bytes() == raw
    assert exported.encode() not in raw


def test_adv12_pins_pins_its_subject_constants() -> None:
    assert keyowner.FROZEN_KEY_CHANGED == "FROZEN_KEY_CHANGED"
    assert keyowner.MISSING_IDENTITY == "MISSING_IDENTITY"
    assert pins.HELD_BENCH_CUSTODY == "HELD_BENCH_CUSTODY_REFUSED"
    assert pins.HELD_BENCH_PA2 == "HELD_BENCH_PA2_UNQUALIFIED"
    assert pins.HELD_BENCH_TRANSPORT == "HELD_BENCH_TRANSPORT_REFUSED"
    assert pins.HELD_PINS_REFUSED == "HELD_PINS_REFUSED"
    assert pins.MISSING_BENCH == "MISSING_BENCH_IDENTITY"
