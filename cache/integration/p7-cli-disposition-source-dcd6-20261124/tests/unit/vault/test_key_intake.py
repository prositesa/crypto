"""Real POSIX pipe lifetime, bounded refusal and exact documented intake/registration controls."""

import ast
import base64
import binascii
import dataclasses
import errno
import hashlib
import io
import logging
import os
import pickle
import socket
from collections.abc import Iterable
from pathlib import Path
from typing import cast
from urllib.parse import quote

import pytest

from trader.admin.vault import vaultkey
from trader.admin.vault.scrub import Emitter, Masker
from trader.admin.vault.vaultkey import (
    MAX_KEY_INTAKE_BYTES,
    IntakeProblem,
    KeyIntake,
    VaultKey,
    VaultKeyWipedError,
    read_key_intake,
)

_CURRENT = bytes(range(32))
_NEXT = bytes(reversed(range(32)))


FRAGMENT_CHARS = 10


def renderings(value: bytes | str) -> set[str]:
    """The textual forms of ``value`` that a careless message could contain."""
    raw = value.encode("utf-8") if isinstance(value, str) else value
    forms = {
        base64.b64encode(raw).decode("ascii"),
        base64.urlsafe_b64encode(raw).decode("ascii"),
        binascii.hexlify(raw).decode("ascii"),
        binascii.hexlify(raw).decode("ascii").upper(),
    }
    forms |= {form.rstrip("=") for form in forms}
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return forms
    return forms | {text, quote(text, safe="")}


def leaked_fragments(output: str, values: Iterable[bytes | str]) -> list[str]:
    """Every rendering of a value (or a 10-character fragment of one) found in ``output``."""
    found: list[str] = []
    for value in values:
        for form in renderings(value):
            if len(form) <= FRAGMENT_CHARS:
                if form in output:
                    found.append(form)
                continue
            windows = (form[i : i + FRAGMENT_CHARS] for i in range(len(form) - FRAGMENT_CHARS + 1))
            found.extend(window for window in windows if window in output)
    return found


def _text(raw: bytes) -> str:
    value = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    checksum = hashlib.sha256(b"trader-vault/1/check" + raw).digest()[:4]
    check = base64.urlsafe_b64encode(checksum).decode("ascii").rstrip("=")
    return f"tvk1.{value}.{check}"


def _payload(current: str | None = None, next_key: str | None = None) -> bytes:
    return f"current={current or ''}\nnext={next_key or ''}\n".encode("ascii")


def _pipe(payload: bytes) -> int:
    read_fd, write_fd = os.pipe()
    try:
        assert os.write(write_fd, payload) == len(payload)
    except BaseException:
        os.close(read_fd)
        raise
    finally:
        os.close(write_fd)
    return read_fd


def _closed(fd: int) -> None:
    with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]") as caught:
        os.fstat(fd)
    assert caught.value.errno == errno.EBADF


def _wipe(intake: KeyIntake) -> None:
    for key in (intake.current, intake.next):
        if key is not None:
            key.wipe()


@pytest.mark.parametrize("current", [None, _text(_CURRENT)])
@pytest.mark.parametrize("next_key", [None, _text(_NEXT)])
def test_real_pipe_accepts_documented_optional_current_and_next(
    current: str | None,
    next_key: str | None,
) -> None:
    fd = _pipe(_payload(current, next_key))
    intake = read_key_intake(fd)
    _closed(fd)
    try:
        if current is None and next_key is None:
            assert intake.problems == (IntakeProblem.KEY_MISSING,)
        else:
            assert intake.problems == ()
        if current is not None:
            assert intake.current is not None
            with intake.current.view() as raw:
                assert raw == _CURRENT
        else:
            assert intake.current is None
        if next_key is not None:
            assert intake.next is not None
            with intake.next.view() as raw:
                assert raw == _NEXT
        else:
            assert intake.next is None
    finally:
        _wipe(intake)


