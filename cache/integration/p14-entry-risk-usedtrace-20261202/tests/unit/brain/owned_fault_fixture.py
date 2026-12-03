"""S09 controlled-pipe fixture adapter, never peer authentication or a CLI capture.

Only tests use this cross-boundary adapter. Real bytes pass through the production
SAFE_BOX observer and negative wire encoder, then the independent DATA-only codec.
No AuthenticatedCallFault is minted; the separate actual UID1120/1134 fixture route
must bind this exact corpus payload before S09 acceptance. No successful backend,
vendor release pin, attestation, answer, process execution or account is implied.
"""

import asyncio
import hashlib
import os
import socket
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from trader_harness.supervisor.attest_client import FaultReply, decode_fault_payload
from trader_safebox import wire
from trader_safebox.attestd.call_fault_execution import (
    ObservedToolFault,
    OwnedCallSession,
    ToolFaultExecution,
)
from trader_safebox.attestd.protocol import BoundCall, CallBody, CallRun
from trader_safebox.attestd.spawn_profile import load_profiles
from trader_safebox.attestd.tool_watch import Framing, WatchLimits

PROJECT_ROOT = Path(__file__).resolve().parents[3]

# The already accepted component-test fixture limits, not product defaults.
_LIMITS: Final = WatchLimits(4096, 1024, 16, 1)
_DATA: Final = PROJECT_ROOT / "src/trader_safebox/attestd/data/deciders.toml"


@dataclass(frozen=True, slots=True)
class OwnedFaultFixtureData:
    """Untrusted negative codec data plus actual local fixture bookkeeping."""

    payload: bytes
    decoded: FaultReply
    factory_opens: int
    control_eofs: int
    owner_finished: bool


class _PipeFactory:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.opens = 0
        self.control_eofs = 0
        self.finished = False
        self.completion: asyncio.Task[None] | None = None

    async def open(self, call: BoundCall) -> OwnedCallSession:
        self.opens += 1
        read_fd, write_fd = os.pipe()
        control, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        peer.setblocking(False)  # noqa: FBT003 - native socket bool mode argument

        async def owner() -> None:
            try:
                try:
                    if os.write(write_fd, self.data) != len(self.data):
                        raise AssertionError("controlled fixture write was incomplete")
                finally:
                    os.close(write_fd)
                if await asyncio.get_running_loop().sock_recv(peer, 1) != b"":
                    raise AssertionError("controlled fixture did not receive EOF")
                self.control_eofs += 1
            finally:
                peer.close()
                self.finished = True

        completion = asyncio.create_task(owner())
        self.completion = completion
        try:
            return OwnedCallSession(
                call,
                read_fd,
                control,
                framing=Framing.JSON_LINES,
                limits=_LIMITS,
                completion=completion,
            )
        except BaseException:
            # Constructor refusal leaves descriptors with this fixture factory.
            with suppress(OSError):
                os.close(read_fd)
            control.close()
            peer.close()
            completion.cancel()
            await asyncio.gather(completion, return_exceptions=True)
            with suppress(OSError):
                os.close(write_fd)
            raise


async def _observe(data: bytes, model: str) -> OwnedFaultFixtureData:
    raw = _DATA.read_bytes()
    if raw.count(b'tree_sha256 = ""') != 4:
        raise AssertionError("synthetic fixture profile table changed")
    # Exact helper-code hash, explicitly a synthetic test profile, not a CLI pin.
    digest = hashlib.sha256(PROJECT_ROOT.joinpath(__file__).read_bytes()).hexdigest()
    table = load_profiles(
        raw.replace(b'tree_sha256 = ""', b'tree_sha256 = "' + digest.encode("ascii") + b'"')
    )
    profile = table.for_peer(1134)
    call = BoundCall(
        profile,
        CallRun(
            "fixture-call",
            "fixture-episode",
            wire.CallKind.FINAL,
            "FINAL",
            model,
            CallBody("controlled fixture system", "controlled fixture user"),
        ),
    )
    factory = _PipeFactory(data)
    found = await ToolFaultExecution(factory).execute(call)
    assert type(found) is ObservedToolFault
    assert factory.opens == 1
    assert factory.control_eofs == 1
    assert factory.finished
    assert factory.completion is not None
    assert factory.completion.done()
    payload = found.payload_for(call)
    # This public decoder grants no peer/receipt authority. The normalizer caller
    # below remains an explicitly synthetic conformance adapter only.
    decoded = decode_fault_payload(payload)
    return OwnedFaultFixtureData(
        payload, decoded, factory.opens, factory.control_eofs, factory.finished
    )


def observe_owned_fixture(stdout: str, model: str) -> OwnedFaultFixtureData:
    """Observe actual owned-pipe bytes; input has no expected reason or authority flag."""
    if type(stdout) is not str or type(model) is not str:
        raise ValueError("controlled fixture input must be text")
    data = stdout.encode("utf-8")
    if not data or len(data) > _LIMITS.max_stdout_bytes:
        raise ValueError("controlled fixture input is outside its fixture bound")
    return asyncio.run(_observe(data, model))
