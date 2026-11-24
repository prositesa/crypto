# IMAGE standalone deploy namespace.
# ruff: noqa: INP001
"""SI9 Root init client, custody parsers and the ordinary-start metadata slots (Linux DATA).

Real local descriptors and DATA routes only: no Root admission, no /data/sb, no production
init, key move or READY. The positive native Root init transaction (actual UID0, the 1010
daemon and /data/sb custody) is owed to the router's governed Root control.
"""

from __future__ import annotations

import hashlib
import json
import os
import select
import signal
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from deploy.router import safebox_state as state
from deploy.router import supervisor as sup
from deploy.router import supervisor_image as image

from trader_safebox.gate import peerauth
from trader_safebox.vault.state_binding import (
    InitIntent,
    InitResult,
    encode_init_result,
    encode_intent,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


GENUINE = {
    "bench": {"container": "trader-workshop", "key": "2b" * 32},
    "sbgk": {"container": "trader-sbox", "key": "1a" * 32},
}
PINS = canonical({"format": 1, "pins": GENUINE, "seq": 0})
BASIS = canonical(
    {"files": {}, "format": "trader.sbox-bootstrap-source.v1", "source_bytes": 0, "source_files": 0}
)
INTENT = InitIntent(
    state_id="0123456789abcdef0123456789abcdef",
    basis_sha256=hashlib.sha256(BASIS).hexdigest(),
    pins_sha256=hashlib.sha256(PINS).hexdigest(),
)
RAW_INTENT = encode_intent(INTENT)
INTENT_SHA = hashlib.sha256(RAW_INTENT).hexdigest()


# --- Root's standalone records mirror the SafeBox codecs exactly --------------------------------


def test_root_pin_rows_mirror_the_safebox_parser() -> None:
    adv12 = {peer: c for c, peers in peerauth.ADV12_PEERS.items() for peer in peers}
    pa2 = {peer: c for c, peers in peerauth.CONTAINER_PEERS.items() for peer in peers}
    assert adv12 == state._ADV12_PINS
    assert pa2 == state._PA2_PINS
    assert (state.PINS_LIMIT, state.INTENT_LIMIT, state.BASIS_LIMIT) == (16384, 1024, 65536)


@pytest.mark.parametrize(
    "pins",
    [
        GENUINE,
        {**GENUINE, "core": {"container": "trader-vps", "key": "3c" * 32}},
        {"sbgk": GENUINE["sbgk"]},
        {},
        {**GENUINE, "bench": {"container": "trader-workshop", "key": "0" * 64}},
        {**GENUINE, "bench": {"container": "trader-workshop", "key": "1a" * 32}},
        {**GENUINE, "sbgk": {"container": "trader-vps", "key": "1a" * 32}},
        {**GENUINE, "stranger": {"container": "trader-sbox", "key": "4d" * 32}},
    ],
)
def test_root_and_daemon_agree_on_genuine_complete_pins(pins: dict[str, object]) -> None:
    raw = canonical({"format": 1, "pins": pins, "seq": 0})
    try:
        peerauth.require_init_pins(peerauth.parse_held_pins(raw), peer_auth="uid")
    except peerauth.PeerAuthError:
        daemon = False
    else:
        daemon = True
    try:
        state.parse_init_pins(raw)
    except state.InitControlError:
        root = False
    else:
        root = True
    assert root == daemon
    assert root == (
        pins in (GENUINE, {**GENUINE, "core": {"container": "trader-vps", "key": "3c" * 32}})
    )


@pytest.mark.parametrize("raw", [PINS + b"\n", b"", PINS.replace(b'"seq":0', b'"seq":-1'), b"[]"])
def test_root_refuses_non_canonical_or_malformed_pins(raw: bytes) -> None:
    with pytest.raises(state.InitControlError):
        state.parse_init_pins(raw)


def test_root_reads_the_daemons_intent_codec_byte_for_byte() -> None:
    assert state.parse_init_intent(RAW_INTENT) == {
        "basis_sha256": INTENT.basis_sha256,
        "format": "trader.sbox-init-intent.v1",
        "pins_sha256": INTENT.pins_sha256,
        "state_id": INTENT.state_id,
    }
    root_written = state.canonical(
        {
            "format": "trader.sbox-init-intent.v1",
            "state_id": INTENT.state_id,
            "basis_sha256": INTENT.basis_sha256,
            "pins_sha256": INTENT.pins_sha256,
        }
    )
    assert root_written == RAW_INTENT


@pytest.mark.parametrize(
    "raw",
    [
        RAW_INTENT[:-1],
        RAW_INTENT.replace(INTENT.state_id.encode(), b"0" * 32),
        RAW_INTENT.replace(b"init-intent.v1", b"init-intent.v2"),
        RAW_INTENT + b"\n",
    ],
)
def test_root_refuses_an_intent_outside_the_closed_record(raw: bytes) -> None:
    with pytest.raises(state.InitControlError, match=r"^init intent refused$"):
        state.parse_init_intent(raw)


def _answer(**change: object) -> dict[str, object]:
    result = InitResult(
        state_id=INTENT.state_id,
        intent_sha256=INTENT_SHA,
        sbox_db_genesis_sha256="e" * 64,
        pins_sha256=INTENT.pins_sha256,
        vault_generation=4,
    )
    return {**encode_init_result(result), **change}


def test_root_accepts_exactly_the_daemons_bound_receipt() -> None:
    intent = state.parse_init_intent(RAW_INTENT)
    assert state.init_answer(_answer(), intent, INTENT_SHA) == _answer()


@pytest.mark.parametrize(
    "change",
    [
        {"result": "READY"},
        {"state_id": "f" * 32},
        {"intent_sha256": "a" * 64},
        {"pins_sha256": "a" * 64},
        {"sbox_db_genesis_sha256": "0" * 64},
        {"vault_generation": 0},
        {"vault_generation": True},
        {"slot": "confirmed"},
    ],
)
def test_root_refuses_any_other_receipt(change: dict[str, object]) -> None:
    intent = state.parse_init_intent(RAW_INTENT)
    with pytest.raises(state.InitControlError, match=r"^init answer refused$"):
        state.init_answer(_answer(**change), intent, INTENT_SHA)


@pytest.mark.parametrize(
    "raw",
    [b"", b"{}", canonical({"format": "trader.sbox-bootstrap-source.v2"}), b"x" * 65537],
)
def test_root_basis_must_be_the_source_census(raw: bytes) -> None:
    with pytest.raises(state.InitControlError, match=r"^init basis refused$"):
        state._basis_bytes(raw)
    assert state._basis_bytes(BASIS) == BASIS


def test_immutable_publication_writes_once_and_never_replaces(tmp_path: Path) -> None:
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        assert state._immutable(parent, "INIT_BASIS", BASIS) == BASIS
        info = (tmp_path / "INIT_BASIS").stat()
        assert (info.st_mode & 0o7777, info.st_nlink) == (0o400, 1)
        with pytest.raises((state.ImportControlError, OSError)):
            state._immutable(parent, "INIT_BASIS", BASIS + b" ")
        assert (tmp_path / "INIT_BASIS").read_bytes() == BASIS
    finally:
        os.close(parent)
    assert sorted(item.name for item in tmp_path.iterdir()) == ["INIT_BASIS"]


def test_init_and_metadata_need_actual_root_before_any_io() -> None:
    assert os.geteuid() != 0

    def forbidden() -> Mapping[str, object]:
        raise AssertionError("no role, mount or record IO before the operator check")

    with pytest.raises(state.InitControlError, match=r"^init operator refused$"):
        state.run_init(("init",), clock=sup.NativeClock(), live_role=forbidden, basis=BASIS)
    with pytest.raises(state.InitControlError, match=r"^init metadata operator refused$"):
        state.open_init_metadata()


# --- the IMAGE wrapper and init client -----------------------------------------------------------


def test_the_wrapper_matrix_adds_only_the_safebox_init_mode() -> None:
    assert image._WRAPPERS == {
        "--wrapper-vault": "vault",
        "--wrapper-ctl": "ctl",
        "--wrapper-safebox": "safebox",
    }


@pytest.mark.parametrize("arguments", [(), ("init", "--force"), ("restore",), ("INIT",)])
def test_safebox_wrapper_refuses_every_other_shape_before_any_kernel_io(
    monkeypatch: pytest.MonkeyPatch, arguments: tuple[str, ...]
) -> None:
    def forbidden(*_args: object) -> object:
        raise AssertionError("a refused safebox command has no effect path")

    monkeypatch.setattr(image, "load_kernel", forbidden)
    monkeypatch.setattr(image, "release_declared", forbidden)
    with pytest.raises(image.ImageError, match=r"^IMAGE safebox command refused$"):
        image._wrapper("safebox", arguments)


class _Hold(Exception):  # noqa: N818 -- Stand-in for the owners' fixed HOLD word exceptions.
    def __init__(self, word: str) -> None:
        super().__init__(word)
        self.word = word


def _modules(run_init: object, publish_pins: object) -> Callable[[Path, str], SimpleNamespace]:
    """Route DATA: the IMAGE loader by module name (no held bytes are executed here)."""
    table = {
        "_trader_sbox_state": SimpleNamespace(run_init=run_init),
        "_trader_adv12_keyowner": SimpleNamespace(KeyOwnerHold=_Hold),
        "_trader_adv12_pins": SimpleNamespace(PinsHold=_Hold, publish_pins=publish_pins),
    }
    return lambda _path, name: table[name]


def test_init_client_checks_the_live_role_then_authenticates_the_basis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Route DATA only; stubbed returns are not Root, role or init authority."""
    seen: list[object] = []
    api = SimpleNamespace(NativeClock=lambda: "clock", SupervisorError=RuntimeError)

    def live_role() -> Mapping[str, object]:
        seen.append("role")
        return {"role": "sbox"}

    def program() -> bytes:
        seen.append("program")
        return BASIS

    def run_init(
        arguments: Sequence[str], *, clock: object, live_role: object, basis: bytes
    ) -> int:
        del live_role
        seen.append(("run_init", tuple(arguments), clock, basis))
        return 0

    def publish_pins(kernel: object, *, state: object, keyowner: object) -> bytes:
        seen.append(("pins", kernel is api, type(state), type(keyowner)))
        return PINS

    monkeypatch.setattr(image, "load_kernel", lambda: api)
    monkeypatch.setattr(image, "_sbox_live_role", lambda _k: live_role)
    monkeypatch.setattr(image, "_sbox_program", program)
    monkeypatch.setattr(image, "_image_module", _modules(run_init, publish_pins))
    assert image._wrapper("safebox", ("init",)) == 0
    assert seen == [
        "role",
        "program",
        ("pins", True, SimpleNamespace, SimpleNamespace),  # step 0 before any init record
        ("run_init", ("init",), "clock", BASIS),
    ]


@pytest.mark.parametrize("word", ["MISSING_BENCH_IDENTITY", "FROZEN_KEY_CHANGED"])
def test_init_client_holds_before_any_init_record_without_genuine_pins(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], word: str
) -> None:
    def held(_kernel: object, **_kwargs: object) -> bytes:
        raise _Hold(word)

    def forbidden(*_args: object, **_kwargs: object) -> int:
        raise AssertionError("no INIT_BASIS/INIT_INTENT without published genuine pins")

    monkeypatch.setattr(
        image, "load_kernel", lambda: SimpleNamespace(NativeClock=object, SupervisorError=OSError)
    )
    monkeypatch.setattr(image, "_sbox_live_role", lambda _k: dict)
    monkeypatch.setattr(image, "_sbox_program", lambda: BASIS)
    monkeypatch.setattr(image, "_image_module", _modules(forbidden, held))
    with pytest.raises(image.ImageError, match=r"^IMAGE sbox init held$"):
        image._sbox_init(("init",))
    assert capsys.readouterr().err == "SBOX_INIT_PINS_" + word + "\n"


class _KernelRefused(Exception):  # noqa: N818 -- The kernel's own refusal type (DATA stand-in).
    """A kernel SupervisorError outside OSError/ValueError/RuntimeError."""


@pytest.mark.parametrize(
    "raised",
    [
        OSError(5, "native text"),
        ValueError("parser text"),
        RuntimeError("probe text"),
        _KernelRefused("kernel text"),
    ],
)
def test_init_client_maps_any_other_step_zero_failure_to_the_generic_hold(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], raised: Exception
) -> None:
    """Review R5: no HOLD word, no native text, no INIT_BASIS/INIT_INTENT after step 0 fails."""

    def failing(_kernel: object, **_kwargs: object) -> bytes:
        raise raised

    def forbidden(*_args: object, **_kwargs: object) -> int:
        raise AssertionError("no INIT_BASIS/INIT_INTENT after a failed step 0")

    monkeypatch.setattr(
        image,
        "load_kernel",
        lambda: SimpleNamespace(NativeClock=object, SupervisorError=_KernelRefused),
    )
    monkeypatch.setattr(image, "_sbox_live_role", lambda _k: dict)
    monkeypatch.setattr(image, "_sbox_program", lambda: BASIS)
    monkeypatch.setattr(image, "_image_module", _modules(forbidden, failing))
    with pytest.raises(image.ImageError, match=r"^IMAGE sbox init held$") as excinfo:
        image._sbox_init(("init",))
    assert excinfo.value.__cause__ is None
    assert excinfo.value.__suppress_context__  # raised from None: the native text never travels
    assert capsys.readouterr().err == ""  # a generic failure prints no owner word


def test_ordinary_sbox_start_holds_on_the_sbgk_word_before_taking_fd3(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Q8/Q11: a changed or missing-pinned sbgk key stops the start: no FD3, child or slot."""
    seen: list[str] = []

    def forbidden(*_args: object) -> object:
        raise AssertionError("no FD3 is taken after an sbgk HOLD")

    api = SimpleNamespace(
        SupervisorError=RuntimeError,
        sbox_mount_observation=lambda: True,
        take_root_key=forbidden,
    )
    monkeypatch.setattr(image, "load_kernel", lambda: api)

    def census() -> bytes:
        seen.append("census")
        return BASIS

    monkeypatch.setattr(image, "_sbox_program", census)

    def identity(kernel: object) -> str:
        assert kernel is api
        seen.append("identity")
        return "FROZEN_KEY_CHANGED"

    monkeypatch.setattr(image, "_sbgk_identity", identity)
    assert image._serve_sbox() == 78
    assert seen == ["census", "identity"]
    assert capsys.readouterr().err == "SBOX_SBGK_FROZEN_KEY_CHANGED\n"


def test_unmounted_sbox_start_never_runs_the_sbgk_owner(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """No key is ever created on the per-version root dir: unmounted means no owner effect."""
    assert os.geteuid() != 0  # the IMAGE runtime-directory step after it refuses here

    def forbidden(*_args: object) -> object:
        raise AssertionError("no sbgk owner effect (or FD3) without the observed /data/sb mount")

    api = SimpleNamespace(
        SupervisorError=RuntimeError,
        sbox_mount_observation=lambda: False,
        take_root_key=forbidden,
    )
    monkeypatch.setattr(image, "load_kernel", lambda: api)
    monkeypatch.setattr(image, "_sbox_program", lambda: BASIS)
    monkeypatch.setattr(image, "_sbgk_identity", forbidden)
    with pytest.raises((OSError, image.ImageError)):  # the next step: /run/sbox-local
        image._serve_sbox()
    assert "SBOX_UNRESTORED_MOUNT" in capsys.readouterr().err


def test_init_client_role_refusal_reaches_no_basis_or_custody(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refused() -> Mapping[str, object]:
        raise image.ImageError("IMAGE sbox import role unavailable")

    def forbidden(*_args: object) -> object:
        raise AssertionError("no IMAGE basis or Root custody without the live sbox role")

    monkeypatch.setattr(image, "load_kernel", SimpleNamespace)
    monkeypatch.setattr(image, "_sbox_live_role", lambda _k: refused)
    monkeypatch.setattr(image, "_sbox_program", forbidden)
    monkeypatch.setattr(image, "_image_module", forbidden)
    with pytest.raises(image.ImageError, match="role unavailable"):
        image._sbox_init(("init",))


def test_init_client_maps_custody_failure_to_a_fixed_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failed(*_args: object, **_kwargs: object) -> int:
        raise state.InitControlError("sbox init unconfirmed")

    monkeypatch.setattr(
        image, "load_kernel", lambda: SimpleNamespace(NativeClock=object, SupervisorError=OSError)
    )
    monkeypatch.setattr(image, "_sbox_live_role", lambda _k: dict)
    monkeypatch.setattr(image, "_sbox_program", lambda: BASIS)
    monkeypatch.setattr(image, "_image_module", _modules(failed, lambda *_a, **_k: PINS))
    with pytest.raises(image.ImageError, match=r"^IMAGE sbox init unconfirmed$"):
        image._sbox_init(("init",))


def test_ordinary_start_metadata_needs_the_mount_and_the_finalized_records(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    api = SimpleNamespace(SupervisorError=RuntimeError)

    def forbidden(*_args: object) -> object:
        raise AssertionError("no Root record IO without the observed /data/sb mount")

    monkeypatch.setattr(image, "_image_module", forbidden)
    assert image._sbox_metadata(api, mounted=False) is None
    monkeypatch.setattr(
        image, "_image_module", lambda _p, _n: SimpleNamespace(open_init_metadata=lambda: (7, 8, 9))
    )
    assert image._sbox_metadata(api, mounted=True) == (7, 8, 9)
    monkeypatch.setattr(
        image, "_image_module", lambda _p, _n: SimpleNamespace(open_init_metadata=lambda: None)
    )
    assert image._sbox_metadata(api, mounted=True) is None

    def refused() -> object:
        raise state.InitControlError("init metadata refused")

    monkeypatch.setattr(
        image, "_image_module", lambda _p, _n: SimpleNamespace(open_init_metadata=refused)
    )
    assert image._sbox_metadata(api, mounted=True) is None
    assert capsys.readouterr().err == "SBOX_INIT_METADATA_REFUSED\n"


# --- the uid1010 child's slots 4/5/6 beside the sole key FD3 ------------------------------------


def _held_files(tmp_path: Path) -> tuple[int, int, int]:
    fds = []
    for name, data in (("INIT_INTENT", RAW_INTENT), ("pins.json", PINS), ("INIT_BASIS", BASIS)):
        path = tmp_path / name
        path.write_bytes(data)
        path.chmod(0o400)
        fds.append(os.open(path, os.O_RDONLY | os.O_CLOEXEC))
    return fds[0], fds[1], fds[2]


@pytest.mark.parametrize(
    "metadata", [(), (5,), (5, 6), (5, 5, 6), (3, 5, 6), (5, 6, 7, 8), [5, 6, 7], (5, 6, "7")]
)
def test_malformed_metadata_is_refused_before_any_key_pipe(
    monkeypatch: pytest.MonkeyPatch, metadata: object
) -> None:
    keys = sup.KeyPayload(bytearray(b"public test data"))
    monkeypatch.setattr(os, "geteuid", lambda: 0)

    def forbidden(*_args: object, **_kwargs: object) -> None:
        pytest.fail("refused metadata must not create a key pipe or child")

    monkeypatch.setattr(sup.KeyPayload, "pipe", forbidden)
    monkeypatch.setattr(sup, "_fork_exec", forbidden)
    with pytest.raises(sup.SupervisorError, match=r"^sbox metadata descriptors refused$"):
        sup.run_sbox_bootstrap(keys, metadata)  # type: ignore[arg-type]  # Deliberate DATA.
    assert keys._closed
    assert not any(keys._payload)


def test_metadata_not_root_0400_is_refused_before_any_key_pipe(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    keys = sup.KeyPayload(bytearray(b"public test data"))
    held = _held_files(tmp_path)
    monkeypatch.setattr(os, "geteuid", lambda: 0)

    def forbidden(*_args: object, **_kwargs: object) -> None:
        pytest.fail("test-owned records are not Root's held metadata")

    monkeypatch.setattr(sup.KeyPayload, "pipe", forbidden)
    try:
        with pytest.raises(sup.SupervisorError, match=r"^sbox metadata descriptors refused$"):
            sup.run_sbox_bootstrap(keys, held)
        assert [os.pread(fd, 1, 0) for fd in held] == [b"{", b"{", b"{"]  # caller still owns
    finally:
        for fd in held:
            os.close(fd)


def test_validated_metadata_reaches_the_child_spawn_as_slots(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    keys = sup.KeyPayload(bytearray(b"public test data"))
    held = _held_files(tmp_path)
    seen: dict[str, object] = {}
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(sup, "_sbox_metadata", lambda metadata: metadata)  # DATA: not Root proof
    reader, writer = os.pipe()
    os.close(writer)

    def data_pipe(_owner: object, *, uid: int) -> int:
        assert uid == 1010  # DATA correlation only; not UID proof.
        return reader

    monkeypatch.setattr(sup.KeyPayload, "pipe", data_pipe)

    def spawn(*_args: object, **kwargs: object) -> None:
        seen.update(kwargs)
        raise OSError("public data fork stop")

    monkeypatch.setattr(sup, "_fork_exec", spawn)
    try:
        with pytest.raises(OSError, match="public data fork stop"):
            sup.run_sbox_bootstrap(keys, held)
        assert seen["metadata"] == held
    finally:
        for fd in held:
            os.close(fd)


def _collect(child: sup.Child) -> tuple[bytes, int]:
    output = bytearray()
    deadline = sup.NativeClock.mono_ns() + 5 * sup.NS
    try:
        while True:
            remaining = (deadline - sup.NativeClock.mono_ns()) / sup.NS
            assert remaining > 0, "synthetic child exceeded bounded deadline"
            ready, _, _ = select.select([child.log_fd], [], [], remaining)
            assert ready, "synthetic child failed to finish in bounded wait"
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


def test_real_child_sees_exactly_the_key_and_the_three_readonly_slots(tmp_path: Path) -> None:
    keys = sup.KeyPayload(bytearray(b"current=public\nnext=\n"))
    incoming = keys.pipe(uid=os.geteuid())
    held = _held_files(tmp_path)
    program = """
import fcntl, json, os
rows = {}
for name in sorted(os.listdir('/proc/self/fd'), key=int):
    fd = int(name)
    if fd > 2:
        try:
            info = os.fstat(fd)
        except OSError:
            continue
        mode = fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE
        rows[fd] = [os.readlink(f'/proc/self/fd/{fd}'), mode]
print(json.dumps(rows))
"""
    env = sup.ServiceSpec("sshd", (sys.executable,), tmp_path).environment()
    try:
        child = sup._fork_exec(
            (sys.executable, "-I", "-c", program), tmp_path, env, incoming, metadata=held
        )
    finally:
        os.close(incoming)
        keys.close()
    try:
        output, code = _collect(child)
    finally:
        for fd in held:
            os.close(fd)
    assert code == 0
    rows = {int(fd): row for fd, row in json.loads(output).items()}
    assert sorted(rows) == [3, 4, 5, 6]
    assert rows[4] == [str((tmp_path / "INIT_INTENT").resolve()), os.O_RDONLY]
    assert rows[5] == [str((tmp_path / "pins.json").resolve()), os.O_RDONLY]
    assert rows[6] == [str((tmp_path / "INIT_BASIS").resolve()), os.O_RDONLY]


def test_real_child_without_metadata_keeps_no_slot(tmp_path: Path) -> None:
    program = (
        "import os, json\nprint(json.dumps(sorted(int(n) for n in os.listdir('/proc/self/fd'))))\n"
    )
    env = sup.ServiceSpec("sshd", (sys.executable,), tmp_path).environment()
    child = sup._fork_exec((sys.executable, "-I", "-c", program), tmp_path, env, None)
    output, code = _collect(child)
    assert code == 0
    assert [fd for fd in json.loads(output) if fd > 2] in ([], [3])  # 3: listdir's own handle


def test_metadata_with_a_readiness_pipe_or_wrong_count_is_refused(tmp_path: Path) -> None:
    env = sup.ServiceSpec("sshd", (sys.executable,), tmp_path).environment()
    held = _held_files(tmp_path)
    try:
        with pytest.raises(sup.SupervisorError, match=r"^sbox metadata descriptors refused$"):
            sup._fork_exec(
                (sys.executable,), tmp_path, env, None, ready_fd=sup.HELPER_READY_FD, metadata=held
            )
        with pytest.raises(sup.SupervisorError, match=r"^sbox metadata descriptors refused$"):
            sup._fork_exec((sys.executable,), tmp_path, env, None, metadata=held[:2])
    finally:
        for fd in held:
            os.close(fd)


# --- --health-sbox: the original live sbox role guard, then the actual status reader -----------


def test_health_sbox_refuses_without_a_live_sbox_role(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: list[object] = []
    api = SimpleNamespace()
    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "load_kernel", lambda: api)

    def refused(kernel: object, role: str) -> None:
        seen.append((kernel, role))
        raise image.ImageError("IMAGE role unavailable")

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("no status reader without the live sbox role")

    monkeypatch.setattr(image, "_require_live_role", refused)
    monkeypatch.setattr(image, "_regular", forbidden)
    monkeypatch.setattr(os, "execve", forbidden)
    assert image.main(("--health-sbox",)) == 78
    assert seen == [(api, "sbox")]
    assert capsys.readouterr().err == "IMAGE operation refused\n"


def test_health_sbox_execs_the_actual_reader_after_the_live_role(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[object] = []
    api = SimpleNamespace()
    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "load_kernel", lambda: api)
    monkeypatch.setattr(image, "_require_live_role", lambda _k, role: seen.append(("role", role)))

    def regular(path: object, uid: int, mode: int, *, read: bool) -> bytes:
        seen.append(("regular", path, uid, mode, read))
        return b""

    def execve(path: object, argv: object, env: object) -> None:
        seen.append(("execve", path, argv, env))
        raise SystemExit(0)  # stands in for the process replacement

    monkeypatch.setattr(image, "_regular", regular)
    monkeypatch.setattr(os, "execve", execve)
    with pytest.raises(SystemExit):
        image.main(("--health-sbox",))
    reader = image.SBOX_HEALTH
    assert seen == [
        ("role", "sbox"),
        ("regular", reader, 0, 0o755, False),
        ("execve", reader, (str(reader),), image._ENV),
    ]
    assert str(reader) == "/usr/local/bin/trader-sbox-health"


def test_vps_health_keeps_its_own_role_and_liveness(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[object] = []
    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "load_kernel", SimpleNamespace)
    monkeypatch.setattr(image, "_require_live_role", lambda _k, role: seen.append(role))

    def liveness(_kernel: object) -> tuple[int, int]:
        seen.append("liveness")
        return 1, 2

    monkeypatch.setattr(image, "liveness", liveness)

    def forbidden(*_args: object) -> None:
        raise AssertionError("vps health never runs the SafeBox reader")

    monkeypatch.setattr(image, "_sbox_health", forbidden)
    assert image.main(("--health",)) == 0
    assert seen == ["vps", "liveness"]


def test_safebox_init_root_pins_its_subject_constants() -> None:
    assert sup.NS == 1000000000
    assert Path("/usr/local/bin/trader-sbox-health") == image.SBOX_HEALTH
