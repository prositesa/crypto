"""Core/export/payload/reader/execution unit DATA, never native custody proof.

The Core export uses real temporary files/fsync under the existing test-uid
directory fixture. The reader reuses the actual protected-context DATA decoder;
it does not claim UID1120, Root identity, a readonly production mount or HOME.
Only the existing synthetic IMAGE grant seam is substituted. Request encoding,
account revalidation, actual pipes, draining and terminal cleanup stay real.
No provider process, protected charter, vault, credential or paid request is used.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_execution import Pipes
from tests.safebox.attestd.test_slots import profiles
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P, enabled, policy
from tests.unit.brain.test_invocation_runtime import dispatch, forecast_job, session
from tests.unit.brain.test_runtime import Channel
from tests.unit.service.test_brain_account_context import IdentityData
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414 -- Opt in to actual test-uid file custody, never production authority.
from trader.agent.brain.budget import CallBudget
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import CoreInvocationProducer, RuntimeRefusedError
from trader.sys.service import brain_account_context as export
from trader_domain.brain_records import AiDispatchRecord, RecordKind
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import ManualClock
from trader_harness.supervisor.attest_client import encode_call_payload
from trader_harness.supervisor.invocation import context_of
from trader_safebox.attestd import accounts
from trader_safebox.attestd.execution import AccountBinding, HelperExecution
from trader_safebox.attestd.helper_client import HandoffKind, HelperHeldError, HelperSession
from trader_safebox.attestd.protocol import BoundCall, bind_call, decode_call
from trader_safebox.attestd.render import digests
from trader_safebox.attestd.server import ExecutedCall, PreSpawnRefusal

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from pathlib import Path

    from trader_safebox.attestd.spawn_profile import LaunchProfile

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
ORIGINAL = "ميثاق اختبار عام: café / e\u0301.\n".encode("utf-8")
CHANGED = "ميثاق اختبار آخر: café / e\u0301.\n".encode("utf-8")


@dataclass
class CharterData:
    raw: bytes
    reads: int = 0

    async def charter_core(self) -> bytes:
        self.reads += 1
        return self.raw


@dataclass
class CoreFileDataReader:
    """Read exact Core-produced bytes; do not bypass or impersonate native custody."""

    path: Path
    pipes: Pipes
    identity: IdentityData
    reads: int = 0

    async def for_call(self, call: BoundCall) -> AccountBinding:
        self.reads += 1
        stamp = self.identity.measure()
        return accounts._decode(
            self.path.read_bytes(),
            call.profile,
            clock_ns=self.pipes.clock.monotonic_ns(),
            boot_id=stamp.boot_id,
            time_namespace=stamp.time_namespace,
            call=call,
        )

    async def bind(self, profile: LaunchProfile, account_id: str) -> AccountBinding:
        raise AssertionError(f"this unit pipeline owns no sign-in: {profile.provider}/{account_id}")

    async def revalidate(
        self, binding: AccountBinding, profile: LaunchProfile, *, call: BoundCall | None = None
    ) -> AccountBinding:
        assert call is not None
        assert call.profile == profile
        actual = await self.for_call(call)
        assert actual == binding
        return actual


@dataclass(frozen=True)
class CoreExport:
    call: BoundCall
    path: Path
    document: bytes
    budget: CallBudget


def exported_call(journal: BrainJournal, clock: ManualClock, files: Path) -> CoreExport:
    enabled(journal, clock)
    journal.append(old.sample_records()[RecordKind.CYCLE_STARTED])
    job = forecast_job()
    row = dispatch(job, clock)
    debit = AiDispatchRecord.model_validate(
        {**row.body(), "charter_sha256": hashlib.sha256(ORIGINAL).hexdigest()}, strict=True
    )
    budget = CallBudget(journal, clock, policy())
    reserved = budget.reserve(debit)
    assert isinstance(reserved, AiDispatchRecord)
    publisher = export.AccountContextPublisher(journal, clock, IdentityData())
    producer = CoreInvocationProducer(journal, clock, publisher=publisher)
    current = session(Channel(journal), clock)
    invocation = producer.produce(job, current, reserved)
    payload = encode_call_payload(context_of(invocation), invocation.request)
    assert payload == export.raw_call_bytes(invocation)
    payload_hash = hashlib.sha256(payload).hexdigest()
    path = files / "calls" / f"{invocation.context.call_id}.{payload_hash}.json"
    document = path.read_bytes()
    public = loads_strict(document)
    assert isinstance(public, dict)
    assert public["call_payload_sha256"] == payload_hash
    assert public["dispatch_record_hash"] == invocation.context.dispatch_record_hash
    call = bind_call(decode_call(payload), peer_uid=current.peer_uid, profiles=profiles())
    with pytest.raises(RuntimeRefusedError, match="DURABLE_INVOCATION_DEBIT_REQUIRED"):
        producer.produce(job, current, reserved)
    return CoreExport(call, path, document, budget)


def assert_original_rendered(
    observed: ExecutedCall | PreSpawnRefusal | HelperHeldError, sent: list[bytes], pipes: Pipes
) -> None:
    assert isinstance(observed, ExecutedCall)
    assert len(sent) == 1
    assert observed.rendered is not None
    assert observed.rendered.charter_core == ORIGINAL
    assert digests(observed.rendered).charter_core_sha256 == hashlib.sha256(ORIGINAL).hexdigest()
    assert pipes.input == observed.rendered.prompt
    packet = loads_strict(sent[0])
    assert isinstance(packet, dict)
    system = packet["system"]
    assert isinstance(system, str)
    assert system.encode("utf-8").startswith(ORIGINAL)


def assert_retained_debit(
    exported: CoreExport, reader: CoreFileDataReader, charter: CharterData
) -> None:
    assert charter.reads == 1
    assert reader.reads >= 2
    assert exported.path.read_bytes() == exported.document
    assert exported.budget.view(P).hour == 1
    assert exported.budget.view(P).in_flight == 1


@pytest.mark.parametrize("matching", [True, False], ids=["matching_unicode", "changed_unicode"])
def test_original_core_charter_binds_before_any_native_helper_request(
    tmp_path: Path, files: Path, monkeypatch: pytest.MonkeyPatch, matching: bool
) -> None:
    async def run() -> None:
        pipes = Pipes()
        peers: list[asyncio.Task[None]] = []
        sent: list[bytes] = []
        try:
            # Declared Core clock DATA, anchored in this actual host monotonic
            # domain so the unchanged exported freshness window is exercised.
            clock = ManualClock(old.AT_NS, pipes.clock.monotonic_ns())
            directory = tmp_path / "journal"
            directory.mkdir(mode=0o700)
            with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
                exported = exported_call(journal, clock, files)
                bound = exported.call
                identity = IdentityData()
                reader = CoreFileDataReader(exported.path, pipes, identity)
                binding = await reader.for_call(bound)
                assert binding.context_sha256 == hashlib.sha256(exported.document).hexdigest()
                charter = CharterData(ORIGINAL if matching else CHANGED)

                async def grant(
                    data: bytes,
                    kind: HandoffKind,
                    duration_ms: int,
                    revalidate: Callable[[], Awaitable[None]] | None = None,
                ) -> HelperSession:
                    # Explicit synthetic Root handoff; keep the actual upstream
                    # helper request encoder/start owner/account reread intact.
                    assert kind is HandoffKind.CALL
                    assert duration_ms == bound.profile.outer_timeout_ms
                    assert revalidate is not None
                    await revalidate()
                    sent.append(data)
                    peers.append(asyncio.create_task(pipes.peer("normal")))
                    return pipes.session

                monkeypatch.setattr(pipes.helper, "_grant", grant)
                execution = HelperExecution(
                    profiles(), pipes.helper, pipes.clock, charter=charter, accounts=reader
                )
                async with asyncio.timeout(WAIT_S):
                    observed: ExecutedCall | PreSpawnRefusal | HelperHeldError
                    try:
                        observed = await execution.execute(bound)
                    except HelperHeldError as error:
                        observed = error
                    if peers:
                        await asyncio.gather(*peers)
                assert_retained_debit(exported, reader, charter)
                if matching:
                    assert_original_rendered(observed, sent, pipes)
                else:
                    # Complete the original erroneous execution/cleanup before
                    # failing here; the repaired path must reach no handoff.
                    assert sent == [], "different charter reached the native helper"
                    assert pipes.input == b""
                    assert isinstance(observed, HelperHeldError)
                    assert str(observed) == "CHARTER_BINDING_REFUSED"
        finally:
            for peer in peers:
                if not peer.done():
                    peer.cancel()
            await asyncio.gather(*peers, return_exceptions=True)
            pipes.close()

    asyncio.run(run())
