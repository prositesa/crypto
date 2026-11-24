"""One generic fake of an official AI CLI: it replays one fixture of the B5 corpus (task B6).

The fake stands in for ``claude`` or ``agy`` wherever a test needs a real process: the runner,
attestd and spawn-helper harnesses of AMENDMENT 6 (R5-R12) and ``tests/unit/brain/test_fakecli.py``.
It is started by the launcher that ``tests.unit.brain.fakecli.write_fake`` writes, which runs::

    fake_cli.py --config <config.json> [the CLI's own arguments ...]

and it does, in this order:

1. read its config (the fixture path, the observation path, the behaviour, the environment
   names whose values it may record, an optional ready descriptor) and the fixture, strictly;
2. ignore SIGTERM when the behaviour says so (a CLI that does not stop on TERM);
3. read standard input to its end when the behaviour says so (Claude takes its prompt there);
4. fork a grandchild that calls ``setsid`` when the behaviour says so (a survivor outside the
   process group the runner kills; its standard streams go to ``/dev/null``, so a drain is not
   held open by it, and it lives ``GRANDCHILD_S`` seconds at most);
5. write the observation record (atomically: a temporary file, then a rename);
6. write the flood of standard error, the fixture's standard output lines (each followed by
   ``\\n``), the flood of standard output, then the fixture's standard error lines;
7. write ``READY`` to the ready descriptor and close it, when the config names one (a harness
   then knows, without a sleep, that every byte is written and the fake now ends or waits);
8. end as the fixture says, after ``sleep_s``: with its exit code, by its own signal (a crash
   such as S23), or, for a call the RUNNER stops (S18-S21) and a live-stop watch (agy S11), by
   waiting to be stopped; a fake nobody stopped exits ``UNSTOPPED_EXIT`` when ``sleep_s`` is over.

The observation record holds what a harness checks (T-S1..T-S4): the arguments after
``--config``, every environment NAME but only the VALUES of the allow-listed names (a value under
any other name, a planted secret for example, is never copied), the working directory and whether
it was empty, the open file descriptors (Linux ``/proc/self/fd``), the SHA-256 of standard input,
the pid, process group, session and the grandchild's pid and session.

Standard library only: the file runs with ``python -I`` and imports nothing of the project.
"""

import hashlib
import json
import os
import signal
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Final

FORMAT: Final = 1
UNSTOPPED_EXIT: Final = 125
"""The exit code of a fake that waited to be stopped and was not (no fixture uses it)."""
GRANDCHILD_S: Final = 30.0
"""The longest a grandchild lives on its own, so that a test cannot leave it behind for good."""
CHUNK_BYTES: Final = 64 * 1024
STDERR_FD: Final = 2
READY: Final = b"R"
"""The one byte a fake writes to its ``ready_fd`` once every output byte is written."""
CONFIG_KEYS: Final = frozenset(
    {"format", "fixture", "observe", "behaviour", "env_allow", "ready_fd"}
)
BEHAVIOUR_KEYS: Final = frozenset(
    {
        "sleep_s",
        "ignore_sigterm",
        "grandchild_setsid",
        "stderr_flood_bytes",
        "stdout_flood_bytes",
        "read_stdin",
        "raise_signal",
        "rss_allocate_bytes",
        "hold_on_stdout_close",
    }
)
PROCESS_KINDS: Final = frozenset({"call", "watch", "status", "version"})
_FLOOD_BYTE: Final = b"x"
RSS_ALLOCATION_MAX_BYTES: Final = 1537 * 1024 * 1024


class FakeConfigError(ValueError):
    """The fake's config, behaviour or fixture is not what ``write_fake`` writes."""


def _json(path: str) -> dict[str, object]:
    body = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(body, dict):
        raise FakeConfigError(f"not a JSON object: {path}")
    return body


def _number(behaviour: dict[str, object], key: str) -> float:
    value = behaviour.get(key, 0)
    if isinstance(value, bool) or not isinstance(value, int | float) or value < 0:
        raise FakeConfigError(f"{key} must be a number >= 0")
    return float(value)


def _count(behaviour: dict[str, object], key: str) -> int:
    value = behaviour.get(key, 0)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise FakeConfigError(f"{key} must be an integer >= 0")
    return value


def _flag(behaviour: dict[str, object], key: str) -> bool:
    value = behaviour.get(key, False)
    if not isinstance(value, bool):
        raise FakeConfigError(f"{key} must be true or false")
    return value


