r"""Hand the claimed tasks to Claude on the laptop, by hand only (Console API credit, Agent SDK).

The user's decision (2026-10-17): "لا ابيه يشتغل تلقائيا" -- he does NOT want it to run
automatically. So this tool has no watcher, no scheduled task, no logon start and no lease
detection. A run starts only when the user types `run-once` in a terminal and then types `yes`;
without an interactive terminal (Task Scheduler, pythonw, a pipe, another script) it refuses.

Laptop commands (PowerShell, in C:\Users\NSDAA\CRYPTO):
    $py = "$env:USERPROFILE\agentsdk\Scripts\python.exe"
    & $py -I .cache\agent-sdk\takeover.py store-key       # once: the key, hidden, DPAPI-encrypted
    & $py -I .cache\agent-sdk\takeover.py status
    & $py -I .cache\agent-sdk\takeover.py run-once --machine cloud-funny-noether
    & $py -I .cache\agent-sdk\takeover.py forget-key

Safety rails of a run: the kill switch file `.cache/agent-sdk/TAKEOVER_OFF` and `"enabled":
false` in `takeover.json` refuse a run and stop a running one after its current step; the caps
(`run_cap_usd`, `daily_cap_usd` reset at local midnight, `total_cap_usd`) are reserved in the
laptop-only ledger BEFORE the run starts, so a crash still counts the whole reservation; the SDK
gets `max_budget_usd` = what the caps leave, and `max_minutes` interrupts a run that runs long;
one run at a time (an OS file lock that dies with the process); the key lives only in the
DPAPI file and in the child's environment, and every log line is scrubbed of it.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import dataclasses
import datetime as dt
import getpass
import json
import math
import os
import re
import subprocess  # noqa: S404 -- list argv only, never a shell
import sys
import tempfile
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import IO, Any, Protocol

AGENT_MACHINE = "win-naji-agent"
CLIENT_APP = "crypto-takeover"
CONFIG_NAME = "takeover.json"
KILL_SWITCH_NAME = "TAKEOVER_OFF"
LOG_DIR_NAME = "takeover-log"
KEY_FILE = "key.dpapi"
SPEND_FILE = "spend.json"
LOCK_FILE = "run.lock"
DPAPI_ENTROPY = b"crypto-takeover/v1"
MIN_BUDGET_USD = 0.5
KEY_MIN_LEN = 20
KEY_MAX_LEN = 512
SUMMARY_CHARS = 110
SUMMARY_KEYS = ("command", "file_path", "path", "pattern", "url", "description", "prompt")
MACHINE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
KEY_PATTERN = re.compile(r"sk-ant-[A-Za-z0-9_\-]{6,}")
SYNC_TIMEOUT_S = 900
WATCHDOG_POLL_S = 20.0
STOP_GRACE_S = 180.0

DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": True,
    "run_cap_usd": 15,
    "daily_cap_usd": 40,
    "total_cap_usd": 200,
    "max_minutes": 240,
    "model": None,
}
NUMBER_KEYS = ("run_cap_usd", "daily_cap_usd", "total_cap_usd")


class TakeoverError(Exception):
    """A refusal or failure the user must see; the message never holds the key."""


# ---------------------------------------------------------------- paths, clock, config


@dataclasses.dataclass(frozen=True)
class Paths:
    """Where everything lives. `state` is laptop-only (key, ledger, lock)."""

    repo: Path
    state: Path

    @property
    def here(self) -> Path:
        return self.repo / ".cache" / "agent-sdk"

    @property
    def config(self) -> Path:
        return self.here / CONFIG_NAME

    @property
    def kill_switch(self) -> Path:
        return self.here / KILL_SWITCH_NAME

    @property
    def log_dir(self) -> Path:
        return self.here / LOG_DIR_NAME

    @property
    def key(self) -> Path:
        return self.state / KEY_FILE

    @property
    def spend(self) -> Path:
        return self.state / SPEND_FILE

    @property
    def lock(self) -> Path:
        return self.state / LOCK_FILE


def default_state_dir() -> Path:
    """%LOCALAPPDATA%\\crypto-takeover on Windows; ~/.local/state/crypto-takeover elsewhere."""
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "crypto-takeover"
    return Path.home() / ".local" / "state" / "crypto-takeover"


def default_repo() -> Path:
    """The clone this script sits in (<repo>/.cache/agent-sdk/takeover.py)."""
    return Path(__file__).resolve().parents[2]


Clock = Callable[[], dt.datetime]


def local_now() -> dt.datetime:
    """Local time with its offset; the daily cap resets at local midnight."""
    return dt.datetime.now().astimezone()


@dataclasses.dataclass(frozen=True)
class Config:
    enabled: bool
    run_cap_usd: float
    daily_cap_usd: float
    total_cap_usd: float
    max_minutes: int
    model: str | None


def parse_config(raw: object) -> Config:
    """Strict: unknown keys (a typo such as `dialy_cap_usd`) and wrong types are refused."""
    if not isinstance(raw, dict):
        raise TakeoverError("config: the top level must be a JSON object")
    unknown = sorted(set(raw) - set(DEFAULT_CONFIG))
    if unknown:
        raise TakeoverError(f"config: unknown keys {unknown}")
    merged = {**DEFAULT_CONFIG, **raw}
    if not isinstance(merged["enabled"], bool):
        raise TakeoverError("config: enabled must be true or false")
    for key in NUMBER_KEYS:
        value = merged[key]
        if isinstance(value, bool) or not isinstance(value, int | float) or value <= 0:
            raise TakeoverError(f"config: {key} must be a positive number")
        if not math.isfinite(value):
            raise TakeoverError(f"config: {key} must be finite")
    minutes = merged["max_minutes"]
    if isinstance(minutes, bool) or not isinstance(minutes, int) or not 1 <= minutes <= 24 * 60:
        raise TakeoverError("config: max_minutes must be a whole number from 1 to 1440")
    model = merged["model"]
    if model is not None and (not isinstance(model, str) or not model.strip()):
        raise TakeoverError("config: model must be null or a model name")
    if merged["run_cap_usd"] > merged["daily_cap_usd"]:
        raise TakeoverError("config: run_cap_usd is larger than daily_cap_usd")
    if merged["daily_cap_usd"] > merged["total_cap_usd"]:
        raise TakeoverError("config: daily_cap_usd is larger than total_cap_usd")
    return Config(
        enabled=merged["enabled"],
        run_cap_usd=float(merged["run_cap_usd"]),
        daily_cap_usd=float(merged["daily_cap_usd"]),
        total_cap_usd=float(merged["total_cap_usd"]),
        max_minutes=minutes,
        model=model,
    )


def load_config(paths: Paths) -> Config:
    """The config file is required: a missing file is an error, never silent defaults."""
    try:
        text = paths.config.read_text(encoding="utf-8")
    except OSError as exc:
        raise TakeoverError(f"config: cannot read {paths.config}: {exc.strerror}") from exc
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise TakeoverError(f"config: invalid JSON at line {exc.lineno}: {exc.msg}") from exc
    return parse_config(raw)


# ---------------------------------------------------------------- spend ledger


def write_json_atomic(path: Path, data: object) -> None:
    """Write to a temp file in the same folder, then replace: never a half-written ledger."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


