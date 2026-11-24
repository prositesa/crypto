# IMAGE standalone deploy namespace.
# ruff: noqa: INP001
"""SI8 Root pairing client: real socket DATA and explicitly modeled CLI routes.

Socket tests exercise actual local framing and descriptor disposal. CLI route DATA is
not actual Root, role, PID-namespace, daemon or state-mount admission. Existing native
identity controls and the governed composed Root/daemon transaction remain required.
No real device, pre-pair token, cookie, vault key or production socket is used here.
"""

from __future__ import annotations

import array
import io
import json
import os
import select
import socket
import sys
import threading
from contextlib import contextmanager, suppress
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from deploy.router import safebox_state as state
from deploy.router import supervisor as sup
from deploy.router import supervisor_image as image
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping, Sequence


DISPLAY = "ABC-DEF"
REFERENCE = "prq_" + "1a" * 8
SOURCE = "10.77.0.2"
DEVICE = "public client fixture"
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _row(**change: object) -> dict[str, object]:
    return {
        "display_id": DISPLAY,
        "source": SOURCE,
        "device": DEVICE,
        "age_s": 17,
        "expected_ref": REFERENCE,
        **change,
    }


def _raw_reply(body: bytes) -> bytes:
    return len(body).to_bytes(4, "big") + body


def _reply(payload: object, *, verb: str = "pair.list", **change: object) -> bytes:
    body = json.dumps(
        {"v": 1, "verb": verb, "payload": payload, **change},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("ascii")
    return _raw_reply(body)


@contextmanager
def _peer(
    reply: bytes,
    *,
    descriptor: int | None = None,
    end_write: bool = False,
) -> Iterator[tuple[socket.socket, list[dict[str, object]], list[object]]]:
    """One persistent native socket peer; captured requests are DATA, never admission."""
    client, server = socket.socketpair()
    release = threading.Event()
    received: list[dict[str, object]] = []
    controls: list[object] = []
    errors: list[BaseException] = []

    def exact(size: int) -> bytes:
        data = bytearray()
        while len(data) < size:
            part, ancillary, flags, _address = server.recvmsg(
                size - len(data), socket.CMSG_SPACE(8 * array.array("i").itemsize)
            )
            controls.extend(ancillary)
            for level, kind, raw in ancillary:
                if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                    rights = array.array("i")
                    rights.frombytes(raw[: len(raw) - len(raw) % rights.itemsize])
                    for received_fd in rights:
                        os.close(received_fd)
            assert not flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC)
            assert part, "client request ended before its declared frame"
            data.extend(part)
        return bytes(data)

    def serve() -> None:
        try:
            server.settimeout(WAIT_S)
            size = int.from_bytes(exact(4), "big")
            assert 0 < size <= state.FRAME_LIMIT
            value = json.loads(exact(size))
            assert type(value) is dict
            received.append(value)
            if descriptor is None:
                server.sendall(reply)
            else:
                server.sendmsg(
                    [reply],
                    [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [descriptor]))],
                )
            if end_write:
                server.shutdown(socket.SHUT_WR)
            # No EOF until the caller has actually returned or raised.
            assert release.wait(WAIT_S), "client never released its owned peer"
        except BaseException as error:  # noqa: BLE001 -- Original thread errors re-raised by the owner.
            errors.append(error)
            with suppress(OSError):
                server.shutdown(socket.SHUT_RDWR)

    thread = threading.Thread(target=serve, name="pair-client-DATA-peer")
    thread.start()
    try:
        with client:
            yield client, received, controls
    finally:
        release.set()
        client.close()
        thread.join(WAIT_S)
        server.close()
        assert not thread.is_alive(), "test-owned peer did not retire"
        assert not errors, errors