def _lines(value: object) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(line, str) for line in value):
        raise FakeConfigError("output lines must be a list of strings")
    return value


def _ending(given: dict[str, object]) -> tuple[int | None, int | None, bool]:
    """(exit code, own signal, waits to be stopped), from the fixture's input."""
    exit_code = given["exit_code"]
    number = given["signal"]
    stop = given["stop"]
    if exit_code is not None:
        if isinstance(exit_code, bool) or not isinstance(exit_code, int):
            raise FakeConfigError("exit_code must be an integer")
        return exit_code, None, False
    if number is not None and stop is None:
        if isinstance(number, bool) or not isinstance(number, int):
            raise FakeConfigError("signal must be an integer")
        return None, number, False
    return None, None, True


def _pause(seconds: float) -> None:
    """Stay alive for ``seconds``: a hanging CLI, never a synchronisation of this fake."""
    threading.Event().wait(seconds)


def _flood(stream: int, size: int) -> None:
    chunk = _FLOOD_BYTE * CHUNK_BYTES
    while size > 0:
        written = os.write(stream, chunk[: min(size, CHUNK_BYTES)])
        size -= written


def _write_all(stream: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        view = view[os.write(stream, view) :]


def _grandchild() -> dict[str, int]:
    """Fork a child that leaves the session and the process group, then sleeps (POSIX only)."""
    read_end, write_end = os.pipe()
    pid = os.fork()
    if pid == 0:  # pragma: no cover - the grandchild ends with os._exit in its own process
        os.close(read_end)
        os.setsid()
        null = os.open(os.devnull, os.O_RDWR)
        for stream in (0, 1, 2):
            os.dup2(null, stream)
        os.write(write_end, str(os.getsid(0)).encode("ascii"))
        os.close(write_end)
        _pause(GRANDCHILD_S)
        os._exit(0)
    os.close(write_end)
    sid = int(os.read(read_end, 32).decode("ascii"))
    os.close(read_end)
    return {"pid": pid, "sid": sid}


def _open_fds() -> list[int] | None:
    """The open descriptors (Linux); the listing's own descriptor is closed again and dropped."""
    proc = Path("/proc/self/fd")
    if not proc.is_dir():
        return None
    found = []
    for entry in proc.iterdir():
        number = int(entry.name)
        try:
            os.fstat(number)
        except OSError:
            continue
        found.append(number)
    return sorted(found)


def _observation(
    fixture: dict[str, object],
    arguments: list[str],
    env_allow: frozenset[str],
    stdin_sha256: str | None,
    grandchild: dict[str, int] | None,
) -> dict[str, object]:
    cwd = Path.cwd()
    posix = os.name == "posix"
    return {
        "format": FORMAT,
        "provider": fixture["provider"],
        "scenario": fixture["scenario"],
        "argv": arguments,
        "env_names": sorted(os.environ),
        "env_values": {name: os.environ[name] for name in sorted(env_allow & set(os.environ))},
        "cwd": str(cwd),
        "cwd_empty": not any(cwd.iterdir()),
        "fds": _open_fds(),
        "stdin_sha256": stdin_sha256,
        "pid": os.getpid(),
        "pgid": os.getpgid(0) if posix else None,
        "sid": os.getsid(0) if posix else None,
        "grandchild": grandchild,
    }


def _record(path: str, observation: dict[str, object]) -> None:
    target = Path(path)
    partial = target.with_name(target.name + ".partial")
    partial.write_text(json.dumps(observation, sort_keys=True), encoding="utf-8")
    partial.replace(target)


def _die_by(number: int) -> None:
    """End by ``number`` with its default action and no core file (POSIX)."""
    if os.name == "posix":
        import resource  # noqa: PLC0415 - POSIX only

        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        signal.signal(number, signal.SIG_DFL)
    os.kill(os.getpid(), number)
    _pause(GRANDCHILD_S)
    os._exit(UNSTOPPED_EXIT)


@dataclass(frozen=True, slots=True)
class _Plan:
    """The checked config: what to replay, what to record, how to behave."""

    fixture: dict[str, object]
    given: dict[str, object]
    arguments: list[str]
    behaviour: dict[str, object]
    env_allow: frozenset[str]
    observe: str | None
    ready_fd: int | None
    ready_path: str | None


def _config(argv: list[str]) -> _Plan:
    if len(argv) < 3 or argv[1] != "--config":
        raise FakeConfigError("usage: fake_cli.py --config <config.json> [arguments ...]")
    config = _json(argv[2])
    if set(config) not in (CONFIG_KEYS, CONFIG_KEYS | {"ready_path"}) or config["format"] != FORMAT:
        raise FakeConfigError("the config is not the one write_fake writes")
    behaviour, env_allow = config["behaviour"], config["env_allow"]
    observe, ready_fd = config["observe"], config["ready_fd"]
    if not isinstance(behaviour, dict) or set(behaviour) - BEHAVIOUR_KEYS:
        raise FakeConfigError("unknown behaviour")
    if not isinstance(env_allow, list) or not all(isinstance(name, str) for name in env_allow):
        raise FakeConfigError("env_allow must be a list of names")
    if observe is not None and not isinstance(observe, str):
        raise FakeConfigError("observe must be a path or null")
    ready_path = config.get("ready_path")
    if ready_path is not None and (
        type(ready_path) is not str or not Path(ready_path).is_absolute()
    ):
        raise FakeConfigError("ready_path must be an absolute public test notice or null")
    if ready_fd is not None and (type(ready_fd) is not int or ready_fd <= STDERR_FD):
        raise FakeConfigError("ready_fd must be a descriptor above the standard streams")
    raise_signal = behaviour.get("raise_signal")
    if raise_signal is not None and (type(raise_signal) is not int or raise_signal <= 0):
        raise FakeConfigError("raise_signal must be a signal number")
    fixture = _json(str(config["fixture"]))
    given = fixture["input"]
    if not isinstance(given, dict) or given.get("kind") not in PROCESS_KINDS:
        raise FakeConfigError("only call, watch, status and version fixtures are processes")
    return _Plan(
        fixture, given, argv[3:], behaviour, frozenset(env_allow), observe, ready_fd, ready_path
    )


def _stdout_flood(behaviour: dict[str, object]) -> None:
    try:
        _flood(1, _count(behaviour, "stdout_flood_bytes"))
    except BrokenPipeError:
        if not _flag(behaviour, "hold_on_stdout_close"):
            raise
        # S21 remains alive after the REAL drainer closes its capped pipe, so
        # the original session cancellation/IMAGE termination owns its ending.


def main(argv: list[str]) -> int:
    """Replay the fixture named by the config; see the module docstring for the order."""
    plan = _config(argv)
    behaviour, given = plan.behaviour, plan.given
    stdout_lines = _lines(given["stdout_lines"])
    stderr_lines = _lines(given["stderr_lines"])
    exit_code, own_signal, waits = _ending(given)
    raise_signal = behaviour.get("raise_signal")
    sleep_s = _number(behaviour, "sleep_s")
    if _flag(behaviour, "ignore_sigterm"):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    stdin_sha256 = None
    if _flag(behaviour, "read_stdin"):
        stdin_sha256 = hashlib.sha256(sys.stdin.buffer.read()).hexdigest()
    grandchild = _grandchild() if _flag(behaviour, "grandchild_setsid") else None
    if plan.observe is not None:
        _record(
            plan.observe,
            _observation(plan.fixture, plan.arguments, plan.env_allow, stdin_sha256, grandchild),
        )
    _flood(2, _count(behaviour, "stderr_flood_bytes"))
    _write_all(1, "".join(f"{line}\n" for line in stdout_lines).encode("utf-8"))
    _stdout_flood(behaviour)
    _write_all(2, "".join(f"{line}\n" for line in stderr_lines).encode("utf-8"))
    ready_fd = plan.ready_fd
    if ready_fd is not None:
        _write_all(ready_fd, READY)
        os.close(ready_fd)
    if plan.ready_path is not None:
        # S19 schedules Core's real CallCancel only after the original stdin EOF
        # and output writes. This public PID-only notice carries no authority.
        target = Path(plan.ready_path)
        partial = target.with_name(target.name + ".partial")
        with partial.open("xb") as stream:
            stream.write(str(os.getpid()).encode("ascii"))
        partial.chmod(0o644)
        partial.replace(target)
    allocation = _count(behaviour, "rss_allocate_bytes")
    if allocation > RSS_ALLOCATION_MAX_BYTES:
        raise FakeConfigError("RSS fixture exceeds its declared allocation bound")
    resident = bytearray(allocation)
    # Touch every page rather than reserve virtual address space as pretend RSS.
    for offset in range(0, allocation, 4096):
        resident[offset] = 1
    _pause(sleep_s)
    if isinstance(raise_signal, int):
        _die_by(raise_signal)
    if own_signal is not None:
        _die_by(own_signal)
    if waits:
        return UNSTOPPED_EXIT
    assert exit_code is not None
    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
