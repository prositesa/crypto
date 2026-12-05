"""Fixed keyed native Gate component; no product initialization, slot or LIVE grant.

The existing installed-Role owns every process/prefix/deadline. Only UID1010
opens a real synthetic FileVault and signs toward a TLS loopback. Core's raw
endpoint control is distinct from SignedVenueClient, whose real lock stays shut.
Root imports this stdlib shell only; App imports occur after actual UID drop.
"""

from __future__ import annotations

import asyncio
import base64
import errno
import hashlib
import hmac
import importlib.util
import io
import json
import logging
import os
import signal
import socket
import struct
import sys
from contextlib import ExitStack, redirect_stderr, redirect_stdout, suppress
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import parse_qsl, quote

if TYPE_CHECKING:
    from types import ModuleType

COHORT = Path("/opt/sbox-bootstrap/core-source")
RUNTIME = Path("/run/trader-sbox")
SOCKET = RUNTIME / "sbox.sock"
STATE = RUNTIME / "keyed-state"
VAULT = STATE / "vault"
CAP = 65_536
_PEER = struct.Struct("3i")
# Existing H3 public test values, never provider credentials.
CANARY_SECRET = b"H3CANARYsecret-5b1f0e9d7c3a"
CANARY_API = "H3CANARYapikey5b1f0e9d7c3a01"
CANARY_PHRASE = "H3CANARYphrase5b1f0e9d"


def encoded_forms(value: bytes) -> tuple[str, ...]:
    """Reuse the original H3 raw/hex/percent/base64 alignment oracle."""
    forms = {value.hex(), value.hex().upper(), quote(value, safe="")}
    with suppress(UnicodeDecodeError):
        forms.add(value.decode("utf-8"))
    for pad in range(3):
        first = -(-pad // 3)
        last = (pad + len(value)) // 3
        for encoder in (base64.b64encode, base64.urlsafe_b64encode):
            encoded = encoder(bytes(pad) + value).decode("ascii")
            forms.add(encoded[4 * first : 4 * last])
    return tuple(sorted(form for form in forms if form))


def _absent(data: bytes | str) -> None:
    text = data.decode("latin-1") if isinstance(data, bytes) else data
    assert not any(
        form in text
        for value in (CANARY_SECRET, CANARY_API.encode(), CANARY_PHRASE.encode())
        for form in encoded_forms(value)
    ), "H3_NATIVE_CANARY_LEAK"


def _emit(facts: dict[str, object]) -> None:
    text = json.dumps(facts, sort_keys=True, separators=(",", ":"))
    _absent(text)
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _identity(uid: int) -> None:
    assert os.getresuid() == (uid, uid, uid)
    assert os.getresgid() == (uid, uid, uid)
    assert os.getgroups() == []
    for name in ("cmdline", "environ"):
        _absent((Path("/proc/self") / name).read_bytes())


def _request(number: int) -> Any:
    from trader_domain.guard_wire import WriteRequest  # noqa: PLC0415 -- Core uses only the public L0 mirror.
    from trader_domain.venues import VenueId  # noqa: PLC0415

    cid = "clsL01" + ("0" * 24) + f"{number:02d}"
    return WriteRequest(
        request_id=f"H3-NATIVE-{number}",
        venue=VenueId.BINANCE,
        segment="USD_M",
        endpoint_id="BN-UM-ORDER-NEW",
        client_id=cid,
        intent_id=None,
        envelope=None,
        params={
            "symbol": "BTCUSDT",
            "side": "SELL",
            "type": "MARKET",
            "quantity": "0.001",
            "reduceOnly": "true",
            "newClientOrderId": cid,
            "selfTradePreventionMode": "EXPIRE_MAKER",
        },
    )


def _frame(payload: object, verb: str = "gate.write") -> bytes:
    from trader_domain.canonical_json import canonical_bytes  # noqa: PLC0415

    body = canonical_bytes({"v": 1, "verb": verb, "payload": payload})
    return len(body).to_bytes(4, "big") + body


def _ask(data: bytes, *, timeout_s: float, closed: bool = False) -> dict[str, Any] | None:
    from trader_domain.clock import SystemClock  # noqa: PLC0415 -- Only a real native client enters this operation.

    clock = SystemClock()
    previous = clock.monotonic_ns()
    deadline = previous + int(timeout_s * 1_000_000_000)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:

        def bounded() -> None:
            nonlocal previous
            current = clock.monotonic_ns()
            assert previous <= current < deadline, "H3_NATIVE_FRAME_DEADLINE"
            previous = current
            channel.settimeout((deadline - current) / 1_000_000_000)

        bounded()
        channel.connect(str(SOCKET))
        _pid, uid, _gid = _PEER.unpack(
            channel.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _PEER.size)
        )
        assert uid == 1010
        try:
            bounded()
            channel.sendall(data)

            def exact(count: int) -> bytes:
                found = bytearray()
                while len(found) < count:
                    bounded()
                    part = channel.recv(count - len(found))
                    if not part:
                        raise EOFError  # noqa: TRY301 -- EOF is the actual socket boundary, never a successful reply.
                    found.extend(part)
                return bytes(found)

            size = int.from_bytes(exact(4), "big")
            assert 0 < size <= CAP
            raw = exact(size)
        except (EOFError, ConnectionResetError, BrokenPipeError):
            assert closed, "H3_NATIVE_VALID_FRAME_CLOSED"
            return None
        assert not closed, "H3_NATIVE_REFUSED_FRAME_ANSWERED"
        _absent(raw)
        answer = json.loads(raw)
        assert type(answer) is dict
        assert set(answer) == {"v", "verb", "payload"}
        return cast("dict[str, Any]", answer)


