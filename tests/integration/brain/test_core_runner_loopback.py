"""B7 loopback: the actual Core BrainServer with fake runner processes of real kernel UIDs.

The governed Linux gate's test UID broker (scripts/linux_uid_peer_fixture.py) starts
each fake runner as a fixed native UID; it can connect only to an abstract
``si5-peer`` endpoint. So the SAME started BrainServer's accept callback also serves
that endpoint beside its owned pathname listener: after the kernel accept every step
is the production path, and the peer uid is the kernel's SO_PEERCRED read by the
production ``_brain_peer``. No uid, group or credential is substituted anywhere here.

A missing native ``brainrun`` group REFUSES the production factory; this test never
creates, maps or fakes it, and the pathname listener uses this process's own gid
(not brainrun). Cross-container peer identity (trader-vps Core to the trader-brain
runners, uids 1131-1139 across user namespaces) and the IMAGE brainrun mapping stay
OPEN for B10/IMAGE acceptance: this is not B10, RouterOS or IMAGE evidence.
"""

import asyncio
import grp
import os
import signal
import socket
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import pytest
from scripts.linux_uid_peer_fixture import Sender, start_sender

from tests.unit.brain import record_builders as old
from tests.unit.brain.pack_builders import ACCOUNT
from tests.unit.brain.test_admin import action, enable_through_admin
from tests.unit.brain.test_budget import P, enabled
from tests.unit.brain.test_runtime import TREE, activation, answer, hello, owner, probe
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Explicit real STATUS context fixture; not native CLI proof.
)
from tests.unit.service.test_app import make_ports, settings_at
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import (
    RUNNER_UID_OF,
    BrainRuntime,
    RuntimeRefusedError,
    Session,
    _StatusPhase,
)
from trader.sys.service import brain
from trader.sys.service import server as native
from trader_domain import brain_adminwire as aw
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    BrainAdminRecordV2,
    DayAnchorRecord,
    ProviderBookState,
    ProviderStateRecord,
    SecurityEventKind,
    SecurityEventRecord,
)
from trader_domain.brain_wire import (
    MAX_FRAME_BYTES,
    AccountStatusReportV1,
    LinkFrame,
    LinkVerb,
    ProviderStatusReport,
    SignInEvent,
    SignInState,
    WireModel,
    encode_frame,
)
from trader_domain.clock import ManualClock

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux SO_PEERCRED prerequisite")

SRC = Path(__file__).resolve().parents[3] / "src"
ROOT = SRC.parent
REFUSED = SecurityEventKind.PEER_REFUSED
FRAME = SecurityEventKind.FRAME_REFUSED


@dataclass(frozen=True, slots=True)
class Core:
    server: native.BrainServer
    runtime: BrainRuntime
    journal: BrainJournal
    clock: ManualClock
    status_owner: status_data.StatusOwnerData | None = None


def frame(verb: LinkVerb, body: WireModel) -> bytes:
    return encode_frame(LinkFrame(verb, body))


HELLO = frame(LinkVerb.HELLO, hello())


def status(clock: ManualClock) -> ProviderStatusReport:
    return ProviderStatusReport(
        provider_id=P,
        account_id=ACCOUNT,
        installed=True,
        cli_version="2.1.292",
        tree_sha256=TREE,
        version_ok=True,
        signed_in=True,
        auth_method="oauth",
        reason=None,
        observed_utc_ns=clock.now_utc_ns(),
    )


def security(journal: BrainJournal) -> list[tuple[SecurityEventKind, int | None, object]]:
    return [
        (entry.record.event, entry.record.peer_uid, entry.record.provider_id)
        for entry in journal.replay()
        if type(entry.record) is SecurityEventRecord
    ]


async def until(predicate: Callable[[], bool], polls: int = 500) -> None:
    """Bounded 10 ms polls of Core-owned state; no event exists for a journal append."""
    for _ in range(polls):
        if predicate():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("the expected Core state was not reached")


@asynccontextmanager
async def core(tmp_path: Path, *, status_root: Path | None = None) -> AsyncIterator[Core]:
    endpoint = tmp_path / "endpoint"
    endpoint.mkdir(mode=0o710)
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        # Synthetic HUMAN history and release pin of the unit owners; no provider exists.
        if status_root is None:
            enabled(journal, clock)
            activation(journal, clock)
        runtime = owner(journal, clock)
        async with AsyncExitStack() as entered:
            status_owner = None
            if status_root is not None:
                status_owner = await entered.enter_async_context(
                    status_data.owned_runtime(runtime, status_root, tmp_path)
                )
            server = native.BrainServer(
                runtime, path=endpoint / "brain.sock", socket_gid=os.getegid()
            )
            await server.start()
            await runtime.start()
            try:
                yield Core(server, runtime, journal, clock, status_owner)
            finally:
                await runtime.close()
                await server.close()
        assert not (endpoint / "brain.sock").exists()