@dataclasses.dataclass
class Ledger:
    """Per-run spend on this laptop. An unsettled run counts its whole reservation."""

    path: Path
    runs: list[dict[str, Any]]

    @classmethod
    def load(cls, path: Path) -> Ledger:
        if not path.exists():
            return cls(path, [])
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            # Refuse: a broken ledger must never read as "nothing spent".
            raise TakeoverError(f"spend ledger {path} is unreadable; fix or remove it") from exc
        runs = data.get("runs") if isinstance(data, dict) else None
        if not isinstance(runs, list) or not all(isinstance(r, dict) for r in runs):
            raise TakeoverError(f"spend ledger {path} has no valid 'runs' list")
        return cls(path, runs)

    def save(self) -> None:
        write_json_atomic(self.path, {"runs": self.runs})

    @staticmethod
    def charge(run: dict[str, Any]) -> float:
        cost = run.get("cost_usd")
        if isinstance(cost, int | float) and not isinstance(cost, bool):
            return max(float(cost), 0.0)
        return float(run.get("reserved_usd", 0.0))

    def spent_on(self, day: str) -> float:
        return sum(self.charge(r) for r in self.runs if r.get("day") == day)

    def spent_total(self) -> float:
        return sum(self.charge(r) for r in self.runs)

    def next_number(self, log_dir: Path) -> int:
        numbers = [r["run"] for r in self.runs if isinstance(r.get("run"), int)]
        if log_dir.is_dir():
            numbers += [int(p.stem) for p in log_dir.glob("*.log") if p.stem.isdigit()]
        return max(numbers, default=0) + 1

    def mark_crashed(self) -> list[Any]:
        """Runs left 'running' by a killed process (called only while holding the lock)."""
        crashed: list[Any] = []
        for run in self.runs:
            if run.get("state") == "running":
                run["state"] = "crashed"
                crashed.append(run.get("run"))
        return crashed