@pytest.mark.parametrize("verb", ["pair.list", "pair.approve", "pair.reject"])
def test_pair_exchange_uses_one_plain_frame_without_waiting_for_server_eof(verb: str) -> None:
    """A persistent server stays open until the original exchange has returned."""
    sent = {} if verb == "pair.list" else {"display_id": DISPLAY, "expected_ref": REFERENCE}
    payload: dict[str, object] = {"pending": []} if verb == "pair.list" else {"refused": "UNKNOWN"}
    with _peer(_reply(payload, verb=verb)) as (client, received, ancillary):
        assert state._pair_exchange(client, sent, sup.NativeClock(), verb) == payload
        assert received == [{"v": 1, "verb": verb, "payload": sent}]
        assert ancillary == []
        assert client.fileno() >= 0  # Closing the caller-owned socket is the caller's duty.


@pytest.mark.parametrize("raw", [b"", b"\0", b"\0\0\0", b"\0\0\0\x05{}"])
def test_pair_exchange_refuses_actual_incomplete_prefix_or_body(raw: bytes) -> None:
    with _peer(raw, end_write=True) as (client, received, ancillary):
        with pytest.raises((state.PairControlError, state.ImportControlError)):
            state._pair_exchange(client, {}, sup.NativeClock(), "pair.list")
        assert len(received) == 1
        assert ancillary == []


@pytest.mark.parametrize("size", [0, 65537, 2**32 - 1])
def test_pair_exchange_refuses_declared_oversize_before_reading_body(size: int) -> None:
    with (
        _peer(size.to_bytes(4, "big")) as (client, _received, _ancillary),
        pytest.raises(state.PairControlError),
    ):
        state._pair_exchange(client, {}, sup.NativeClock(), "pair.list")


@pytest.mark.parametrize(
    "raw",
    [
        _reply({}, verb="pair.approve"),
        _reply({}, v=True),
        _reply({}, v=1.0),
        _reply([], verb="pair.list"),
        _reply({}, extra="SYNTHETIC_PRIVATE_FIELD"),
        _raw_reply(b'{"v":1,"v":1,"verb":"pair.list","payload":{}}'),
        _raw_reply(b'{"v":1,"verb":"pair.list","payload":{"pending":[],"pending":[]}}'),
    ],
)
def test_pair_exchange_refuses_uncorrelated_or_nonclosed_reply(raw: bytes) -> None:
    with _peer(raw, end_write=True) as (client, _received, _ancillary):
        with pytest.raises((state.PairControlError, state.ImportControlError)) as failure:
            state._pair_exchange(client, {}, sup.NativeClock(), "pair.list")
        assert "SYNTHETIC_PRIVATE_FIELD" not in str(failure.value)


def test_pair_exchange_closes_unsolicited_received_fd_and_keeps_original(
    tmp_path: Path,
) -> None:
    sentinel = tmp_path / "public-data"
    sentinel.write_bytes(b"not credentials")
    descriptor = os.open(sentinel, os.O_RDONLY | os.O_CLOEXEC)
    try:
        with _peer(_reply({"pending": []}), descriptor=descriptor) as (
            client,
            _received,
            ancillary,
        ):
            before = set(Path("/proc/self/fd").iterdir())
            with pytest.raises((state.PairControlError, state.ImportControlError)):
                state._pair_exchange(client, {}, sup.NativeClock(), "pair.list")
            assert os.pread(descriptor, 15, 0) == b"not credentials"
            assert set(Path("/proc/self/fd").iterdir()) == before
            assert ancillary == []  # The client never sent metadata or rights.
    finally:
        os.close(descriptor)


@pytest.mark.parametrize("verb", ["init", "vault.import_legacy", "pair.start", "pair.finish"])
def test_pair_exchange_refuses_other_verbs_before_sending_any_byte(verb: str) -> None:
    client, server = socket.socketpair()
    with client, server:
        with pytest.raises(state.PairControlError):
            state._pair_exchange(client, {}, sup.NativeClock(), verb)
        assert select.select([server], [], [], 0)[0] == []