@asynccontextmanager
async def kernel_runner(
    server: native.BrainServer,
    uid: int,
    data: bytes,
    later: Sequence[tuple[float, bytes]] = (),
) -> AsyncIterator[None]:
    """A fake runner process whose uid the kernel attests; it writes and never reads."""
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    address = "\0si5-peer-" + uuid.uuid4().hex
    listener.bind(address)
    listener.listen(1)
    # The production BrainServer accept callback behind a real kernel accept().
    endpoint = await asyncio.start_unix_server(server._accept, sock=listener)
    sender: Sender | None = None
    try:
        sender = await asyncio.to_thread(
            start_sender, uid, address, data, later, 0, finish_write=False
        )
        await asyncio.to_thread(sender.ready)
        yield
    finally:
        endpoint.close()
        if sender is not None:
            await asyncio.to_thread(sender.close)


@pytest.mark.parametrize("uid", [0, 1000, 1002, 65534])
def test_kernel_uid_outside_the_runner_table_is_refused_before_hello(
    tmp_path: Path, uid: int
) -> None:
    assert uid not in RUNNER_UID_OF.values()

    async def run() -> None:
        async with core(tmp_path) as c, kernel_runner(c.server, uid, HELLO):
            await until(lambda: bool(security(c.journal)))
            # Refused on the kernel uid alone: no provider read, no HELLO decoded or echoed.
            assert security(c.journal) == [(REFUSED, uid, None)]
            assert not c.runtime._sessions

    asyncio.run(run())


