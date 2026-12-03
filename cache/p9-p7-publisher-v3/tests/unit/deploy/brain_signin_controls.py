# Existing deploy tests use namespace imports without a test package initializer.
# ruff: noqa: INP001
"""Actual original sign-in owners with explicit public fake/corpus DATA only.

VERIFYING is the final positive fixture state: no Core/SF1/account/canary or
provider readiness is inferred. No PTY descriptor or raw bytes leave attestd.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sys
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Final
from unittest.mock import patch

from deploy.router import brain_root_policy as image_policy
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_wire import SignInState
from trader_domain.clock import SystemClock
from trader_harness.supervisor.control_worker import AttestSignInClient, ControlWorkerError
from trader_safebox.attestd import signin as signin_module
from trader_safebox.attestd.execution import AccountBinding, HelperSignInPort
from trader_safebox.attestd.helper_client import _encode, validate_account_binding
from trader_safebox.attestd.signin import FINAL_RELAY_STATES, OwnedPty, SignInRelay
from trader_safebox.attestd.spawn_profile import LoginKind

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader_harness.supervisor.control_worker import RelayEvent as ClientRelayEvent
    from trader_harness.supervisor.control_worker import SignInConnection
    from trader_safebox.attestd.helper_client import HelperClient
    from trader_safebox.attestd.protocol import BoundCall
    from trader_safebox.attestd.signin import SignInProcess, _Session
    from trader_safebox.attestd.slots import SlotPool
    from trader_safebox.attestd.spawn_profile import LaunchProfile, ProfileTable

SIGNIN_SCENARIOS: Final = ("SIGNIN_SUCCESS", "SIGNIN_DEVICE", "SIGNIN_PHISH", "SIGNIN_PASSWORD")
SIGNIN_TTL_SCENARIO: Final = "SIGNIN_TTL"
PUBLIC_CODE: Final = "B6-public-code"
PUBLIC_DEVICE_CODE: Final = "ABCD-1234"
_DEVICE_DONE: Final = b"B6 PUBLIC DEVICE COMPLETION; NO ACCOUNT AUTHORITY\n"
_ROOT: Final = Path(__file__).resolve().parents[3]
_LOGIN: Final = _ROOT / "tests/fixtures/brain/claude_cli/login"
_DRIVER: Final = _ROOT / "tests/unit/brain/fakecli/fake_signin.py"
_SCREENS: Final = {
    "SIGNIN_SUCCESS": "l01-paste-code-screen.json",
    "SIGNIN_DEVICE": "l01-paste-code-screen.json",
    "SIGNIN_PHISH": "l02-look-alike-host.json",
    "SIGNIN_PASSWORD": "l11-english-pw-prompt.json",
    "SIGNIN_TTL": "l01-paste-code-screen.json",
}
_SUCCESS: Final = "l20-success-line.json"
_MAX_EVENTS: Final = 8
_READ_OVERLAP: Final = len(PUBLIC_CODE) - 1


@dataclass(frozen=True, slots=True)
class SignInCase:
    scenario: str
    profiles: ProfileTable
    binding: AccountBinding
    observation: Path
    tree: Path
    public_canaries: dict[str, str] = field(default_factory=dict)
    probe_target: tuple[int, int] | None = None
    log_fd: int | None = None


# Reuse the existing functional budget, preserving production TTL:idle and heartbeat:idle.
SIGNIN_TTL_DIVISOR: Final = 900_000 * 1000 // FUNCTIONAL_JOURNAL_WAIT_MS


def signin_ttl_ms(case: SignInCase) -> int:
    """Effective subject duration; all production LoginRow values remain unchanged."""
    profile = case.profiles.for_peer(1131)
    assert profile.login is not None
    divisor = SIGNIN_TTL_DIVISOR if case.scenario == SIGNIN_TTL_SCENARIO else 1000
    return profile.login.ttl_ms * 1000 // divisor


@contextmanager
def signin_timing(case: object) -> Iterator[None]:
    """Only the UID1120 closed TTL child changes the existing conversion seam; always restore."""
    if not isinstance(case, SignInCase) or case.scenario != SIGNIN_TTL_SCENARIO:
        yield
        return
    assert os.getresuid() == (1120, 1120, 1120)
    assert signin_module._MILLISECONDS == 1000
    with patch.object(signin_module, "_MILLISECONDS", SIGNIN_TTL_DIVISOR):
        yield


def prepare_signin_case(
    scenario: str,
    profiles: ProfileTable,
    home: Path,
    observation: Path,
    *,
    public_canaries: dict[str, str] | None = None,
) -> SignInCase:
    """Stage only the fixed public fake into the ORIGINAL already-owned namespace."""
    assert os.getresuid() == (0, 0, 0)
    assert scenario in _SCREENS
    assert home == Path("/home/ai/claude/accounts") / home.parent.name / "home"
    assert home.lstat().st_uid == 1101
    assert home.lstat().st_mode & 0o777 == 0o700
    assert not observation.exists()
    base = profiles.listed_peer(1131)
    assert base.login is not None
    assert base.login.argv == ("auth", "login")
    assert (base.login.ttl_ms, base.login.idle_ms) == (900_000, 600_000)
    if scenario == "SIGNIN_SUCCESS":
        # Original public menu capability, exercised with only its frozen safe keys.
        base = replace(base, login=replace(base.login, menu_keys=("1", "\r")))
    if scenario == "SIGNIN_DEVICE":
        assert base.login is not None
        # Original public test-profile capability; no production row changes.
        base = replace(
            base,
            login=replace(
                base.login,
                kind=LoginKind.DEVICE_CODE,
                code_regex=r"\b[A-Z]{4}-[0-9]{4}\b",
                paste_prompts=(),
            ),
        )
    assert base.login is not None
    tree = Path("/data/bin/claude_cli") / base.version
    binary = tree / "bin" / ("fake-" + scenario.lower())
    config = binary.with_suffix(".json")
    screen = _LOGIN / _SCREENS[scenario]
    device_notice = Path("/run/brain/signin-public/SIGNIN_DEVICE.notice")
    if scenario == "SIGNIN_DEVICE":
        device_notice.parent.mkdir(mode=0o755, exist_ok=True)
        os.mkfifo(device_notice, 0o644)
        os.chown(device_notice, 1131, 1131)
        device_notice.chmod(0o644)
    data = json.loads(screen.read_text(encoding="utf-8"))
    assert data["provider"] == "claude_cli"
    assert data["input"]["slots"] == []
    if scenario == "SIGNIN_PHISH":
        assert data["expect"]["refusal"] == "HOST"
    if scenario == "SIGNIN_PASSWORD":
        assert data["expect"]["password_prompt"] is True
    config.write_text(
        json.dumps(
            {
                "scenario": scenario,
                "screen": str(screen),
                "success_screen": str(_LOGIN / _SUCCESS),
                "observe": str(observation),
                "functional_wait_ms": FUNCTIONAL_JOURNAL_WAIT_MS,
                **(
                    {"heartbeat_ms": base.login.idle_ms * 1000 // SIGNIN_TTL_DIVISOR // 10}
                    if scenario == SIGNIN_TTL_SCENARIO
                    else {}
                ),
                "menu_keys": list(base.login.menu_keys),
                "device_notice": str(device_notice) if scenario == "SIGNIN_DEVICE" else None,
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    shebang = "#!" + sys.executable + " -I"
    assert len(shebang.encode("utf-8")) < 256
    assert not any(map(str.isspace, sys.executable))
    launcher = (
        shebang
        + "\nimport runpy,sys\n"
        + f"sys.argv[1:1]=['--config',{str(config)!r}]\n"
        + f"runpy.run_path({str(_DRIVER)!r},run_name='__main__')\n"
    )
    compile(launcher, str(binary), "exec")
    binary.write_text(launcher, encoding="utf-8", newline="\n")
    binary.chmod(0o555)
    config.chmod(0o444)
    profile = replace(base, binary=str(binary), tree_sha256=image_policy.tree_sha256(tree))
    table = replace(
        profiles,
        profiles=tuple(
            profile if row.provider == base.provider else row for row in profiles.profiles
        ),
    )
    table.__post_init__()
    context = hashlib.sha256(
        b"B6-public-signin-fixture-DATA-v1\0" + scenario.encode("ascii") + str(home).encode("utf-8")
    ).hexdigest()
    binding = AccountBinding(
        home.parent.name,
        profile.provider,
        profile.cli_uid,
        str(home),
        "login/claude_cli.json",
        context,
    )
    validate_account_binding(binding, profile)
    return SignInCase(scenario, table, binding, observation, tree, public_canaries or {})


class FixtureSignInAccounts:
    """Synthetic routing DATA, never a production Core or selected-account reader."""

    def __init__(self, case: SignInCase) -> None:
        self.case = case

    async def bind(self, profile: LaunchProfile, account_id: str) -> AccountBinding:
        assert profile == self.case.profiles.for_peer(1131)
        assert account_id == self.case.binding.account_id
        return self.case.binding

    async def for_call(self, _call: BoundCall) -> AccountBinding:
        raise AssertionError("sign-in fixture reached a decision call")

    async def revalidate(
        self, binding: AccountBinding, profile: LaunchProfile, *, call: BoundCall | None = None
    ) -> AccountBinding:
        assert call is None
        assert profile == self.case.profiles.for_peer(1131)
        assert binding == self.case.binding
        return binding


class ObservedPty:
    """Observe successful writes/reads while delegating to the actual OwnedPty."""

    def __init__(self, process: OwnedPty) -> None:
        self.process = process
        self.clock = SystemClock()
        self.read_windows: list[dict[str, int]] = []
        self.close_started_ns = self.closed_ns = 0
        self.writes: list[dict[str, object]] = []
        self.read_bytes = self.code_hits = 0
        self.overlap = b""
        self.wait_exit: int | None = None
        self.closed = False

    async def read(self, limit: int) -> bytes:
        started = self.clock.monotonic_ns()
        data = await self.process.read(limit)
        finished = self.clock.monotonic_ns()
        if data:
            self.read_windows.append(
                {"started_mono_ns": started, "finished_mono_ns": finished, "bytes": len(data)}
            )
            assert len(self.read_windows) <= 64
        self.read_bytes += len(data)
        combined = self.overlap + data
        self.code_hits += combined.count(PUBLIC_CODE.encode("ascii"))
        self.overlap = combined[-_READ_OVERLAP:]
        return data

    async def write(self, data: bytes) -> None:
        await self.process.write(data)
        self.writes.append({"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        assert len(self.writes) <= _MAX_EVENTS

    async def wait(self) -> int:
        self.wait_exit = await self.process.wait()
        return self.wait_exit

    async def close(self) -> None:
        self.close_started_ns = self.clock.monotonic_ns()
        await self.process.close()
        self.closed_ns = self.clock.monotonic_ns()
        self.overlap = b""
        self.closed = True
        assert self.process._fd == -1


class ObservedSignInPort:
    """Original HelperSignInPort, with observation of actual PTY transfer/cleanup."""

    def __init__(self, case: SignInCase, helper: HelperClient, slots: SlotPool) -> None:
        self.case, self.slots = case, slots
        self.original = HelperSignInPort(helper, accounts=FixtureSignInAccounts(case))
        self.relay: SignInRelay | None = None
        self.session: _Session | None = None
        self.process: ObservedPty | None = None
        self.slot_at_start: int | None = None
        self.clock = SystemClock()
        self.port_started_ns = self.port_returned_ns = 0
        self.timing: dict[str, int] = {}

    async def start(self, profile: LaunchProfile, account_id: str) -> SignInProcess:
        assert self.relay is not None
        assert self.process is None
        sessions = [
            item
            for item in self.relay._sessions.values()
            if item.profile is profile and item.account_id == account_id
        ]
        assert len(sessions) == 1
        self.session = sessions[0]
        self.slot_at_start = self.slots.snapshot().total
        assert self.slot_at_start == 1
        if self.case.scenario == SIGNIN_TTL_SCENARIO:
            assert profile.login is not None
            divisor = signin_module._MILLISECONDS
            self.timing = {
                "timing_divisor": divisor,
                "effective_ttl_ms": profile.login.ttl_ms * 1000 // divisor,
                "effective_idle_ms": profile.login.idle_ms * 1000 // divisor,
            }
        self.port_started_ns = self.clock.monotonic_ns()
        actual = await self.original.start(profile, account_id)
        self.port_returned_ns = self.clock.monotonic_ns()
        assert isinstance(actual, OwnedPty)
        self.process = ObservedPty(actual)
        return self.process

    def summary(self) -> dict[str, object]:
        assert self.relay is not None
        assert self.session is not None
        assert self.process is not None
        process, item = self.process, self.session
        assert process.closed
        assert process.code_hits == 0
        assert item.released
        assert item.state in FINAL_RELAY_STATES
        assert not any(item.ring._data)
        assert not self.relay._sessions
        assert self.slots.snapshot().total == 0
        profile = self.case.profiles.for_peer(1131)
        assert profile.login is not None
        expected = [key.encode("ascii") for key in profile.login.menu_keys]
        if self.case.scenario == "SIGNIN_SUCCESS":
            expected.append(PUBLIC_CODE.encode("ascii") + b"\r")
        assert process.writes == [
            {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()} for data in expected
        ]
        summary: dict[str, object] = {
            "actual_pty_writes": process.writes,
            "raw_pty_bytes": process.read_bytes,
            "public_code_raw_pty_hits": process.code_hits,
            "pty_closed": process.closed,
            "wait_exit": process.wait_exit,
            "slot_at_start": self.slot_at_start,
            "slot_after": self.slots.snapshot().total,
            "ring_zeroed": not any(item.ring._data),
            "session_forgotten": not self.relay._sessions,
        }
        if self.case.scenario == SIGNIN_TTL_SCENARIO:
            summary["ttl_subject"] = {
                "port_started_mono_ns": self.port_started_ns,
                "port_returned_mono_ns": self.port_returned_ns,
                "read_windows": process.read_windows,
                "close_started_mono_ns": process.close_started_ns,
                "closed_mono_ns": process.closed_ns,
                **self.timing,
                "ttl_ms": profile.login.ttl_ms,
                "idle_ms": profile.login.idle_ms,
                "clock": "REAL_MONOTONIC",
            }
        return summary


def signin_backend(
    case: SignInCase, helper: HelperClient, slots: SlotPool
) -> tuple[SignInRelay, ObservedSignInPort]:
    assert os.getresuid() == (1120, 1120, 1120)
    port = ObservedSignInPort(case, helper, slots)
    relay = SignInRelay(slots, port)
    port.relay = relay
    return relay, port


def signin_helper_request(case: SignInCase) -> bytes:
    profile = case.profiles.for_peer(1131)
    return _encode(
        {
            "helper_mode": "LOGIN",
            "provider": profile.provider,
            **validate_account_binding(case.binding, profile),
        }
    )


def retire_signin_public() -> None:
    """Called after original Root descendant retirement; one fixed public FIFO."""
    assert os.getresuid() == (0, 0, 0)
    with suppress(FileNotFoundError):  # The fixed DEVICE cell may not have been reached.
        Path("/run/brain/signin-public/SIGNIN_DEVICE.notice").unlink()


async def _respond_to_challenge(
    case: SignInCase,
    client: AttestSignInClient,
    connection: SignInConnection,
    event: ClientRelayEvent,
) -> bool:
    """Original second-session denial, followed by the one permitted public input."""
    try:
        second = await client.start(case.binding.account_id)
    except ControlWorkerError:
        second_refused = True
    else:
        await second.aclose()
        raise AssertionError("second original sign-in acquired the owned provider")
    if case.scenario == "SIGNIN_SUCCESS":
        await connection.code(PUBLIC_CODE)
    else:
        assert event.user_code == PUBLIC_DEVICE_CODE
        assert not event.needs_paste
        descriptor = os.open(
            "/run/brain/signin-public/SIGNIN_DEVICE.notice",
            os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
        )
        try:
            assert os.write(descriptor, _DEVICE_DONE) == len(_DEVICE_DONE)
        finally:
            closing, descriptor = descriptor, -1
            os.close(closing)
    return second_refused


async def _signin_guard_ready(ready: tuple[int, int, int] | None) -> None:
    """Same owned FD readiness protocol after the original client constructor."""
    if ready is not None:
        report, proceed, guarded_ns = ready
        packet = b"R" + guarded_ns.to_bytes(8, "big")
        assert os.write(report, packet) == len(packet)
        loop = asyncio.get_running_loop()
        observed: asyncio.Future[bytes] = loop.create_future()

        def available() -> None:
            if not observed.done():
                observed.set_result(os.read(proceed, 1))

        loop.add_reader(proceed, available)
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                assert await observed == b"G"
        finally:
            loop.remove_reader(proceed)
            closing, proceed = proceed, -1
            os.close(closing)


def _signin_terminal(case: SignInCase, terminal: ClientRelayEvent, *, second_refused: bool) -> None:
    if case.scenario in {"SIGNIN_SUCCESS", "SIGNIN_DEVICE"}:
        assert terminal.state is SignInState.VERIFYING
        assert terminal.reason is None
        assert second_refused
    elif case.scenario == "SIGNIN_PHISH":
        assert terminal.state is SignInState.FAILED
        assert terminal.reason == "URL_HOST_REFUSED"
    elif case.scenario == "SIGNIN_PASSWORD":
        assert terminal.state is SignInState.FAILED
        assert terminal.reason == "PASSWORD_PROMPT_REFUSED"
    else:
        assert terminal.state is SignInState.EXPIRED
        assert terminal.reason == "TTL"
    assert terminal.url is None
    assert terminal.user_code is None
    assert not terminal.needs_paste


async def signin_runner(
    case: SignInCase,
    *,
    clock_reads: dict[str, int],
    ready: tuple[int, int, int] | None = None,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    """Original client performs one fake login, ending at VERIFYING or denial only."""
    assert os.getresuid() == (1131, 1131, 1131)
    client = AttestSignInClient(
        ProviderId.CLAUDE_CLI,
        frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        cancel_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    await _signin_guard_ready(ready)
    clock = SystemClock()
    clock_reads["started_mono_ns"] = clock.monotonic_ns()
    clock_reads["before_run_utc_ns"] = clock.now_utc_ns()
    connection = await client.start(case.binding.account_id)
    states: list[str] = []
    public_results: list[dict[str, object]] = []
    terminal: ClientRelayEvent | None = None
    second_refused = False
    profile = case.profiles.for_peer(1131)
    assert profile.login is not None
    seconds = (
        (signin_ttl_ms(case) + FUNCTIONAL_JOURNAL_WAIT_MS) / 1000
        if case.scenario == SIGNIN_TTL_SCENARIO
        else FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    )
    try:
        async with asyncio.timeout(seconds):
            while True:
                event = await connection.receive()
                states.append(event.state.value)
                assert len(states) <= _MAX_EVENTS
                public_results.append(asdict(event))
                assert PUBLIC_CODE not in json.dumps(public_results)
                if event.state is SignInState.WAITING_USER and case.scenario in {
                    "SIGNIN_SUCCESS",
                    "SIGNIN_DEVICE",
                }:
                    second_refused = await _respond_to_challenge(case, client, connection, event)
                if event.state is SignInState.WAITING_USER and case.scenario == SIGNIN_TTL_SCENARIO:
                    assert "subject_wait_started_mono_ns" not in clock_reads
                    clock_reads["subject_wait_started_mono_ns"] = clock.monotonic_ns()
                    # The original relay task runs independently. It queues/sends its
                    # terminal after real cleanup; duplicate challenge events are suppressed.
                    # Keep the original client's frame wait30; receive again near real TTL.
                    subject_end_ns = (
                        clock_reads["started_mono_ns"] + signin_ttl_ms(case) * 1_000_000
                    )
                    await asyncio.sleep(
                        max(0, subject_end_ns - clock.monotonic_ns()) / 1_000_000_000
                    )
                    clock_reads["subject_wait_finished_mono_ns"] = clock.monotonic_ns()
                if event.state in {
                    SignInState.VERIFYING,
                    SignInState.FAILED,
                    SignInState.EXPIRED,
                    SignInState.CANCELLED,
                }:
                    terminal = event
                    break
    finally:
        await connection.aclose()
    clock_reads["after_run_utc_ns"] = clock.now_utc_ns()
    clock_reads["finished_mono_ns"] = clock.monotonic_ns()
    assert terminal is not None
    _signin_terminal(case, terminal, second_refused=second_refused)
    return {
        "result_type": "OriginalSignInRelay",
        "states": states,
        "terminal_state": terminal.state.value,
        "reason": terminal.reason,
        "clock": dict(clock_reads),
        "second_signin_refused": second_refused,
        "canary_or_account_ready": False,
    }, public_results
