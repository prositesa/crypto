"""Fixed actual OS Gate-read prerequisite, entered only by the existing Root role.

The real installed IMAGE publishes its channel policy. ServiceSpec drops the
actual Sbox/Core identities; Sbox serves the original unkeyed handler, whose
honest answer is NOT_READY(KEY_MISSING). This is no active-slot, checkpoint,
CP4, native financial or phase acceptance, and no secret/provider request occurs.
Root imports only this stdlib shell; application imports happen after UID drop.
"""

from __future__ import annotations

import asyncio
import json
import os
import select
import signal
import stat
import sys
import threading
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from types import ModuleType

COHORT = Path("/opt/sbox-bootstrap/core-source")
PACKAGE = Path("/opt/sbox-bootstrap/package")
RUNTIME = Path("/run/trader-sbox")
SOCKET = RUNTIME / "sbox.sock"
CAP = 65_536


def _emit(facts: dict[str, object]) -> None:
    sys.stdout.write(json.dumps(facts, sort_keys=True, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def _serve() -> None:
    assert (PACKAGE / "trader_safebox/sbx.py").is_file()
    from trader_safebox import sbx  # noqa: PLC0415 -- Actual locked P6 package, after UID1010 drop.
    from trader_safebox.vault.clock import SystemClock  # noqa: PLC0415

    assert os.getresuid() == (1010, 1010, 1010)
    assert os.getresgid() == (1010, 1010, 1010)
    assert os.getgroups() == []
    state = RUNTIME / "state"
    state.mkdir(mode=0o700)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda _number, _frame: stop.set())
    layout = sbx.Layout(
        state=state,
        local_run=RUNTIME,
        gate_address=str(SOCKET),
        root_address=str(RUNTIME / "root.sock"),
    )
    result: list[int] = []

    def serve() -> None:
        result.append(
            sbx.serve(
                layout,
                clock=SystemClock(),
                boot_id=sbx.read_boot_id(),
                stop=stop,
                seams=sbx.default_seams(),
            )
        )

    worker = threading.Thread(target=serve, name="original-unkeyed-gate")
    worker.start()
    try:
        # Original sbx writes status only after its real protected listeners start.
        # The existing outer role operation timer bounds this entire process.
        while not (SOCKET.exists() and (RUNTIME / "status.json").exists()):
            assert worker.is_alive(), "actual SafeBox handler ended before listening"
            stop.wait(0.02)
        info = SOCKET.stat(follow_symlinks=False)
        assert stat.S_ISSOCK(info.st_mode)
        assert info.st_uid == 1010
        assert stat.S_IMODE(info.st_mode) == 0o666
        _emit({"mode": "serve", "uid": list(os.getresuid()), "gid": list(os.getresgid())})
        worker.join()
    finally:
        stop.set()
        worker.join()
    assert result == [0]
    assert not SOCKET.exists()


async def _client(*, ordinary: bool) -> None:  # noqa: PLR0915 -- One real reader/profile lifetime across publication withdrawal.
    from tests.unit.config.support import valid_bootstrap  # noqa: PLC0415 -- Canonical public config DATA.
    from trader.adapters.base.sbox_verbs import (  # noqa: PLC0415
        GateReadRequest,
        LinkFailureError,
        LinkPhase,
        SboxGateReader,
        VerbRefusedError,
    )
    from trader.config.keys import EXEC_GATE_READ_TIMEOUT_MS  # noqa: PLC0415
    from trader.config.settings import build_settings  # noqa: PLC0415
    from trader.sys.service.sbox_channel import (  # noqa: PLC0415
        NativeImageChannelProfile,
        NativeReadOpener,
    )
    from trader_domain.canonical_json import canonical_bytes  # noqa: PLC0415
    from trader_domain.clock import SystemClock  # noqa: PLC0415
    from trader_domain.guard_wire import GateOutcomeKind, NotReadyReason  # noqa: PLC0415
    from trader_domain.venues import VenueId  # noqa: PLC0415

    uid = 1000 if ordinary else 1001
    assert os.getresuid() == (uid, uid, uid)
    assert os.getresgid() == (uid, uid, uid)
    assert os.getgroups() == []
    clock = SystemClock()
    settings = build_settings(valid_bootstrap())
    profile = NativeImageChannelProfile(settings, clock)
    opener = NativeReadOpener(clock, profile_source=profile, purpose="gate.read")
    reader = SboxGateReader(opener, clock)
    request = GateReadRequest(
        "p5-native-gate-read", VenueId.BINANCE, "USD_M", "BN-UM-R-OPEN-ORDERS", {}
    )

    def deadline() -> int:
        return clock.monotonic_ns() + settings.get(EXEC_GATE_READ_TIMEOUT_MS) * 1_000_000

    async def refused() -> None:
        try:
            await reader.read(request, deadline_ns=deadline())
        except LinkFailureError as error:
            refusal = error
        else:
            raise AssertionError("actual protected policy was not refused")
        assert refusal.phase is LinkPhase.CONNECT
        assert refusal.reason == "PROTOCOL"

    failure: BaseException | None = None
    try:
        if ordinary:
            await refused()
            _emit({"mode": "ordinary", "uid": list(os.getresuid()), "policy_read": "REFUSED"})
        else:
            answer = await reader.read(request, deadline_ns=deadline())
            assert answer.outcome is GateOutcomeKind.NOT_READY
            assert answer.not_ready is NotReadyReason.KEY_MISSING
            link = await opener.open(deadline_ns=deadline())
            try:
                try:
                    await link.send(canonical_bytes({"v": 1, "verb": "gate.write", "payload": {}}))
                except VerbRefusedError as error:
                    purpose_error = str(error)
                else:
                    raise AssertionError("read-purpose link accepted a write frame")
                assert purpose_error == "SBOX_READ_PURPOSE_REFUSED"
            finally:
                await link.close()
            _emit(
                {
                    "mode": "core",
                    "uid": list(os.getresuid()),
                    "outcome": answer.outcome.value,
                    "reason": answer.not_ready.value,
                    "wrong_purpose": "REFUSED_BEFORE_FRAME_SEND",
                }
            )
            # A public one-byte test barrier; not a key, slot or caller authority.
            # The SAME reader/profile stays alive across actual publisher.close.
            assert await asyncio.to_thread(os.read, 3, 1) == b"R"
            await refused()
            _emit({"mode": "revoked", "uid": list(os.getresuid()), "policy_read": "REFUSED"})
    except BaseException as error:  # noqa: BLE001 -- Preserve original operation and independent closes.
        failure = error
    errors = [] if failure is None else [failure]
    for close in (opener.close, profile.close):
        try:
            await close()
        except BaseException as error:  # noqa: BLE001 -- Both original owners must physically retire.
            errors.append(error)
    if errors:
        raise BaseExceptionGroup("native gate client retirement", errors)
    assert opener.release_ready
    assert profile.release_ready
    assert reader.connections == 0


def _active(timer: int) -> None:
    if select.select([timer], [], [], 0)[0]:
        raise RuntimeError("NATIVE_GATE_ORIGINAL_ROLE_DEADLINE_EXPIRED")


def _line(child: Any, timer: int, pending: bytearray) -> dict[str, object]:
    while b"\n" not in pending:
        _active(timer)
        ready, _, _ = select.select([timer, child.log_fd, child.pid_fd], [], [])
        _active(timer)
        if child.log_fd in ready:
            chunk = os.read(child.log_fd, CAP + 1)
            if not chunk:
                raise RuntimeError("NATIVE_GATE_CHILD_EOF:" + pending.decode(errors="replace"))
            pending.extend(chunk)
            if len(pending) > CAP:
                raise RuntimeError("NATIVE_GATE_CHILD_OUTPUT_LIMIT")
    raw, _, rest = pending.partition(b"\n")
    pending[:] = rest
    facts = json.loads(raw)
    assert isinstance(facts, dict)
    return cast("dict[str, object]", facts)


def _wait(child: Any, timer: int, pending: bytearray) -> int:
    log_open = True
    while True:
        _active(timer)
        found, status = os.waitpid(child.pid, os.WNOHANG)
        if found:
            assert found == child.pid
            return status
        watched = [timer, child.pid_fd, *([child.log_fd] if log_open else [])]
        ready, _, _ = select.select(watched, [], [])
        _active(timer)
        if child.log_fd in ready:
            chunk = os.read(child.log_fd, CAP + 1)
            pending.extend(chunk)
            assert len(pending) <= CAP
            log_open = bool(chunk)


def run_native_gate_controls(  # noqa: C901, PLR0912, PLR0915 -- Single original-timer native owner, independent retirement on every exit.
    image: ModuleType, app_python: Path, timer: int
) -> dict[str, object]:
    """Borrow actual installed IMAGE/outer timer; no Root app import or new budget."""
    assert os.getresuid() == (0, 0, 0)
    assert os.getresgid() == (0, 0, 0)
    _active(timer)
    lease = publisher = None
    kernel: Any = None
    children: list[Any] = []
    reaped: set[int] = set()
    read_fd = write_fd = -1
    script = str(COHORT / "tests/unit/service/paper_gate_native_controls.py")

    def start(role: str, mode: str, incoming: int | None = None) -> Any:
        argv = (str(app_python), "-I", "-B", script, mode)
        if role == "ordinary":
            # Actual ordinary negative UID, not a manufactured ServiceSpec identity.
            command = (
                "/usr/bin/setpriv",
                "--reuid=1000",
                "--regid=1000",
                "--clear-groups",
                "--no-new-privs",
                "--bounding-set=-all",
                "--inh-caps=-all",
                "--ambient-caps=-all",
                "--",
                *argv,
            )
            environment = kernel.ServiceSpec("core", argv, Path("/")).environment()
        else:
            spec = kernel.ServiceSpec(role, argv, Path("/"))
            command, environment = spec.command(), spec.environment()
        child = kernel._fork_exec(command, Path("/"), environment, incoming, track_pidfd=True)
        assert child.pid_fd is not None
        children.append(child)
        return child

    failure: BaseException | None = None
    result: dict[str, object] = {}
    try:
        image._prepare_role("vps")
        lease = image._role_live("vps")
        kernel = image.load_kernel()
        publisher = image._ImageChannelPolicy(kernel)
        read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
        publisher.publish()
        server = start("sbox", "serve")
        server_facts = _line(server, timer, bytearray())
        assert server_facts == {
            "mode": "serve",
            "uid": [1010] * 3,
            "gid": [1010] * 3,
        }
        ordinary = start("ordinary", "ordinary")
        pending = bytearray()
        ordinary_facts = _line(ordinary, timer, pending)
        assert ordinary_facts == {
            "mode": "ordinary",
            "uid": [1000] * 3,
            "policy_read": "REFUSED",
        }
        status = _wait(ordinary, timer, pending)
        reaped.add(ordinary.pid)
        assert status == 0, pending.decode(errors="replace")
        core = start("core", "core", read_fd)
        os.close(read_fd)
        read_fd = -1
        pending = bytearray()
        positive = _line(core, timer, pending)
        assert positive == {
            "mode": "core",
            "uid": [1001] * 3,
            "outcome": "NOT_READY",
            "reason": "KEY_MISSING",
            "wrong_purpose": "REFUSED_BEFORE_FRAME_SEND",
        }
        publisher.close()
        assert not Path("/run/trader-sbox-channel/policy.json").exists()
        assert os.write(write_fd, b"R") == 1
        revoked = _line(core, timer, pending)
        assert revoked == {"mode": "revoked", "uid": [1001] * 3, "policy_read": "REFUSED"}
        status = _wait(core, timer, pending)
        reaped.add(core.pid)
        assert status == 0, pending.decode(errors="replace")
        signal.pidfd_send_signal(server.pid_fd, signal.SIGTERM)
        status = _wait(server, timer, bytearray())
        reaped.add(server.pid)
        assert status == 0
        result = {
            "server": server_facts,
            "ordinary": ordinary_facts,
            "core": positive,
            "revoked": revoked,
        }
    except BaseException as error:  # noqa: BLE001 -- Original failure survives all independent retirement attempts.
        failure = error
    finally:
        errors: list[BaseException] = []
        for child in children:
            if child.pid not in reaped:
                try:
                    with suppress(ProcessLookupError):
                        signal.pidfd_send_signal(child.pid_fd, signal.SIGTERM)
                    _wait(child, timer, bytearray())
                except BaseException as error:  # noqa: BLE001 -- Outer original owner retains any unresolved child.
                    errors.append(error)
            for fd in (child.log_fd, child.pid_fd):
                try:
                    os.close(fd)
                except OSError as error:
                    errors.append(error)
        for fd in (read_fd, write_fd):
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError as error:
                    errors.append(error)
        for owner in (publisher, lease):
            if owner is None:
                continue
            try:
                owner.close()
            except BaseException as error:  # noqa: BLE001 -- Independent actual native publisher/Role retirement.
                errors.append(error)
        if errors:
            raise BaseExceptionGroup(
                "native gate control retirement unconfirmed",
                ([] if failure is None else [failure]) + errors,
            )
    if failure is not None:
        raise failure
    return result


def main() -> None:
    assert len(sys.argv) == 2
    mode = sys.argv[1]
    assert mode in {"serve", "core", "ordinary"}
    if mode == "serve":
        sys.path.insert(0, str(PACKAGE))
        _serve()
    else:
        sys.path[:0] = [str(COHORT / "src"), str(COHORT)]
        asyncio.run(_client(ordinary=mode == "ordinary"))


if __name__ == "__main__":
    main()