def test_second_connection_from_the_same_runner_uid_is_refused_while_the_first_holds(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with core(tmp_path) as c, kernel_runner(c.server, RUNNER_UID_OF[P], HELLO):
            await until(lambda: P in c.runtime._sessions)
            first = c.runtime._sessions[P]
            assert first.peer_uid == RUNNER_UID_OF[P] == 1131
            async with kernel_runner(c.server, 1131, HELLO):
                await until(lambda: bool(security(c.journal)))
                assert security(c.journal) == [(REFUSED, 1131, None)]
                assert c.runtime._sessions[P] is first

    asyncio.run(run())


def test_runner_uid_of_another_provider_cannot_claim_this_provider(tmp_path: Path) -> None:
    async def run() -> None:
        async with core(tmp_path) as c, kernel_runner(c.server, 1139, HELLO):
            await until(lambda: len(security(c.journal)) == 2)
            assert security(c.journal) == [(REFUSED, 1139, P), (FRAME, 1139, None)]
            assert not c.runtime._sessions

    asyncio.run(run())


async def complete_status_data(c: Core, account: str, current: Session) -> None:
    """Original publisher/receipt on this kernel session; no STATUS transport/CLI proof."""
    status_owner = c.status_owner
    assert status_owner is not None
    reply = status_owner.controller.handle(action(AdminVerb.SIGNIN_START, account=account))
    assert type(reply) is aw.AdminActionStateV2
    sid = reply.session_id
    assert sid is not None
    verifying = SignInEvent(
        session_id=sid,
        provider_id=P,
        account_id=account,
        state=SignInState.VERIFYING,
        url=None,
        user_code=None,
        needs_paste=False,
        expires_utc_ns=None,
        reason=None,
    )
    c.runtime.signin_event(current, verifying)
    intent = c.runtime.pending_status(current, sid)
    assert intent is not None
    status_owner.publisher.check_status(intent)
    # Observe actual original send completion; never donate an exchange phase.
    await until(lambda: c.runtime._status_exchanges[sid].phase is _StatusPhase.SENT)
    c.runtime.account_status(
        current,
        AccountStatusReportV1(
            operation_version=1,
            session_id=sid,
            operation_id=intent.operation_id,
            context_sha256=intent.context_sha256,
            provider_id=P,
            account_id=account,
            installed=True,
            cli_version=current.hello.cli_version,
            tree_sha256=current.hello.tree_sha256,
            version_ok=True,
            signed_in=True,
            auth_method="oauth",
            reason=None,
            observed_utc_ns=c.clock.now_utc_ns(),
        ),
    )
    c.runtime.signin_event(current, verifying.model_copy(update={"state": SignInState.DONE_OK}))
    c.runtime.check_context_retirement()
    assert not (status_owner.root / "status" / f"{P.value}.json").exists()
    assert not (status_owner.root / "login" / f"{P.value}.json").exists()


def test_kernel_runner_result_is_consumed_once_and_an_unsolicited_one_is_dropped(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with core(tmp_path, status_root=owned_status_files) as c:
            assert c.status_owner is not None
            account = enable_through_admin(
                c.status_owner.controller, c.status_owner.controller._files
            )
            job, stray = probe(c.clock, account=account), probe(c.clock, 1, account)
            report = status(c.clock).model_copy(update={"account_id": account})
            data = HELLO + frame(LinkVerb.STATUS_REPORT, report)
            dispatch_ready = asyncio.Event()
            original_next = c.server._next_frame
            count = 0

            async def scheduled_next(reader: asyncio.StreamReader) -> bytes | None:
                nonlocal count
                raw = await original_next(reader)
                count += 1
                if raw is not None and count > 1:
                    # Native size/deadline/read already ran on unchanged bytes.
                    # This bounded DATA schedule proves no production timing.
                    async with asyncio.timeout(5):
                        await dispatch_ready.wait()
                return raw

            monkeypatch.setattr(c.server, "_next_frame", scheduled_next)
            later = (
                (1.0, frame(LinkVerb.CALL_RESULT, answer(c.clock, stray))),
                (1.0, frame(LinkVerb.CALL_RESULT, answer(c.clock, job))),
            )
            try:
                async with kernel_runner(c.server, 1131, data, later):
                    await until(lambda: P in c.runtime._reports)
                    current = c.runtime._sessions[P]
                    assert current.peer_uid == 1131
                    await complete_status_data(c, account, current)
                    done = c.runtime.submit(job)
                    await until(
                        lambda: any(
                            type(e.record) is AiDispatchRecord
                            and e.record.request_id == job.request.request_id
                            for e in c.journal.replay()
                        )
                    )
                    dispatch_ready.set()
                    receipt = await asyncio.wait_for(done, 5)
            finally:
                dispatch_ready.set()
            assert receipt.result.request_id == job.request.request_id
            calls = [e.record for e in c.journal.replay() if type(e.record) is AiCallRecord]
            assert [call.request_id for call in calls] == [job.request.request_id]
            stray_rows = [
                e.record
                for e in c.journal.replay()
                if type(e.record) is SecurityEventRecord
                and e.record.request_id == stray.request.request_id
            ]
            assert [(r.event, r.peer_uid) for r in stray_rows] == [
                (SecurityEventKind.UNSOLICITED_RESULT, 1131)
            ]
            assert security(c.journal) == [(SecurityEventKind.UNSOLICITED_RESULT, 1131, P)]
            state = c.runtime.book.state_record(P, account)
            assert state is not None
            assert state.state is ProviderBookState.OK

    asyncio.run(run())


@pytest.mark.parametrize("attack", ["oversized_header", "eleven_frames_in_a_second"])
def test_frame_limits_refuse_the_runner_and_release_its_claim(tmp_path: Path, attack: str) -> None:
    async def run() -> None:
        async with core(tmp_path) as c:
            report = frame(LinkVerb.STATUS_REPORT, status(c.clock))
            data = HELLO + (
                (MAX_FRAME_BYTES + 1).to_bytes(4, "big")
                if attack == "oversized_header"
                else report * 10
            )
            async with kernel_runner(c.server, 1131, data):
                await until(lambda: bool(security(c.journal)))
                await until(lambda: P not in c.runtime._sessions)
                assert security(c.journal) == [(FRAME, 1131, None)]
            async with kernel_runner(c.server, 1131, HELLO):
                await until(lambda: P in c.runtime._sessions)
            assert security(c.journal) == [(FRAME, 1131, None)]

    asyncio.run(run())


def test_missing_native_brainrun_group_refuses_the_production_listener(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    try:
        grp.getgrnam("brainrun")
    except KeyError:
        present = False
    else:
        present = True
    settings = settings_at(tmp_path / "service")
    ports = make_ports([])
    assert os.geteuid() != brain._CORE_UID  # the gate never runs as Core uid 1001
    with pytest.raises(RuntimeRefusedError, match="NATIVE_CORE_UID_REQUIRED"):
        brain.production_brain(settings, ports.clock, ports.log)
    assert not (settings.bootstrap.data_path() / "brain").exists()
    # Seam only past the CoreUID check; the group lookup below is the real database.
    monkeypatch.setattr(brain, "_CORE_UID", os.geteuid())
    with pytest.raises(RuntimeRefusedError) as caught:
        brain._native_group()
    if present:
        assert caught.value.code in {
            "NATIVE_BRAINRUN_MEMBERSHIP_REQUIRED",
            "NATIVE_BRAIN_SOCKET_PARENT_REQUIRED",
        }
    else:
        assert caught.value.code == "NATIVE_BRAINRUN_GROUP_REQUIRED"
    with pytest.raises(RuntimeRefusedError):
        brain.production_brain(settings, ports.clock, ports.log)
    assert not (settings.bootstrap.data_path() / "brain").exists()


def test_missing_brain_socket_directory_is_a_refusal_code_and_is_never_created(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the parent branch: the uid and group seams below stand in for an IMAGE that has
    them, so the missing IMAGE directory is reached. They never replace the real missing-group
    refusal above, which reads the actual group database."""
    monkeypatch.setattr(brain, "_CORE_UID", os.geteuid())
    member = SimpleNamespace(gr_gid=os.getegid())
    monkeypatch.setattr(brain, "grp", SimpleNamespace(getgrnam=lambda _name: member))
    missing = tmp_path / "missing"
    monkeypatch.setattr(brain, "_BRAIN_SOCKET", missing / "brain.sock")
    with pytest.raises(RuntimeRefusedError) as caught:
        brain._native_group()
    assert caught.value.code == "NATIVE_BRAIN_SOCKET_PARENT_REQUIRED"
    assert not missing.exists()


_CHILD = """
import os, signal, sys
from pathlib import Path
sys.path[:0] = [sys.argv[2], sys.argv[3]]
from tests.unit.config.support import valid_bootstrap
from trader.agent.brain import journal as journal_module
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime
from trader.config.settings import build_settings
from trader.sys.service import brain_admin as admin
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import ProviderId, VendorPlan
from trader_domain.brain_records import AdminVerb
from trader_domain.brain_specs import SPECS
from trader_domain.clock import ManualClock
root = Path(sys.argv[1])
clock = ManualClock(int(sys.argv[4]))
base = build_settings(valid_bootstrap())
journal = BrainJournal.open(root / "journal", clock, state_digest=provider_state_digest)
policy, models = admin.snapshot(base)
runtime = BrainRuntime(
    journal, clock, policy, SPECS, models, prompt_guard=lambda _t: False, charter_hash=None
)
controller = admin.BrainAdmin(base, runtime, admin.SettingsFile(root, journal, base))
if sys.argv[5] == "term":
    def terminate(fd, value):
        os.write(fd, value[:17])
        os.kill(os.getpid(), signal.SIGTERM)
        raise AssertionError("SIGTERM did not terminate the child")
    journal_module._write = terminate
reply = controller.handle(aw.AdminActionV2(
    v=2, request_id="sigterm-add", verb=AdminVerb.ACCOUNT_ADD,
    device_id="synthetic-portal-device", provider_id=ProviderId.CLAUDE_CLI, account_id=None,
    plan=VendorPlan.CLAUDE_TEAM, switch_reason=None, session_id=None,
))
print(type(reply).__name__)
"""


def _child(tmp_path: Path, mode: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(  # guard-ok: local ACCOUNT_ADD journal; no child process
        [
            sys.executable,
            "-I",
            "-c",
            _CHILD,
            str(tmp_path),
            str(SRC),
            str(ROOT),
            str(old.AT_NS),
            mode,
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
        timeout=60,
    )


def test_sigterm_mid_admin_record_leaves_no_effect_and_startup_refuses_the_torn_tail(
    tmp_path: Path,
) -> None:
    (tmp_path / "journal").mkdir(mode=0o700)
    first = _child(tmp_path, "ok")
    assert (first.returncode, first.stdout.strip()) == (0, b"AdminActionStateV2"), first.stderr
    (path,) = tuple((tmp_path / "journal").iterdir())
    before = path.read_bytes()
    with BrainJournal.open(
        tmp_path / "journal", ManualClock(old.AT_NS), state_digest=provider_state_digest
    ) as journal:
        kinds = [type(entry.record) for entry in journal.replay()]
    assert kinds == [DayAnchorRecord, BrainAdminRecordV2, ProviderStateRecord]
    killed = _child(tmp_path, "term")
    assert killed.returncode == -signal.SIGTERM, (killed.returncode, killed.stderr)
    damaged = path.read_bytes()
    # The torn record is the last byte written: its NEW state effect never followed it.
    assert damaged.startswith(before)
    assert len(damaged) == len(before) + 17
    with pytest.raises(JournalBrokenError):
        BrainJournal.open(
            tmp_path / "journal", ManualClock(old.AT_NS), state_digest=provider_state_digest
        )
    assert path.read_bytes() == damaged
    assert not (tmp_path / "settings.json").exists()