@dataclasses.dataclass(frozen=True)
class Budget:
    run_usd: float
    spent_today: float
    spent_total: float
    reason: str | None  # why a run is refused, or None


def compute_budget(config: Config, ledger: Ledger, now: dt.datetime) -> Budget:
    today = now.date().isoformat()
    spent_today = ledger.spent_on(today)
    spent_total = ledger.spent_total()
    budget = min(
        config.run_cap_usd,
        config.daily_cap_usd - spent_today,
        config.total_cap_usd - spent_total,
    )
    reason = None
    if spent_total >= config.total_cap_usd:
        reason = f"total cap reached (${spent_total:.2f} of ${config.total_cap_usd:.2f})"
    elif spent_today >= config.daily_cap_usd:
        reason = f"daily cap reached (${spent_today:.2f} of ${config.daily_cap_usd:.2f} today)"
    elif budget < MIN_BUDGET_USD:
        reason = f"only ${budget:.2f} left under the caps (minimum ${MIN_BUDGET_USD:.2f})"
    return Budget(round(max(budget, 0.0), 2), spent_today, spent_total, reason)


# ---------------------------------------------------------------- single-run lock


@contextlib.contextmanager
def run_lock(path: Path) -> Iterator[None]:
    """An OS lock on an open file: released by the OS when the process dies, so never stale."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a+", encoding="utf-8")
    try:
        try:
            lock_file(handle)
        except OSError as exc:
            raise TakeoverError("another takeover run is active on this laptop") from exc
        handle.seek(0)
        handle.truncate()
        handle.write(f"{os.getpid()}\n")
        handle.flush()
        try:
            yield
        finally:
            unlock_file(handle)
    finally:
        handle.close()


def lock_file(handle: IO[str]) -> None:
    if os.name == "nt":
        import msvcrt  # noqa: PLC0415 -- Windows only

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl  # noqa: PLC0415 -- POSIX only

        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def unlock_file(handle: IO[str]) -> None:
    with contextlib.suppress(OSError):
        if os.name == "nt":
            import msvcrt  # noqa: PLC0415 -- Windows only

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl  # noqa: PLC0415 -- POSIX only

            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def lock_is_held(path: Path) -> bool:
    """For `status`: try the lock without keeping it."""
    if not path.exists():
        return False
    try:
        with run_lock(path):
            return False
    except TakeoverError:
        return True


# ---------------------------------------------------------------- DPAPI key store


class Protector(Protocol):
    def protect(self, data: bytes) -> bytes: ...

    def unprotect(self, data: bytes) -> bytes: ...


class Dpapi:
    """Windows DPAPI for the current user through ctypes (CryptProtectData)."""

    UI_FORBIDDEN = 0x1

    def __init__(self) -> None:
        if os.name != "nt":
            raise TakeoverError("the key store needs Windows (DPAPI); this is not Windows")
        import ctypes  # noqa: PLC0415 -- Windows only
        from ctypes import wintypes  # noqa: PLC0415 -- Windows only

        class Blob(ctypes.Structure):
            _fields_ = (("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char)))

        self._ctypes = ctypes
        self._blob = Blob
        self._crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)  # type: ignore[attr-defined]
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]

    def _call(self, func_name: str, data: bytes) -> bytes:
        ctypes = self._ctypes
        in_buf = ctypes.create_string_buffer(data, len(data))
        ent_buf = ctypes.create_string_buffer(DPAPI_ENTROPY, len(DPAPI_ENTROPY))
        blob_in = self._blob(len(data), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_char)))
        blob_ent = self._blob(
            len(DPAPI_ENTROPY), ctypes.cast(ent_buf, ctypes.POINTER(ctypes.c_char))
        )
        blob_out = self._blob()
        func = getattr(self._crypt32, func_name)
        if func_name == "CryptProtectData":
            args = (ctypes.byref(blob_in), "crypto-takeover", ctypes.byref(blob_ent))
        else:
            args = (ctypes.byref(blob_in), None, ctypes.byref(blob_ent))
        ok = func(*args, None, None, self.UI_FORBIDDEN, ctypes.byref(blob_out))
        if not ok:
            raise TakeoverError(f"DPAPI {func_name} failed (error {ctypes.get_last_error()})")
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            self._kernel32.LocalFree(blob_out.pbData)

    def protect(self, data: bytes) -> bytes:
        return self._call("CryptProtectData", data)

    def unprotect(self, data: bytes) -> bytes:
        return self._call("CryptUnprotectData", data)


def valid_key(key: str) -> bool:
    return (
        KEY_MIN_LEN <= len(key) <= KEY_MAX_LEN
        and key.isascii()
        and not any(c.isspace() for c in key)
    )


def store_key(paths: Paths, protector: Protector, read_secret: Callable[[], str]) -> None:
    key = read_secret().strip()
    if not valid_key(key):
        raise TakeoverError("that does not look like an API key; nothing was stored")
    paths.state.mkdir(parents=True, exist_ok=True)
    blob = protector.protect(key.encode("ascii"))
    tmp = paths.key.with_suffix(".tmp")
    tmp.write_bytes(blob)
    os.replace(tmp, paths.key)


def load_key(paths: Paths, protector: Protector) -> str:
    try:
        blob = paths.key.read_bytes()
    except OSError as exc:
        raise TakeoverError("no stored key: run `takeover.py store-key` once first") from exc
    try:
        key = protector.unprotect(blob).decode("ascii")
    except (UnicodeDecodeError, TakeoverError) as exc:
        raise TakeoverError("the stored key cannot be decrypted by this Windows user") from exc
    if not valid_key(key):
        raise TakeoverError("the stored key is damaged; run store-key again")
    return key


# ---------------------------------------------------------------- the run log


class RunLog:
    """One file per run under .cache/agent-sdk/takeover-log/; every line scrubbed of secrets."""

    def __init__(self, path: Path, secrets: list[str], clock: Clock, echo: IO[str] | None):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._secrets = [s for s in secrets if s]
        self._clock = clock
        self._echo = echo
        self._handle = path.open("x", encoding="utf-8")  # never overwrite an older run's log

    def scrub(self, text: str) -> str:
        for secret in self._secrets:
            text = text.replace(secret, "[REDACTED]")
        return KEY_PATTERN.sub("[REDACTED]", text)

    def line(self, text: str) -> None:
        stamp = self._clock().strftime("%Y-%m-%d %H:%M:%S%z")
        clean = self.scrub(text)
        self._handle.write(f"{stamp} {clean}\n")
        self._handle.flush()
        if self._echo is not None:
            print(clean, file=self._echo, flush=True)

    def close(self) -> None:
        self._handle.close()


def tool_summary(name: str, tool_input: dict[str, Any]) -> str:
    for key in SUMMARY_KEYS:
        value = tool_input.get(key)
        if isinstance(value, str) and value:
            return f"{name}: {' '.join(value.split())[:SUMMARY_CHARS]}"
    return name


# ---------------------------------------------------------------- the takeover run


def build_prompt(machine: str, budget_usd: float, max_minutes: int) -> str:
    return (
        f"The cloud session `{machine}` has stopped (its credit ran out), and the user started "
        f"this run BY HAND on his laptop. You run unattended on the laptop on the Console API "
        f"credit with a budget of ${budget_usd:.2f} and at most {max_minutes} minutes.\n"
        "1. Sync first (`C:/Python314/python.exe -I scripts/sync_state.py sync`), then read "
        "AGENTS.md and docs/HANDOFF.md.\n"
        f"2. On the work board in docs/HANDOFF.md mark that machine `{AGENT_MACHINE}` took over "
        f"the tasks of `{machine}`; commit and sync.\n"
        f"3. Continue the tasks claimed by `{machine}` in board order, committing after each "
        "finished step and syncing.\n"
        "4. Never wait for the user and never ask him anything. Never deploy to the router "
        "except through `scripts/sync_state.py deploy`. Never print, write or commit any key.\n"
        "5. When your budget or time nears its end, or you are asked to stop, write the state "
        'into the "Now" section of docs/HANDOFF.md, commit and sync, then stop.'
    )


@dataclasses.dataclass
class RunOutcome:
    state: str  # done | error | stopped
    cost_usd: float | None
    session_id: str | None
    detail: str


class SDKClient(Protocol):
    async def connect(self) -> None: ...
    async def query(self, prompt: str) -> None: ...
    def receive_response(self) -> Any: ...
    async def interrupt(self) -> None: ...
    async def disconnect(self) -> None: ...


ClientFactory = Callable[[Any], SDKClient]
StopCheck = Callable[[], str | None]


def make_options(paths: Paths, config: Config, budget_usd: float, key: str) -> Any:
    from claude_agent_sdk import ClaudeAgentOptions  # noqa: PLC0415 -- laptop venv only

    return ClaudeAgentOptions(
        cwd=str(paths.repo),
        permission_mode="auto",
        model=config.model,
        max_budget_usd=budget_usd,
        env={"ANTHROPIC_API_KEY": key, "CLAUDE_AGENT_SDK_CLIENT_APP": CLIENT_APP},
    )


def log_message(log: RunLog, message: Any) -> Any | None:
    """Log one SDK message; return it when it is the final ResultMessage."""
    from claude_agent_sdk import (  # noqa: PLC0415 -- laptop venv only
        AssistantMessage,
        ResultMessage,
        TextBlock,
        ToolUseBlock,
    )

    if isinstance(message, AssistantMessage):
        for block in message.content:
            if isinstance(block, TextBlock) and block.text.strip():
                log.line(block.text.strip())
            elif isinstance(block, ToolUseBlock):
                log.line(f"  . {tool_summary(block.name, block.input)}")
        return None
    if isinstance(message, ResultMessage):
        return message
    return None


async def drive(
    client: SDKClient,
    prompt: str,
    log: RunLog,
    stop_check: StopCheck,
    poll_s: float = WATCHDOG_POLL_S,
    grace_s: float = STOP_GRACE_S,
) -> RunOutcome:
    """Run the conversation; a watchdog interrupts it when `stop_check` names a reason and
    cancels it outright when the run does not end within `grace_s` after that."""
    stop_reason: list[str] = []

    async def consume() -> Any | None:
        result = None
        async for message in client.receive_response():
            found = log_message(log, message)
            if found is not None:
                result = found
        return result

    await client.connect()
    try:
        await client.query(prompt)
        task = asyncio.ensure_future(consume())
        watchdog = asyncio.ensure_future(
            _watchdog(client, task, log, stop_check, stop_reason, poll_s, grace_s)
        )
        try:
            result = await task
        except asyncio.CancelledError:
            current = asyncio.current_task()
            if not stop_reason or (current is not None and current.cancelling()):
                raise  # Ctrl+C or an outer cancel: not the watchdog's hard stop
            result = None
        finally:
            watchdog.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watchdog
    finally:
        await client.disconnect()
    return outcome_of(result, stop_reason)


async def _watchdog(
    client: SDKClient,
    task: asyncio.Future[Any],
    log: RunLog,
    stop_check: StopCheck,
    stop_reason: list[str],
    poll_s: float,
    grace_s: float,
) -> None:
    loop = asyncio.get_running_loop()
    asked_at: float | None = None
    while not task.done():
        await asyncio.sleep(poll_s)
        if asked_at is None:
            reason = stop_check()
            if reason:
                stop_reason.append(reason)
                log.line(f"[takeover] stopping after the current step: {reason}")
                asked_at = loop.time()
                try:
                    await client.interrupt()
                except Exception as exc:  # noqa: BLE001 -- the hard stop below still applies
                    log.line(f"[takeover] interrupt failed ({type(exc).__name__}); hard stop next")
        elif loop.time() - asked_at > grace_s:
            log.line("[takeover] the run did not stop in time: cancelling it")
            task.cancel()
            return


def outcome_of(result: Any | None, stop_reason: list[str]) -> RunOutcome:
    if result is None:
        detail = stop_reason[0] if stop_reason else "no result message"
        return RunOutcome("stopped" if stop_reason else "error", None, None, detail)
    cost = result.total_cost_usd
    state = "stopped" if stop_reason else ("error" if result.is_error else "done")
    detail = (
        stop_reason[0]
        if stop_reason
        else str(result.result or result.errors or result.terminal_reason or result.subtype)
    )
    return RunOutcome(state, cost, result.session_id, detail[:500])


def make_stop_check(paths: Paths, clock: Clock, deadline: dt.datetime) -> StopCheck:
    """Kill switch file, `enabled: false` (or a now-broken config), or the time limit."""

    def check() -> str | None:
        if paths.kill_switch.exists():
            return f"kill switch {KILL_SWITCH_NAME} exists"
        try:
            if not load_config(paths).enabled:
                return "takeover.json says enabled: false"
        except TakeoverError as exc:
            return f"config became invalid ({exc})"
        if clock() >= deadline:
            return "time limit (max_minutes) reached"
        return None

    return check


def refusal(paths: Paths, config: Config) -> str | None:
    if paths.kill_switch.exists():
        return f"kill switch {paths.kill_switch} exists"
    if not config.enabled:
        return "takeover.json says enabled: false"
    return None


def is_terminal() -> bool:
    """True only for a person at a console: stdin and stdout both interactive."""
    return all(s is not None and s.isatty() for s in (sys.stdin, sys.stdout))


def run_sync(repo: Path, python: str) -> tuple[int, str]:
    """`python -I scripts/sync_state.py sync` in the repo; returns (code, last output line)."""
    try:
        proc = subprocess.run(  # noqa: S603 -- fixed list argv, no shell
            [python, "-I", str(repo / "scripts" / "sync_state.py"), "sync"],
            cwd=repo,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=SYNC_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, type(exc).__name__
    lines = (proc.stdout + proc.stderr).strip().splitlines()
    return proc.returncode, (lines[-1] if lines else "")


@dataclasses.dataclass
class Deps:
    """Everything a run touches outside this file, so tests can fake it."""

    protector_factory: Callable[[], Protector] = Dpapi
    client_factory: ClientFactory | None = None
    clock: Clock = local_now
    terminal: Callable[[], bool] = is_terminal
    ask: Callable[[str], str] = input
    sync: Callable[[Path, str], tuple[int, str]] = run_sync
    sync_python: str = sys.executable
    echo: IO[str] | None = sys.stdout
    poll_s: float = WATCHDOG_POLL_S
    grace_s: float = STOP_GRACE_S
    runner: Callable[[Awaitable[RunOutcome]], RunOutcome] = asyncio.run  # type: ignore[assignment]


def default_client_factory(options: Any) -> SDKClient:
    from claude_agent_sdk import ClaudeSDKClient  # noqa: PLC0415 -- laptop venv only

    return ClaudeSDKClient(options)


def run_once(paths: Paths, machine: str, deps: Deps) -> RunOutcome:
    """Start one takeover run, by hand, after every check passes and the user types yes."""
    if not deps.terminal():
        raise TakeoverError(
            "run-once needs a person at an interactive terminal; it never starts by itself"
        )
    if not MACHINE_RE.fullmatch(machine):
        raise TakeoverError("--machine must be a machine name such as cloud-funny-noether")
    config = load_config(paths)
    blocked = refusal(paths, config)
    if blocked:
        raise TakeoverError(f"refused: {blocked}")
    with run_lock(paths.lock):
        ledger = Ledger.load(paths.spend)
        crashed = ledger.mark_crashed()
        if crashed:
            ledger.save()
            print(f"Earlier run(s) {crashed} never settled; their reservations stay counted.")
        now = deps.clock()
        budget = compute_budget(config, ledger, now)
        if budget.reason:
            raise TakeoverError(f"refused: {budget.reason}")
        key = load_key(paths, deps.protector_factory())
        print(
            f"Takeover of `{machine}` as `{AGENT_MACHINE}` in {paths.repo}\n"
            f"Budget this run ${budget.run_usd:.2f}, at most {config.max_minutes} minutes "
            f"(spent today ${budget.spent_today:.2f}, total ${budget.spent_total:.2f}).\n"
            "Make sure the cloud session has really stopped."
        )
        if deps.ask("Type yes to start: ").strip().lower() != "yes":
            raise TakeoverError("not started (you did not type yes)")
        code, last = deps.sync(paths.repo, deps.sync_python)
        if code != 0:
            raise TakeoverError(f"sync failed (exit {code}): {last[:200]}; not started")
        return _run_reserved(paths, machine, config, budget, key, ledger, deps)


def _run_reserved(
    paths: Paths,
    machine: str,
    config: Config,
    budget: Budget,
    key: str,
    ledger: Ledger,
    deps: Deps,
) -> RunOutcome:
    now = deps.clock()
    number = ledger.next_number(paths.log_dir)
    entry: dict[str, Any] = {
        "run": number,
        "machine": machine,
        "started": now.isoformat(timespec="seconds"),
        "day": now.date().isoformat(),
        "reserved_usd": budget.run_usd,
        "cost_usd": None,
        "state": "running",
    }
    ledger.runs.append(entry)
    ledger.save()  # reserved BEFORE any spending can happen
    log = RunLog(paths.log_dir / f"{number}.log", [key], deps.clock, deps.echo)
    outcome = RunOutcome("error", None, None, "did not start")
    try:
        log.line(f"[takeover] run {number}: taking over `{machine}`, budget ${budget.run_usd:.2f}")
        options = make_options(paths, config, budget.run_usd, key)
        factory = deps.client_factory or default_client_factory
        deadline = now + dt.timedelta(minutes=config.max_minutes)
        stop_check = make_stop_check(paths, deps.clock, deadline)
        prompt = build_prompt(machine, budget.run_usd, config.max_minutes)
        log.line(f"[takeover] prompt: {prompt}")
        outcome = deps.runner(
            drive(factory(options), prompt, log, stop_check, deps.poll_s, deps.grace_s)
        )
    except KeyboardInterrupt:
        outcome = RunOutcome("stopped", None, None, "Ctrl+C")
        raise
    except Exception as exc:
        outcome = RunOutcome("error", None, None, f"{type(exc).__name__}: {exc}")
        raise
    finally:
        entry["state"] = outcome.state
        entry["cost_usd"] = outcome.cost_usd  # None keeps the whole reservation counted
        entry["session_id"] = outcome.session_id
        entry["detail"] = log.scrub(outcome.detail)
        ledger.save()
        cost = (
            "unknown (reservation kept)"
            if outcome.cost_usd is None
            else (f"about ${outcome.cost_usd:.3f}")
        )
        log.line(f"[takeover] run {number} {outcome.state}: {outcome.detail}; cost {cost}")
        log.close()
    return outcome


# ---------------------------------------------------------------- status and CLI


def status_lines(paths: Paths, clock: Clock) -> list[str]:
    lines = [f"repo: {paths.repo}", "mode: manual only (run-once; nothing starts by itself)"]
    try:
        config: Config | None = load_config(paths)
    except TakeoverError as exc:
        config = None
        lines.append(f"config: INVALID: {exc}")
    if config is not None:
        lines.append(
            f"config: enabled={config.enabled} run_cap=${config.run_cap_usd:.2f} "
            f"daily_cap=${config.daily_cap_usd:.2f} total_cap=${config.total_cap_usd:.2f} "
            f"max_minutes={config.max_minutes} model={config.model or 'default'}"
        )
    lines.append(f"kill switch: {'ON (runs refused)' if paths.kill_switch.exists() else 'off'}")
    lines.append(f"stored key: {'yes' if paths.key.exists() else 'no (run store-key)'}")
    lines.append(f"run active: {'yes' if lock_is_held(paths.lock) else 'no'}")
    try:
        ledger = Ledger.load(paths.spend)
    except TakeoverError as exc:
        lines.append(f"spend: UNREADABLE: {exc}")
        return lines
    now = clock()
    lines.append(
        f"spend: today ${ledger.spent_on(now.date().isoformat()):.2f}, "
        f"total ${ledger.spent_total():.2f} (SDK estimates; the Console billing page is exact)"
    )
    if config is not None:
        budget = compute_budget(config, ledger, now)
        lines.append(
            f"next run: refused ({budget.reason})"
            if budget.reason
            else f"next run budget: ${budget.run_usd:.2f}"
        )
    if ledger.runs:
        last = ledger.runs[-1]
        lines.append(
            f"last run: #{last.get('run')} {last.get('state')} of {last.get('machine')} "
            f"started {last.get('started')} cost {last.get('cost_usd')} "
            f"({str(last.get('detail', ''))[:120]})"
        )
    return lines


def read_secret_from_terminal() -> str:
    if not is_terminal():
        raise TakeoverError("store-key needs an interactive terminal (the key is read hidden)")
    return getpass.getpass("Console API key (hidden, not shown or stored in clear): ")


def main(argv: list[str] | None = None, deps: Deps | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--repo", type=Path, default=default_repo())
    parser.add_argument("--state-dir", type=Path, default=default_state_dir())
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("store-key", help="store the Console API key, DPAPI-encrypted")
    sub.add_parser("forget-key", help="delete the stored key")
    sub.add_parser("status", help="config, caps, spend, last run")
    once = sub.add_parser("run-once", help="start one takeover run now (asks for yes)")
    once.add_argument("--machine", required=True, help="the cloud machine whose tasks to take")
    args = parser.parse_args(argv)
    deps = deps or Deps()
    paths = Paths(repo=args.repo.resolve(), state=args.state_dir)
    try:
        if args.command == "store-key":
            store_key(paths, deps.protector_factory(), read_secret_from_terminal)
            print(f"Key stored, encrypted for this Windows user: {paths.key}")
        elif args.command == "forget-key":
            paths.key.unlink(missing_ok=True)
            print("Stored key deleted.")
        elif args.command == "status":
            print("\n".join(status_lines(paths, deps.clock)))
        else:
            outcome = run_once(paths, args.machine, deps)
            return 0 if outcome.state == "done" else 1
    except TakeoverError as exc:
        print(f"takeover: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("takeover: stopped by Ctrl+C", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001 -- one scrubbed line; the run log has the detail
        print(
            f"takeover: failed: {type(exc).__name__}: {KEY_PATTERN.sub('[REDACTED]', str(exc))}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