def test_regular_fd_is_refused_and_closed_without_reading(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "synthetic-input"
    path.write_bytes(_payload(_text(_CURRENT)))
    fd = os.open(path, os.O_RDONLY)

    def forbidden_read(_fd: int, _size: int) -> bytes:
        raise AssertionError("regular descriptor must not be read")

    with monkeypatch.context() as patch:
        patch.setattr(os, "read", forbidden_read)
        intake = read_key_intake(fd)
    _closed(fd)
    assert intake == KeyIntake(None, None, (IntakeProblem.FD_NOT_FIFO,))


def test_socket_fd_is_refused_and_closed() -> None:
    first, second = socket.socketpair()
    with second:
        fd = first.detach()
        intake = read_key_intake(fd)
    _closed(fd)
    assert intake.problems == (IntakeProblem.FD_NOT_FIFO,)


def test_already_closed_fd_and_negative_fd_give_key_missing() -> None:
    fd = _pipe(b"")
    os.close(fd)
    for bad in (fd, -1):
        intake = read_key_intake(bad)
        assert intake == KeyIntake(None, None, (IntakeProblem.KEY_MISSING,))
        assert intake.problems[0].value == "KEY_MISSING"


@pytest.mark.parametrize("bad", [None, False, True, 1.5, "not a descriptor"])
def test_noninteger_inputs_are_not_coerced_or_echoed(bad: object) -> None:
    intake = read_key_intake(cast("int", bad))
    assert intake == KeyIntake(None, None, (IntakeProblem.KEY_MISSING,))


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"current=\nnext=\n",
        b"current=\n",
        b"next=\ncurrent=\n",
        b"current=\nnext=\n\n",
        b"current=\nnext=",
        b"current=\nnext=\nunknown=\n",
        b"current=\ncurrent=\n",
        b" current=\nnext=\n",
        b"current=\r\nnext=\r\n",
        b"current=\xff\nnext=\n",
        b"\xef\xbb\xbfcurrent=\nnext=\n",
        b"current=\x00\nnext=\n",
        _payload("wrong-shape", _text(_NEXT)),
        _payload(_text(_CURRENT), "wrong-shape"),
    ],
)
def test_bad_content_returns_closed_problems_with_no_partial_keys(payload: bytes) -> None:
    fd = _pipe(payload)
    intake = read_key_intake(fd)
    _closed(fd)
    assert intake.current is intake.next is None
    assert intake.problems
    assert all(isinstance(problem, IntakeProblem) for problem in intake.problems)
    assert _text(_CURRENT) not in repr(intake)
    assert _text(_NEXT) not in repr(intake)