def test_pair_rows_accepts_the_three_original_public_previews_and_internal_refs() -> None:
    rows = [
        _row(),
        _row(display_id="GHJ-KLM", expected_ref="prq_" + "2b" * 8),
        _row(display_id="NPQ-RST", expected_ref="prq_" + "3c" * 8, source="192.168.0.100"),
    ]
    assert state._pair_rows({"pending": rows}) == tuple(rows)
    assert state._pair_rows({"pending": []}) == ()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {
            "pending": (),
        },
        {"pending": [], "pre": "SYNTHETIC_PRIVATE_FIELD"},
        {"pending": [_row()] * 4},
        {"pending": [None]},
        {"pending": [_row(display_id="ABC-0IF")]},
        {"pending": [_row(display_id="ABCDEF")]},
        {"pending": [_row(source="127.0.0.1")]},
        {"pending": [_row(device="")]},
        {"pending": [_row(device="x" * 41)]},
        {"pending": [_row(device="line\nbreak")]},
        {"pending": [_row(device="\x1b[2J")]},
        {"pending": [_row(age_s=True)]},
        {"pending": [_row(age_s=-1)]},
        {"pending": [_row(age_s="1")]},
        {"pending": [_row(expected_ref="prq_" + "ab" * 16)]},
        {"pending": [_row(expected_ref="prq_" + "AB" * 8)]},
        {"pending": [_row(expected_ref="SYNTHETIC_PRIVATE_FIELD")]},
        {"pending": [_row(extra="SYNTHETIC_PRIVATE_FIELD")]},
        {"pending": [{k: v for k, v in _row().items() if k != "expected_ref"}]},
        {"pending": [_row(), _row(expected_ref="prq_" + "2b" * 8)]},
        {"pending": [_row(), _row(display_id="GHJ-KLM")]},
    ],
)
def test_pair_rows_refuses_one_malformed_or_ambiguous_preview_without_echo(
    payload: dict[str, object],
) -> None:
    with pytest.raises(state.PairControlError) as failure:
        state._pair_rows(payload)
    assert "SYNTHETIC_PRIVATE_FIELD" not in str(failure.value)


@pytest.mark.parametrize(
    ("verb", "decision"), [("pair.approve", "APPROVED"), ("pair.reject", "REJECTED")]
)
def test_pair_decision_requires_the_original_public_preview(verb: str, decision: str) -> None:
    payload = {"decision": decision, "display_id": DISPLAY, "source": SOURCE, "device": DEVICE}
    assert state._pair_decision(payload, verb, _row()) == payload
    assert REFERENCE not in json.dumps(payload)


@pytest.mark.parametrize("word", ["UNKNOWN", "ARGS"])
def test_pair_decision_keeps_original_fixed_refusal_as_unconfirmed_data(word: str) -> None:
    assert state._pair_decision({"refused": word}, "pair.approve", _row()) == {"refused": word}


@pytest.mark.parametrize(
    "change",
    [
        {"decision": "REJECTED"},
        {"decision": True},
        {"display_id": "GHJ-KLM"},
        {"source": "192.168.0.100"},
        {"device": "different public fixture"},
        {"expected_ref": REFERENCE},
        {"cookie": "SYNTHETIC_PRIVATE_FIELD"},
    ],
)
def test_pair_decision_refuses_unrelated_or_extra_reply_fields(
    change: Mapping[str, object],
) -> None:
    payload = {
        "decision": "APPROVED",
        "display_id": DISPLAY,
        "source": SOURCE,
        "device": DEVICE,
        **change,
    }
    with pytest.raises(state.PairControlError) as failure:
        state._pair_decision(payload, "pair.approve", _row())
    assert "SYNTHETIC_PRIVATE_FIELD" not in str(failure.value)