def _vault_denied() -> None:
    refused_errno = None
    try:
        descriptor = os.open(VAULT / "vault.tv1", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except PermissionError as error:
        refused_errno = error.errno
    else:
        os.close(descriptor)
        raise AssertionError("H3_NATIVE_PRIVATE_VAULT_READABLE")
    assert refused_errno == errno.EACCES


async def _core() -> None:  # noqa: PLR0915 -- Keep the actual metadata owner across the closed finite request schedule.
    from dataclasses import replace  # noqa: PLC0415

    from tests.unit.config.support import valid_bootstrap  # noqa: PLC0415
    from trader.adapters.base.sbox_client import ClientRefusedError, SignedVenueClient  # noqa: PLC0415
    from trader.config.keys import EXEC_GATE_WRITE_TIMEOUT_MS  # noqa: PLC0415
    from trader.config.settings import build_settings  # noqa: PLC0415
    from trader.sys.service.sbox_channel import (  # noqa: PLC0415
        NativeGateWriteProfile,
        NativeImageChannelProfile,
    )
    from trader_domain.canonical_json import loads_strict  # noqa: PLC0415
    from trader_domain.clock import SystemClock  # noqa: PLC0415
    from trader_domain.guard_wire import encode  # noqa: PLC0415

    _identity(1001)
    _vault_denied()
    clock = SystemClock()
    settings = build_settings(valid_bootstrap())
    metadata = NativeImageChannelProfile(settings, clock)
    profile = NativeGateWriteProfile(settings, clock, metadata=metadata)
    client = SignedVenueClient(clock, profile_source=profile, live_lock=None)
    timeout_s = settings.get(EXEC_GATE_WRITE_TIMEOUT_MS) / 1000
    due = clock.monotonic_ns() + int(timeout_s * 1_000_000_000)
    try:
        try:
            await client.write(_request(90), send_by_ns=due, deadline_ns=due)
        except ClientRefusedError as error:
            lock_error = str(error)
        else:
            raise AssertionError("H3_NATIVE_SOFTWARE_LOCK_OPENED")
        assert lock_error == "SBOX_SOFTWARE_LOCK_MISSING"
        positive = _request(1)
        answer = _ask(_frame(loads_strict(encode(positive))), timeout_s=timeout_s)
        assert answer is not None
        assert answer["verb"] == "gate.write"
        assert answer["payload"]["request_id"] == positive.request_id
        assert answer["payload"]["outcome"] == "SENT"
        assert answer["payload"]["sent"]["status"] == 200
        attacks = {}
        for name, request in (
            ("envelope", replace(_request(2), segment="COIN_M")),
            (
                "smuggled_auth",
                replace(_request(3), params={**_request(3).params, "timestamp": "1"}),
            ),
        ):
            refused = _ask(_frame(loads_strict(encode(request))), timeout_s=timeout_s)
            assert refused is not None
            assert refused["payload"]["outcome"] == "REFUSED"
            assert refused["payload"]["refusal"]["code"] == "GUARD.ALLOWLIST"
            attacks[name] = "GUARD.ALLOWLIST"
        read_attack = {
            "request_id": "H3-NATIVE-READ-WRITE",
            "venue": "BINANCE",
            "segment": "USD_M",
            "read_id": "BN-UM-ORDER-NEW",
            "params": {},
        }
        refused = _ask(_frame(read_attack, "gate.read"), timeout_s=timeout_s)
        assert refused is not None
        assert refused["verb"] == "gate.read"
        assert refused["payload"]["outcome"] == "REFUSED"
        assert refused["payload"]["refusal"]["code"] == "GUARD.ALLOWLIST"
        attacks["write_as_read"] = "GUARD.ALLOWLIST"
        raw = _frame(loads_strict(encode(_request(4))))
        body = raw[4:].replace(b'"symbol":"BTCUSDT"', b'"symbol":"\\u0042TCUSDT"')
        assert body != raw[4:]
        assert _ask(len(body).to_bytes(4, "big") + body, timeout_s=timeout_s, closed=True) is None
        attacks["noncanonical_unicode"] = "CLOSED_NONCANONICAL"
        assert _ask((CAP + 1).to_bytes(4, "big"), timeout_s=timeout_s, closed=True) is None
        attacks["oversize"] = "CLOSED_FRAME_CAP"
        _emit(
            {
                "mode": "core-keyed",
                "uid": list(os.getresuid()),
                "positive": "SENT_200",
                "software_lock": "SBOX_SOFTWARE_LOCK_MISSING",
                "attacks": attacks,
                "vault_read": "EACCES",
                "process_canary": "ABSENT",
            }
        )
    finally:
        await metadata.close()
    assert metadata.release_ready


def _negative(uid: int) -> None:
    from tests.unit.config.support import valid_bootstrap  # noqa: PLC0415
    from trader.config.keys import EXEC_GATE_WRITE_TIMEOUT_MS  # noqa: PLC0415
    from trader.config.settings import build_settings  # noqa: PLC0415
    from trader_domain.canonical_json import loads_strict  # noqa: PLC0415
    from trader_domain.guard_wire import encode  # noqa: PLC0415

    _identity(uid)
    _vault_denied()
    timeout_s = build_settings(valid_bootstrap()).get(EXEC_GATE_WRITE_TIMEOUT_MS) / 1000
    assert (
        _ask(
            _frame(loads_strict(encode(_request(10 if uid == 1012 else 11)))),
            timeout_s=timeout_s,
            closed=True,
        )
        is None
    )
    _emit(
        {
            "mode": "uid-negative",
            "uid": list(os.getresuid()),
            "socket": "CLOSED_AT_ACCEPT",
            "vault_read": "EACCES",
            "process_canary": "ABSENT",
        }
    )


def _serve() -> None:  # noqa: PLR0915 -- One actual key/IO/journal owner, no granted health flags.
    import shutil  # noqa: PLC0415 -- Only the actual UID1010 fixture retires its own temporary vault.

    from tests.safebox.gate.loopback import HttpsFake, Seen, json_answer, make_certs  # noqa: PLC0415
    from trader_safebox import sbx  # noqa: PLC0415
    from trader_safebox.gate.clock import ExchangeClocks  # noqa: PLC0415
    from trader_safebox.gate.http import Connector, egress, rehearsal_origins  # noqa: PLC0415
    from trader_safebox.gate.journal import Journal, StatusKind  # noqa: PLC0415
    from trader_safebox.gate.relay import Relay, serve_sbox  # noqa: PLC0415
    from trader_safebox.gate.senders import (  # noqa: PLC0415
        GateDispatcher,
        Nonces,
        SignedReader,
        VaultKeys,
        read_pool,
        write_pool,
    )
    from trader_safebox.gate.server import (  # noqa: PLC0415
        GateWrite,
        Listener,
        NoView,
        RiskIncreasingRefused,
        UnreachableVenues,
        protect,
    )
    from trader_safebox.gate.timeprobe import TimeProbe  # noqa: PLC0415
    from trader_safebox.gate.verbs import GateRead  # noqa: PLC0415
    from trader_safebox.gate.weight import RateBook, WeightBook  # noqa: PLC0415
    from trader_safebox.ledger import Ledger, LedgerKind  # noqa: PLC0415
    from trader_safebox.vault.clock import SystemClock  # noqa: PLC0415
    from trader_safebox.vault.filekeys import FileKeys  # noqa: PLC0415
    from trader_safebox.vault.filevault import FileVault  # noqa: PLC0415
    from trader_safebox.vault.keys import KeyManager  # noqa: PLC0415
    from trader_safebox.vault.secret import Secret  # noqa: PLC0415
    from trader_safebox.vault.subkeys import derive  # noqa: PLC0415
    from trader_safebox.vault.vaultkey import VaultKey  # noqa: PLC0415
    from trader_safebox.wire import Venue  # noqa: PLC0415

    _identity(1010)
    STATE.mkdir(mode=0o700)
    VAULT.mkdir(mode=0o700)
    clock = SystemClock()
    boot = sbx.read_boot_id()
    master = VaultKey.generate()
    try:
        roles = FileKeys(derive(master), None, ())
    finally:
        master.wipe()
    vault = FileVault.create(
        str(VAULT), roles, expected_uid=1010, namespace="trader-h3-native", clock=clock
    )
    with Secret(CANARY_API.encode()) as api, Secret(CANARY_SECRET) as secret:
        vault.batch(
            expected_generation=vault.generation(),
            stores=(("key_binance_keyid", api), ("key_binance_secret", secret)),
            deletes=(),
        )
    keys = VaultKeys(KeyManager(vault, clock), hmac_venues=frozenset({Venue.BINANCE}))
    output = io.StringIO()
    log = logging.StreamHandler(output)
    root_log = logging.getLogger()
    old_level = root_log.level
    root_log.addHandler(log)
    root_log.setLevel(logging.DEBUG)
    posts: list[Seen] = []
    time_reads: list[int] = []

    def answer(seen: Seen) -> tuple[int, list[tuple[str, str]], bytes]:
        if seen.method == "GET" and seen.path == "/fapi/v1/time":
            time_reads.append(seen.at_ns)
            return json_answer({"serverTime": clock.now_utc_ns() // 1_000_000})
        assert (seen.method, seen.path) == ("POST", "/fapi/v1/order")
        assert seen.header("X-MBX-APIKEY") == CANARY_API
        signed_bytes = seen.query.encode("ascii") + seen.body
        fields = dict(parse_qsl(signed_bytes.decode("ascii")))
        signature = fields.pop("signature")
        unsigned, separator, actual = signed_bytes.rpartition(b"&signature=")
        assert separator
        assert actual.decode() == signature
        assert hmac.compare_digest(
            hmac.new(CANARY_SECRET, unsigned, hashlib.sha256).hexdigest(), signature
        )
        assert fields["reduceOnly"] == "true"
        assert fields["newClientOrderId"] == "clsL01" + "0" * 24 + "01"
        assert abs(int(fields["timestamp"]) - clock.now_utc_ns() // 1_000_000) <= 5000
        posts.append(seen)
        return json_answer({"orderId": 1, "status": "NEW"})

    ledger = Ledger(STATE / "sbox.db", clock=clock)
    ledger.start_run(boot_id=boot)
    journal_dir = STATE / "journal"
    journal_dir.mkdir(mode=0o700)
    journal = Journal(journal_dir, boot_id=boot, clock=clock)
    clean = False
    try:
        with ExitStack() as stack:
            server = HttpsFake(make_certs(STATE / "tls"), answer)
            stack.callback(server.stop)
            origins = rehearsal_origins(
                {
                    host: ("127.0.0.1", server.port)
                    for names in egress().hosts.values()
                    for host in names
                }
            )
            connector = Connector(
                context=make_client_context(STATE / "tls/ca.pem"), origins=origins, clock=clock
            )
            writes, reads = write_pool(), read_pool()
            stack.callback(reads.stop)
            stack.callback(writes.stop)
            nonces, weights = Nonces(), WeightBook()
            dispatcher = GateDispatcher(
                keys=keys, opener=connector, spares=None, pool=writes, nonces=nonces
            )
            probe = TimeProbe(
                opener=connector, pool=reads, weights=weights, events=ledger, clock=clock
            )
            clocks = ExchangeClocks(clock, probe)
            probe.attach(clocks)
            pipeline = GateWrite(
                journal=journal,
                clocks=clocks,
                weights=weights,
                rates=RateBook(),
                guard=RiskIncreasingRefused(),
                dispatcher=dispatcher,
                view=NoView(),
                events=ledger,
                clock=clock,
            )
            reader = SignedReader(keys=keys, opener=connector, pool=reads, nonces=nonces)
            gate_read = GateRead(
                clocks=clocks, weights=weights, reader=reader, events=ledger, clock=clock
            )
            listener = Listener(
                "sbox.sock",
                str(SOCKET),
                handler=serve_sbox(pipeline, Relay(), clock, {"gate.read": gate_read}),
                events=ledger,
                clock=clock,
                mode=0o666,
                peer_auth="uid",
            )
            listener.start(protect(journal, UnreachableVenues()))
            stack.callback(listener.stop)
            _emit({"mode": "serve-keyed", "uid": list(os.getresuid()), "gid": list(os.getresgid())})
            with redirect_stdout(output), redirect_stderr(output):
                assert os.read(3, 1) == b"F"
            listener.stop()
            assert len(posts) == 1
            assert time_reads
            assert journal.status("clsL01" + "0" * 24 + "01", boot).kind is StatusKind.SENT
            ledger.verify()
            refused = ledger.rows(LedgerKind.SECURITY_EVENT)
            refused_uids: list[int] = []
            for _key, facts in refused:
                uid = facts["uid"]
                assert type(uid) is int
                refused_uids.append(uid)
            assert sorted(refused_uids) == [1000, 1012]
            assert all(row[1]["reason"] == "PEER_REFUSED_AT_ACCEPT" for row in refused)
            journal.sync()
        clean = True
    finally:
        journal.close()
        ledger.stop_run(clean=clean)
        ledger.close()
        keys.drop(Venue.BINANCE)
        root_log.removeHandler(log)
        root_log.setLevel(old_level)
    _absent(output.getvalue())
    # Ciphertext/header/log/journal inspection is after every real IO owner retired.
    for path in STATE.rglob("*"):
        if path.is_file():
            _absent(path.read_bytes())
    # FileVault's durable backup aliases are legitimate hard links. Retire only
    # this fresh fixture vault, after every original IO/key/canary check, while
    # still inside Role180; Root's generic nlink==1/2s retirement stays unchanged.
    state_fd = os.open(STATE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        shutil.rmtree("vault", dir_fd=state_fd)
    finally:
        os.close(state_fd)
    _emit(
        {
            "mode": "complete-keyed",
            "posts": 1,
            "signed": "VERIFIED",
            "time": "PROBED",
            "journal": "SENT",
            "audit": "VERIFIED",
            "forbidden_uids": [1000, 1012],
            "canary": "ABSENT",
        }
    )


def make_client_context(ca: Path) -> Any:
    import ssl  # noqa: PLC0415 -- Only native UID1010 creates TLS state.

    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=str(ca))
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def run_native_gate_controls(  # noqa: C901, PLR0912, PLR0915 -- Original single native child/pidfd/Role lifetime, independent physical retirement.
    image: ModuleType, app_python: Path, timer: int
) -> dict[str, object]:
    """The same actual Role/pidfd owners and timer; no secondary Root workflow."""
    assert os.getresuid() == (0, 0, 0)
    assert os.getresgid() == (0, 0, 0)
    original_path = COHORT / "tests/unit/service/paper_gate_native_controls.py"
    spec = importlib.util.spec_from_file_location("_h3_original_gate_lifetime", original_path)
    assert spec is not None
    assert spec.loader is not None
    original = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(original)
    original._active(timer)
    lease = publisher = None
    kernel: Any = None
    children: list[Any] = []
    reaped: set[int] = set()
    read_fd = write_fd = -1
    script = str(COHORT / "tests/unit/service/paper_gate_native_write_controls.py")

    def start(role: str, mode: str, incoming: int | None = None) -> Any:
        argv = (str(app_python), "-I", "-B", script, mode)
        if role in {"ordinary", "adversary"}:
            uid = 1000 if role == "ordinary" else 1012
            command = (
                "/usr/bin/setpriv",
                f"--reuid={uid}",
                f"--regid={uid}",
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
            role_spec = kernel.ServiceSpec(role, argv, Path("/"))
            command, environment = role_spec.command(), role_spec.environment()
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
        publisher.publish()
        read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
        server = start("sbox", "serve", read_fd)
        os.close(read_fd)
        read_fd = -1
        pending = bytearray()
        result["server"] = original._line(server, timer, pending)
        for role, mode in (("core", "core"), ("ordinary", "ordinary"), ("adversary", "adversary")):
            child = start(role, mode)
            remaining = bytearray()
            result[mode] = original._line(child, timer, remaining)
            status = original._wait(child, timer, remaining)
            reaped.add(child.pid)
            assert status == 0
            _absent(bytes(remaining))
        assert os.write(write_fd, b"F") == 1
        result["complete"] = original._line(server, timer, pending)
        status = original._wait(server, timer, pending)
        reaped.add(server.pid)
        assert status == 0
        _absent(bytes(pending))
        assert not SOCKET.exists()
    except BaseException as error:  # noqa: BLE001 -- Preserve first failure and independently retire owned resources.
        failure = error
    finally:
        errors: list[BaseException] = []
        for child in children:
            if child.pid not in reaped:
                try:
                    with suppress(ProcessLookupError):
                        signal.pidfd_send_signal(child.pid_fd, signal.SIGTERM)
                    original._wait(child, timer, bytearray())
                except BaseException as error:  # noqa: BLE001 -- No unresolved real child is forgotten.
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
            if owner is not None:
                try:
                    owner.close()
                except BaseException as error:  # noqa: BLE001 -- Independent original publisher and Role retirement.
                    errors.append(error)
        if errors:
            raise BaseExceptionGroup(
                "native keyed gate retirement", ([] if failure is None else [failure]) + errors
            )
    if failure is not None:
        raise failure
    return result


def main() -> None:
    assert len(sys.argv) == 2
    assert sys.argv[1] in {"serve", "core", "ordinary", "adversary"}
    sys.path[:0] = [str(COHORT / "src"), str(COHORT)]
    mode = sys.argv[1]
    if mode == "serve":
        _serve()
    elif mode == "core":
        asyncio.run(_core())
    else:
        _negative(1000 if mode == "ordinary" else 1012)


if __name__ == "__main__":
    main()
