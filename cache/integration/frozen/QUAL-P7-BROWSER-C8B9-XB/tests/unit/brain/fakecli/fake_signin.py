"""Fixed public B6 sign-in fake; genuine PTY IO, no provider or credential access."""

import hashlib
import json
import os
import select
import sys
import termios
import tty
from pathlib import Path

_SCENARIOS = {"SIGNIN_SUCCESS", "SIGNIN_DEVICE", "SIGNIN_PHISH", "SIGNIN_PASSWORD", "SIGNIN_TTL"}
_PUBLIC_CODE = "B6-public-code"
_DEVICE_DONE = b"B6 PUBLIC DEVICE COMPLETION; NO ACCOUNT AUTHORITY\n"
_HEARTBEATS = 16


def _screen(path: str) -> bytes:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    assert value["provider"] == "claude_cli"
    assert value["input"]["slots"] == []
    return "".join(line + "\r\n" for line in value["input"]["pty_lines"]).encode("utf-8")


def _fds() -> list[int]:
    found = []
    for item in Path("/proc/self/fd").iterdir():
        descriptor = int(item.name)
        try:
            os.fstat(descriptor)
        except OSError:
            continue
        found.append(descriptor)
    return sorted(found)


def _record(path: str, value: dict[str, object]) -> None:
    target = Path(path)
    partial = target.with_name(target.name + ".partial")
    partial.write_text(json.dumps(value, sort_keys=True), encoding="utf-8")
    partial.replace(target)


def _write(data: bytes) -> None:
    view = memoryview(data)
    while view:
        written = os.write(1, view)
        assert written > 0
        view = view[written:]


def _ttl_subject(path: str, observation: dict[str, object], heartbeat_ms: int) -> int:
    # Each harmless PTY read renews idle only. The original relay's captured
    # fixed TTL is never replaced, advanced or renewed by this public fake.
    assert type(heartbeat_ms) is int
    assert heartbeat_ms > 0
    heartbeat_seconds = heartbeat_ms / 1000
    child = os.fork()
    if child == 0:
        select.select([], [], [], heartbeat_seconds * _HEARTBEATS)
        os._exit(125)
    observation.update(
        ttl_child_pid=child,
        ttl_child_pgid=os.getpgid(child),
        ttl_child_sid=os.getsid(child),
        heartbeat_writes=0,
        heartbeat_ms=heartbeat_ms,
    )
    _record(path, observation)
    for index in range(_HEARTBEATS):
        select.select([], [], [], heartbeat_seconds)
        _write(b".\r\n")
        observation["heartbeat_writes"] = index + 1
        _record(path, observation)
    return 125


def main() -> int:
    assert len(sys.argv) >= 3
    assert sys.argv[1] == "--config"
    value = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    assert set(value) == {
        "scenario",
        "screen",
        "success_screen",
        "observe",
        "functional_wait_ms",
        "menu_keys",
        "device_notice",
    } | ({"heartbeat_ms"} if value.get("scenario") == "SIGNIN_TTL" else set())
    scenario = value["scenario"]
    assert scenario in _SCENARIOS
    assert sys.argv[3:] == ["auth", "login"]
    assert os.getresuid() == (1101, 1101, 1101)
    assert all(os.isatty(fd) for fd in (0, 1, 2))
    before = termios.tcgetattr(0)
    # A real terminal setting prevents echo; no fake relay filtering hides input.
    tty.setraw(0, when=termios.TCSANOW)
    after = termios.tcgetattr(0)
    assert not after[3] & termios.ECHO
    observation: dict[str, object] = {
        "scenario": scenario,
        "pid": os.getpid(),
        "uid": os.geteuid(),
        "pgid": os.getpgrp(),
        "sid": os.getsid(0),
        "tty": [os.isatty(fd) for fd in (0, 1, 2)],
        "size": list(termios.tcgetwinsize(0)),
        "fds": _fds(),
        "argv": sys.argv[3:],
        "env_names": sorted(os.environ),
        "cwd_empty": not any(Path.cwd().iterdir()),
        "echo_before": bool(before[3] & termios.ECHO),
        "echo_after": bool(after[3] & termios.ECHO),
        "input_bytes": 0,
        "input_sha256": hashlib.sha256(b"").hexdigest(),
    }
    _record(value["observe"], observation)
    if scenario == "SIGNIN_DEVICE":
        # This public FIFO represents only the fake device user's completion.
        # It is never sent to Core, Root trust or an authenticated product API.
        notice = os.open(
            value["device_notice"], os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        try:
            _write(b"https://claude.ai/device\r\nCode: ABCD-1234\r\n")
            assert select.select([notice], [], [], value["functional_wait_ms"] / 1000)[0]
            received_notice = os.read(notice, len(_DEVICE_DONE) + 1)
            assert received_notice == _DEVICE_DONE
            observation["device_notice_bytes"] = len(received_notice)
            observation["device_notice_sha256"] = hashlib.sha256(received_notice).hexdigest()
            _record(value["observe"], observation)
        finally:
            os.close(notice)
        _write(_screen(value["success_screen"]))
        return 0
    _write(_screen(value["screen"]))
    if scenario == "SIGNIN_SUCCESS":
        expected = (
            "".join(value["menu_keys"]).encode("ascii") + _PUBLIC_CODE.encode("ascii") + b"\r"
        )
        received = bytearray()
        while len(received) < len(expected):
            assert select.select([0], [], [], value["functional_wait_ms"] / 1000)[0]
            part = os.read(0, len(expected) - len(received))
            assert part
            received.extend(part)
        observation["input_bytes"] = len(received)
        observation["input_sha256"] = hashlib.sha256(received).hexdigest()
        _record(value["observe"], observation)
        assert received == expected
        received[:] = b"\0" * len(received)
        _write(_screen(value["success_screen"]))
        return 0
    if scenario == "SIGNIN_TTL":
        return _ttl_subject(value["observe"], observation, value["heartbeat_ms"])
    # The original relay must cancel and obtain the real helper cleanup before
    # this finite fallback ends; the fake never labels a self-signal as refusal.
    select.select([], [], [], value["functional_wait_ms"] / 1000)
    return 125


if __name__ == "__main__":
    raise SystemExit(main())