@pytest.mark.parametrize(
    "arguments",
    [
        ("pair",),
        ("pair", "approve"),
        ("pair", "reject"),
        ("pair", "list", DISPLAY),
        ("pair", "list", "--json"),
        ("pair", "approve", DISPLAY, "extra"),
        ("pair", "approve", "ABC-0IF"),
        ("pair", "approve", "ABC-DEF\n"),
        ("pair", "approve", "../../x"),
        ("pair", "init"),
        ("pair", "remove", DISPLAY),
        ("PAIR", "list"),
    ],
)
def test_closed_pair_cli_refuses_before_kernel_or_role_lookup(
    monkeypatch: pytest.MonkeyPatch, arguments: tuple[str, ...]
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("malformed pair CLI reached a Kernel/role effect path")

    monkeypatch.setattr(image, "load_kernel", forbidden)
    monkeypatch.setattr(image, "release_declared", forbidden)
    word = "pair arguments refused" if arguments[0] == "pair" else "safebox command refused"
    with pytest.raises(image.ImageError, match="^IMAGE " + word + "$"):
        image._wrapper("safebox", arguments)


def test_pair_client_needs_actual_root_before_role_or_socket_io() -> None:
    assert os.getresuid() != (0, 0, 0)

    def forbidden() -> Mapping[str, object]:
        raise AssertionError("an unprivileged process reached role/socket IO")

    with pytest.raises(state.PairControlError):
        state.run_pair(("pair", "list"), clock=sup.NativeClock(), live_role=forbidden, basis=b"{}")


def test_image_pair_route_passes_original_clock_role_and_source_basis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """IMAGE route DATA only; no actual Kernel/Root/source admission is substituted as proof."""
    seen: list[object] = []
    kernel = SimpleNamespace(NativeClock=sup.NativeClock)

    def role() -> Mapping[str, object]:
        seen.append("role")
        return {"role": "sbox"}

    def program() -> bytes:
        seen.append("basis")
        return _basis()

    def run_pair(
        arguments: Sequence[str],
        *,
        clock: state.Clock,
        live_role: Callable[[], Mapping[str, object]],
        basis: bytes,
    ) -> int:
        assert type(clock) is sup.NativeClock
        assert live_role is role
        assert basis == _basis()
        seen.append(("pair-client", tuple(arguments)))
        return 78

    def module(_path: Path, name: str) -> SimpleNamespace:
        assert name == "_trader_sbox_state"
        seen.append("module")
        return SimpleNamespace(run_pair=run_pair)

    monkeypatch.setattr(image, "load_kernel", lambda: kernel)
    monkeypatch.setattr(image, "_sbox_live_role", lambda _kernel: role)
    monkeypatch.setattr(image, "_sbox_program", program)
    monkeypatch.setattr(image, "_image_module", module)
    assert image._wrapper("safebox", ("pair", "approve", DISPLAY)) == 78
    assert seen == ["role", "basis", "module", ("pair-client", ("pair", "approve", DISPLAY))]


def test_image_pair_client_failure_never_echoes_private_exception(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def failed(*_args: object, **_kwargs: object) -> int:
        raise ValueError("SYNTHETIC_PRIVATE_FIELD " + REFERENCE)

    monkeypatch.setattr(image, "load_kernel", lambda: SimpleNamespace(NativeClock=sup.NativeClock))
    monkeypatch.setattr(image, "_sbox_live_role", lambda _kernel: dict)
    monkeypatch.setattr(image, "_sbox_program", _basis)
    monkeypatch.setattr(
        image, "_image_module", lambda _path, _name: SimpleNamespace(run_pair=failed)
    )
    with pytest.raises(image.ImageError, match=r"^IMAGE pair result unconfirmed$") as failure:
        image._wrapper("safebox", ("pair", "list"))
    assert failure.value.__suppress_context__
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == ""
    assert REFERENCE not in str(failure.value)


class _Prompt:
    """Modeled terminal input; refuses a prompt while the list connection is open."""

    def __init__(self, answer: str, closed: threading.Event, before: Callable[[], None]) -> None:
        self._stream = io.StringIO(answer)
        self._closed = closed
        self._before = before

    def readline(self, size: int = -1) -> str:
        assert self._closed.wait(WAIT_S), "list connection was retained across the prompt"
        self._before()
        return self._stream.readline(size)


@contextmanager
def _route_data(  # noqa: C901, PLR0915 -- One test-owned socket/thread lifecycle and explicit MODEL identity boundary.
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    answer: str = "y\n",
    damage: str = "none",
    result: str = "normal",
) -> Iterator[tuple[list[dict[str, object]], Callable[[], Mapping[str, object]]]]:
    """Real local IPC with MODEL identity snapshots, never actual Root/daemon admission.

    Only the identity boundary uses DATA substitutions. Original run_pair/_pair_call,
    framing, owner rechecks, prompt and conditional decision are executed unchanged.
    Server acceptance below models a commit; no SQLite/durable pairing proof is claimed.
    """
    path = tmp_path / "pair.sock"
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(str(path))
    listener.listen()
    stop = threading.Event()
    list_closed = threading.Event()
    seen: list[dict[str, object]] = []
    errors: list[BaseException] = []
    identity = {"role": "sbox", "generation": 1}
    root = {"namespace": [10, 20], "generation": 1}
    peer = {"namespace": [10, 20], "generation": 1}
    mount = ["MODEL_MOUNT"]

    def live_role() -> Mapping[str, object]:
        return dict(identity)

    def before_answer() -> None:
        if damage == "role":
            identity["generation"] = 2
        elif damage == "peer":
            peer["generation"] = 2
        elif damage == "root":
            root["generation"] = 2
        elif damage == "mount":
            mount.append("MODEL_CHANGED_MOUNT")
        else:
            assert damage == "none"

    def receive(channel: socket.socket) -> dict[str, object] | None:
        prefix = bytearray()
        while len(prefix) < 4:
            data = channel.recv(4 - len(prefix))
            if not data and not prefix:
                return None  # Rejected daemon before sending a decision frame.
            assert data, "partial client prefix"
            prefix.extend(data)
        size = int.from_bytes(prefix, "big")
        assert 0 < size <= state.FRAME_LIMIT
        body = bytearray()
        while len(body) < size:
            data = channel.recv(size - len(body))
            assert data, "partial client body"
            body.extend(data)
        parsed = json.loads(body)
        assert type(parsed) is dict
        return parsed

    def serve() -> None:
        try:
            while not stop.is_set():
                if not select.select([listener], [], [], 0.05)[0]:
                    continue
                channel, _address = listener.accept()
                with channel:
                    channel.settimeout(WAIT_S)
                    received = receive(channel)
                    if received is None:
                        continue
                    seen.append(received)
                    verb = received["verb"]
                    if verb == "pair.list":
                        channel.sendall(_reply({"pending": [_row()]}))
                        assert channel.recv(1) == b"", (
                            "client sent another frame on list connection"
                        )
                        list_closed.set()
                        continue
                    assert verb in {"pair.approve", "pair.reject"}
                    assert received["payload"] == {
                        "display_id": DISPLAY,
                        "expected_ref": REFERENCE,
                    }
                    if result == "lost-reply":
                        continue  # MODEL committed decision, original reply observer lost.
                    if result == "peer-after-decision":
                        peer["generation"] = 2
                    if result == "refused":
                        payload = {"refused": "UNKNOWN"}
                    else:
                        payload = {
                            "decision": "APPROVED" if verb == "pair.approve" else "REJECTED",
                            "display_id": DISPLAY,
                            "source": SOURCE,
                            "device": DEVICE,
                        }
                    channel.sendall(_reply(payload, verb=verb))
        except BaseException as error:  # noqa: BLE001 -- Re-raised by the test's owning thread.
            errors.append(error)

    # Explicit MODEL-only admission. These are not actual Root/process observations.
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    monkeypatch.setattr(os, "getresgid", lambda: (0, 0, 0))
    monkeypatch.setattr(state, "_stamp", lambda _pid, _uid: dict(root))
    monkeypatch.setattr(state, "_state_mount", lambda: list(mount))
    monkeypatch.setattr(state, "_peer", lambda _channel, _role: dict(peer))
    monkeypatch.setattr(state, "ADDRESS", str(path))
    monkeypatch.setattr(sys, "stdin", _Prompt(answer, list_closed, before_answer))
    thread = threading.Thread(target=serve, name="pair-client-MODEL-route")
    thread.start()
    try:
        yield seen, live_role
    finally:
        stop.set()
        thread.join(WAIT_S)
        listener.close()
        assert not thread.is_alive(), "test-owned pairing route did not retire"
        assert not errors, errors


def _basis() -> bytes:
    """Codec-valid source-census DATA, not actual IMAGE/source custody proof."""
    return state.canonical(
        {
            "format": "trader.sbox-bootstrap-source.v1",
            "files": {},
            "source_files": 0,
            "source_bytes": 0,
        }
    )


def test_pair_list_prints_only_public_fields_over_the_original_client_flow(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with _route_data(monkeypatch, tmp_path) as (seen, live_role):
        assert (
            state.run_pair(
                ("pair", "list"), clock=sup.NativeClock(), live_role=live_role, basis=_basis()
            )
            == 0
        )
    output = capsys.readouterr()
    assert json.loads(output.out) == {
        "pending": [{k: v for k, v in _row().items() if k != "expected_ref"}]
    }
    assert len(seen) == 1
    assert REFERENCE not in output.out + output.err
    assert "expected_ref" not in output.out + output.err
    assert output.err == ""


@pytest.mark.parametrize("verb", ["approve", "reject"])
def test_confirmed_model_route_sends_only_the_exact_preview_ref_after_list_close(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    verb: str,
) -> None:
    with _route_data(monkeypatch, tmp_path) as (seen, live_role):
        assert (
            state.run_pair(
                ("pair", verb, DISPLAY),
                clock=sup.NativeClock(),
                live_role=live_role,
                basis=_basis(),
            )
            == 0
        )
    output = capsys.readouterr()
    assert [message["verb"] for message in seen] == ["pair.list", "pair." + verb]
    assert REFERENCE not in output.out + output.err
    assert "expected_ref" not in output.out + output.err
    assert SOURCE in output.out
    assert DEVICE in output.out
    assert "APPROVED" in output.out if verb == "approve" else "REJECTED" in output.out
    assert output.err == ""


@pytest.mark.parametrize("answer", ["n\n", "N\n", "", "yes\n", "y EXTRA\n"])
def test_negative_or_eof_prompt_never_sends_a_decision(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    answer: str,
) -> None:
    with _route_data(monkeypatch, tmp_path, answer=answer) as (seen, live_role):
        assert (
            state.run_pair(
                ("pair", "approve", DISPLAY),
                clock=sup.NativeClock(),
                live_role=live_role,
                basis=_basis(),
            )
            != 0
        )
    output = capsys.readouterr()
    assert [message["verb"] for message in seen] == ["pair.list"]
    assert "CANCELLED" in output.out
    assert "APPROVED" not in output.out
    assert REFERENCE not in output.out + output.err


@pytest.mark.parametrize("damage", ["role", "peer", "root", "mount"])
def test_changed_modeled_owner_after_prompt_refuses_before_decision_bytes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    damage: str,
) -> None:
    with _route_data(monkeypatch, tmp_path, damage=damage) as (seen, live_role):
        assert (
            state.run_pair(
                ("pair", "approve", DISPLAY),
                clock=sup.NativeClock(),
                live_role=live_role,
                basis=_basis(),
            )
            != 0
        )
    output = capsys.readouterr()
    assert [message["verb"] for message in seen] == ["pair.list"]
    assert output.err == "PAIR_RESULT_UNCONFIRMED\n"
    assert "APPROVED" not in output.out
    assert REFERENCE not in output.out + output.err


@pytest.mark.parametrize("result", ["lost-reply", "peer-after-decision", "refused"])
def test_model_decision_may_have_happened_but_lost_confirmation_is_never_retried(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    result: str,
) -> None:
    with _route_data(monkeypatch, tmp_path, result=result) as (seen, live_role):
        assert (
            state.run_pair(
                ("pair", "approve", DISPLAY),
                clock=sup.NativeClock(),
                live_role=live_role,
                basis=_basis(),
            )
            != 0
        )
    output = capsys.readouterr()
    assert [message["verb"] for message in seen] == ["pair.list", "pair.approve"]
    expected = "PAIR_REQUEST_UNAVAILABLE\n" if result == "refused" else "PAIR_RESULT_UNCONFIRMED\n"
    assert output.err == expected
    assert "APPROVED" not in output.out
    assert REFERENCE not in output.out + output.err


def test_safebox_pair_client_pins_its_subject_constants() -> None:
    assert state.FRAME_LIMIT == 65536