@pytest.mark.parametrize("size", [1024, 1025, 2048])
def test_cap_filling_or_overflow_payload_never_reads_more_than_one_kib(
    size: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fd = _pipe(b"x" * size)
    assert MAX_KEY_INTAKE_BYTES == 1024
    real_read = os.read
    reads: list[int] = []

    def tracked_read(descriptor: int, count: int) -> bytes:
        assert descriptor == fd
        assert 0 < count <= 1024
        data = real_read(descriptor, count)
        reads.append(len(data))
        return data

    with monkeypatch.context() as patch:
        patch.setattr(os, "read", tracked_read)
        intake = read_key_intake(fd)
    _closed(fd)
    assert sum(reads) == 1024
    assert intake == KeyIntake(None, None, (IntakeProblem.PAYLOAD_LIMIT,))


def test_multiple_short_os_reads_are_assembled_without_changing_the_frame(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fd = _pipe(_payload(_text(_CURRENT), _text(_NEXT)))
    real_read = os.read
    calls: list[int] = []

    def short_read(descriptor: int, count: int) -> bytes:
        calls.append(count)
        return real_read(descriptor, min(count, 7))

    with monkeypatch.context() as patch:
        patch.setattr(os, "read", short_read)
        intake = read_key_intake(fd)
    _closed(fd)
    try:
        assert len(calls) > 1
        assert intake.problems == ()
        assert intake.current is not None
        assert intake.next is not None
    finally:
        _wipe(intake)


@pytest.mark.parametrize("number", [errno.EIO, errno.EBADF])
def test_read_errors_close_the_fd_and_never_carry_foreign_exception_text(
    number: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fd = _pipe(_payload(_text(_CURRENT)))

    def failed_read(_fd: int, _count: int) -> bytes:
        raise OSError(number, f"synthetic foreign text {_text(_CURRENT)}")

    with monkeypatch.context() as patch:
        patch.setattr(os, "read", failed_read)
        intake = read_key_intake(fd)
    _closed(fd)
    expected = IntakeProblem.KEY_MISSING if number == errno.EBADF else IntakeProblem.READ_FAILED
    assert intake == KeyIntake(None, None, (expected,))
    assert not leaked_fragments(repr(intake), [_text(_CURRENT), _CURRENT])


@pytest.mark.parametrize("valid", [False, True])
def test_payload_bytearray_is_wiped_after_success_and_refusal(
    valid: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[bytearray] = []
    real_parse = vaultkey._parse_intake

    def capture(payload: bytearray) -> KeyIntake:
        captured.append(payload)
        return real_parse(payload)

    payload = _payload(_text(_CURRENT)) if valid else b"malformed"
    fd = _pipe(payload)
    with monkeypatch.context() as patch:
        patch.setattr(vaultkey, "_parse_intake", capture)
        intake = read_key_intake(fd)
    _closed(fd)
    try:
        assert len(captured) == 1
        assert captured[0] == bytes(len(payload))
    finally:
        _wipe(intake)


def test_a_valid_current_key_is_wiped_when_next_key_parse_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[VaultKey] = []
    allocated: list[VaultKey] = []
    real_wipe = VaultKey.wipe
    real_parse = VaultKey.parse

    def capture(key: VaultKey) -> None:
        real_wipe(key)
        captured.append(key)

    def retained_parse(text: str) -> VaultKey:
        key = real_parse(text)
        allocated.append(key)  # Keep it alive: a destructor must not substitute for explicit wipe.
        return key

    unrelated = VaultKey(_NEXT)
    fd = _pipe(_payload(_text(_CURRENT), "bad-next"))
    with monkeypatch.context() as patch:
        patch.setattr(VaultKey, "wipe", capture)
        patch.setattr(VaultKey, "parse", staticmethod(retained_parse))
        del unrelated  # Global wipe capture may also see an unrelated destructor.
        intake = read_key_intake(fd)
    _closed(fd)
    assert intake.current is intake.next is None
    assert intake.problems == (IntakeProblem.KEY_MALFORMED,)
    assert captured
    assert len(allocated) == 1
    assert sum(key is allocated[0] for key in captured) == 1
    assert allocated[0].is_wiped
    assert allocated[0]._buffer == bytes(32)
    with pytest.raises(VaultKeyWipedError), allocated[0].view():
        pytest.fail("a retained partial key must already be wiped")
    assert all(key.is_wiped for key in captured)
    assert all(key._buffer == bytes(32) for key in captured)


def test_intake_is_frozen_and_implicit_secret_serialization_is_refused() -> None:
    intake = read_key_intake(_pipe(_payload(_text(_CURRENT))))
    try:
        with pytest.raises(dataclasses.FrozenInstanceError):
            intake.current = None  # type: ignore[misc]  # normal mutation must be refused.
        with pytest.raises(TypeError, match="cannot be pickled or copied"):
            pickle.dumps(intake)
        with pytest.raises(TypeError, match="cannot be pickled or copied"):
            dataclasses.asdict(intake)
        assert _text(_CURRENT) not in repr(intake)
    finally:
        _wipe(intake)


def test_registration_masks_raw_and_complete_tvk1_renderings() -> None:
    with VaultKey(_CURRENT) as key:
        masker = Masker()
        key.register_with(masker)
        for value in (_CURRENT, _text(_CURRENT)):
            for rendering in renderings(value):
                assert masker.mask(f"before {rendering} after") == "before *** after"


def test_registration_uses_no_public_text_export(monkeypatch: pytest.MonkeyPatch) -> None:
    def refused_export(_self: VaultKey) -> str:
        raise AssertionError("public export is reserved for local new-key")

    with VaultKey(_CURRENT) as key, monkeypatch.context() as patch:
        patch.setattr(VaultKey, "render_text", refused_export)
        masker = Masker()
        key.register_with(masker)
        assert masker.mask(_text(_CURRENT)) == "***"


def test_registration_of_a_wiped_key_refuses_without_additions() -> None:
    key = VaultKey(_CURRENT)
    key.wipe()
    masker = Masker()
    with pytest.raises(VaultKeyWipedError):
        key.register_with(masker)
    assert masker.mask(_text(_CURRENT)) == _text(_CURRENT)


def test_registered_keys_and_closed_refusals_do_not_reach_output_or_debug_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    good = read_key_intake(_pipe(_payload(_text(_CURRENT), _text(_NEXT))))
    bad = read_key_intake(_pipe(_payload(_text(_CURRENT), "bad-next")))
    try:
        assert good.current is not None
        assert good.next is not None
        masker = Masker()
        good.current.register_with(masker)
        good.next.register_with(masker)
        stream = io.StringIO()
        emitter = Emitter(stream, masker)
        for value in (_text(_CURRENT), _text(_NEXT), _CURRENT.hex(), _NEXT.hex()):
            emitter.line(f"synthetic leak attempt {value}")
        with caplog.at_level(logging.DEBUG):
            logging.getLogger("synthetic-intake").debug("good=%r bad=%r", good, bad)
        output = stream.getvalue() + caplog.text
        assert not leaked_fragments(output, [_CURRENT, _NEXT, _text(_CURRENT), _text(_NEXT)])
    finally:
        _wipe(good)


def test_no_environment_fallback_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRADER_VAULT_KEY", _text(_CURRENT))
    intake = read_key_intake(_pipe(b""))
    assert intake == KeyIntake(None, None, (IntakeProblem.KEY_MISSING,))


def test_intake_os_access_is_fd_only_without_paths_environment_or_network() -> None:
    tree = ast.parse(Path(vaultkey.__file__).read_bytes())
    accessed = {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "os"
    }
    assert accessed == {"fstat", "read", "close"}
