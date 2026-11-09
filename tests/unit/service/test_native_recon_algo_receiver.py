"""Real locks and native SQL/Source worker; full Source acceptance stays OPEN.

The original Desk/ExecEngine/SimExchange produce the Cover and reducer result.
This memory-only checkpoint port is explicitly NOT the actual native Source,
full-pass custody, a post-COMMIT install receipt or any exchange/LIVE permission.
The SQL controls use original native fills/association, Writer and Source-owned
collector, while their declared cover/marker DATA never mint a Source pass.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from hashlib import sha256
from threading import Event
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution import oms_algo_inputs as algo_data
from tests.unit.execution.e12_support import filled_rig
from tests.unit.execution.test_algo_table import engine as declared_engine
from tests.unit.execution.test_oms_fills import FillRig, fill_evidence
from tests.unit.execution.test_order_table import native
from tests.unit.service.test_app import settings_at
from tests.unit.store.test_order_machine import machine_rig
from trader.execution import protection as protection_module
from trader.execution.protection import (
    Cover,
    ProtectionError,
    _native_recon_cover_image,
)
from trader.store.audit_db import AuditLog
from trader.store.repos.base import RepositoryConflictError
from trader.store.repos.recon_runtime import (
    NativeAlgoChainCheckpoint,
    NativeAlgoCheckpoint,
    NativeAlgoChildStep,
    NativeAlgoGroupCheckpoint,
    NativeAlgoSourceRead,
    NativeAlgoTargetChain,
    NativeProtectionImage,
    NativeProtectionSnapshot,
    _native_algo_chain_checkpoint_bytes,
    _native_algo_checkpoint_bytes,
    _native_algo_group_checkpoint_bytes,
)
from trader.sys.service.oms_publication import NativeOmsPublication
from trader.sys.service.recon_runtime import NativeLocalStateSource, NativeReconHeldError
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import AlgoStatus, OrderStatus
from trader_domain.exec_ids import BookLetter, ClientIdRole, client_id
from trader_domain.exec_machine import (
    AlgoEngineEvidence,
    AlgoEvidence,
    AlgoState,
    EvidenceSource,
    apply_algo_evidence,
)
from trader_domain.recon_model import CapturedRead, ReadSet, SegmentReads
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueResult

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.execution.e12_support import E12Rig
    from trader.execution.protection import (
        ProtectionDesk,
        _NativeReconAbsencePreparation,
        _NativeReconAlgoPreparation,
        _NativeReconHeldCover,
    )
    from trader.store.connection import WriterConnection
    from trader_domain.exec_machine import AlgoEffect, AlgoRecord


type _ParentStep = tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]]
type _EngineStep = tuple[AlgoRecord, AlgoRecord, AlgoEngineEvidence, tuple[AlgoEffect, ...]]


class _MemoryCheckpointData:
    async def checkpoint_protection(self, desk: ProtectionDesk, trade_id: str) -> None:
        assert desk.cover(trade_id).trade.trade_id == trade_id


async def _case(
    rig: E12Rig,
) -> tuple[
    E12Rig,
    _MemoryCheckpointData,
    Cover,
    tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]],
]:
    owner = _MemoryCheckpointData()
    rig.desk._bind_native_checkpoint(owner)
    await rig.desk.protect(rig.binding, rig.fills)
    cover = rig.desk.cover(rig.binding.trade.trade_id)
    before = cover.algo
    assert before is not None
    result = await rig.sim.venue.algo_by_client_id(
        before.key, before.client_id, deadline_ns=rig.sim.clock.monotonic_ns() + 1_000_000
    )
    evidence = AlgoEvidence(
        source=EvidenceSource.QUERY,
        scope=before.scope,
        key=before.key,
        family=before.family,
        client_id=before.client_id,
        observed_mono_ns=rig.sim.clock.monotonic_ns(),
        result=result,
        ack_semantics=cover.binding.capabilities.ack_semantics,
    )
    after, effects = apply_algo_evidence(before, evidence)
    return rig, owner, cover, (before, after, evidence, effects)


def _other_algo_record(before: AlgoRecord, ordinal: int = 0) -> AlgoRecord:
    """Different declared original identity DATA, never an opaque child or CID grant."""
    if before.child_order_id is not None:
        raise ValueError("FIXTURE_DIFFERENT_PARENT_REQUIRES_ITS_OWN_CHILD_EVIDENCE")
    dispatch = replace(
        before.request.dispatch_key, attempt=before.request.dispatch_key.attempt + ordinal + 1
    )
    identity = client_id(
        dispatch,
        ClientIdRole(before.client_id[:3]),
        BookLetter(before.client_id[3]),
        before.scope.segment,
        dispatch.attempt,
    )
    request = type(before.request).model_validate(
        {**vars(before.request), "dispatch_key": dispatch, "client_id": identity}, strict=True
    )
    return replace(before, request=request, algo_id=None)


def _declared_child_source(
    image: NativeProtectionImage,
    digest: str,
    evidence: AlgoEngineEvidence,
    *,
    duplicate: bool = False,
    received_shift: int = 0,
) -> NativeAlgoSourceRead:
    """Closed read DATA only. Actual Source serializes its real original prepared bytes."""
    result = evidence.result
    assert result is not None
    assert result.snapshot is not None
    at = evidence.observed_mono_ns + received_shift
    packet = CapturedRead(
        result.snapshot.scope,
        at,
        VenueResult(result.outcome, (result.snapshot,), native_code=result.native_code),
        complete=True,
    )
    read = ReadSet(
        book=image.book,
        venue_id=image.venue_id,
        boot_id=image.boot_id,
        started_mono_ns=at,
        observed_mono_ns=at,
        as_of_utc_ns=1_700_000_000_000_000_000,
        full=True,
        segments=(
            SegmentReads(
                scope=result.snapshot.scope,
                all_orders=packet,
                orders=packet if duplicate else None,
            ),
        ),
        sbox_sent_cids=frozenset(),
    )
    # The other declared fields supply no publication authority. These SQL
    # controls deliberately exercise only the original ReadSet/audit binding.
    body: dict[str, object] = dict.fromkeys(
        (
            "financial_before",
            "local",
            "read",
            "policy",
            "verdicts",
            "orders",
            "fills",
            "ledger_before",
            "ledger_after",
            "lifecycle",
        )
    )
    body["financial_before"] = digest
    body["read"] = loads_strict(TypeAdapter(ReadSet).dump_json(read))
    encoded = canonical_bytes(body)
    return NativeAlgoSourceRead(
        image.book, image.venue_id, encoded, sha256(encoded).hexdigest(), digest, digest
    )


def test_original_desk_stages_same_reducer_tuple_without_mutating_complete_cover() -> None:
    original = filled_rig()

    async def scenario() -> None:
        rig, owner, cover, selected = await _case(original)
        before = _native_recon_cover_image(cover)
        staged = await rig.desk._prepare_native_recon_algo(owner, cover, selected)
        assert staged.selected is selected
        assert staged.before is selected[0]
        assert staged.after is selected[1]
        assert staged.evidence is selected[2]
        assert staged.effects is selected[3]
        assert staged.lock is rig.desk._locks[cover.trade.trade_id]
        assert staged.lock.locked()
        assert staged.before_image == before == _native_recon_cover_image(cover)
        assert staged.staged.algo is selected[1]
        assert staged.staged.trade is cover.trade
        assert staged.staged.binding is cover.binding
        assert staged.staged.closes is not cover.closes
        assert staged.staged.cancel_attempts is not cover.cancel_attempts
        assert staged.staged.cancels_owed is not cover.cancels_owed
        assert staged.staged.alarms is not cover.alarms
        assert staged.staged.incidents is not cover.incidents
        rig.desk._abort_native_recon_algo(staged)
        assert not staged.lock.locked()
        assert rig.desk._native_recon_prepared == {}
        assert _native_recon_cover_image(cover) == before

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "fault", ["none", "rollback", "missing-marker", "wrong-marker", "stale-cover"]
)
@pytest.mark.parametrize("slot", ["current", "retired", "mixed-group", "retired-group", "chain"])
def test_actual_native_sql_and_source_task_retain_pending_debt_until_physical_completion(  # noqa: C901, PLR0912, PLR0915 -- Actual native fill/association/cover SQL followed by one controlled retained transaction across the closed single/group layouts.
    tmp_path: Path, fault: str, slot: str
) -> None:
    """Real native SQL/Source worker, with explicitly declared protection/read DATA.

    This does not mint an actual Source pass or post-COMMIT install receipt. Its
    genuine SQL/collector lifetime complements the separately guarded full
    Source endpoint; a matching fixture marker grants no account permission.
    """
    config = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    model = filled_rig()
    with machine_rig(directory) as current:
        runtime = current.risk.runtime
        assert runtime.journal.claim_sent(current.record)
        sent = current.machine.read(current.record.key)
        accepted = current.oms.acknowledge(
            current.record.key,
            sent,
            native(sent, OrderStatus.NEW, source=EvidenceSource.QUERY, exchange_ms=1000),
        )
        state = current.risk.durable.repository.read(RiskBook.LIVE)
        assert state is not None
        fill = FillRig(
            runtime, runtime.journal, current.oms, current.record, accepted.order, state.ledger
        )
        publisher = NativeOmsPublication(current.oms, current.risk.durable)
        publisher.fill(
            current.record.key,
            accepted.order,
            fill_evidence(fill, delta=accepted.order.quantity / 4),
        )
        source = NativeLocalStateSource(
            runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        repository = source._native
        digest = current.risk.durable.repository._digest
        identity = repository._associate_trade_owned(
            current.record.key, digest, abort_check=lambda: None
        )
        actual = repository._fill_observation_owned(current.record.key, digest)
        entry_client = current.record.client_id
        assert type(entry_client) is str
        before = algo_data.record(entry_client_id=entry_client)
        before = replace(
            before,
            request=type(before.request).model_validate(
                {
                    **vars(before.request),
                    "dispatch_key": replace(
                        before.request.dispatch_key, intent_id=current.record.key.intent_id
                    ),
                },
                strict=True,
            ),
        )
        assert before.scope == current.record.scope
        trade = replace(
            model.binding.trade,
            trade_id=identity,
            scope=before.scope,
            entry_client_id=entry_client,
            entry_client_ids=(entry_client,),
            filled_quantity=actual.order.cumulative_quantity,
            first_fill_mono_ns=actual.first_received_mono_ns,
            protection_deadline_mono_ns=before.protection_deadline_mono_ns,
        )
        # This is declared Cover DATA, not native LIVE adapter capability evidence.
        # The rebased trade and its paired DATA facts must name the same scope.
        capabilities = type(model.binding.capabilities).model_validate(
            {**model.binding.capabilities.model_dump(mode="python"), "scope": trade.scope},
            strict=True,
        )
        binding = replace(
            model.binding,
            trade=trade,
            capabilities=capabilities,
            intent_id=current.record.key.intent_id,
        )
        cover = Cover(binding, trade, (), trade.protection_deadline_mono_ns, algo=before)
        if slot == "retired":
            cover.algo = _other_algo_record(before)
            cover.retired = (before,)
        second = _other_algo_record(before)
        if slot == "mixed-group":
            cover.retired = (second,)
        elif slot == "retired-group":
            cover.algo = _other_algo_record(before, 1)
            cover.retired = (before, second)
        initial = NativeProtectionImage(
            before.scope.book,
            before.scope.venue_id,
            identity,
            binding.intent_id,
            trade.entry_client_ids,
            trade.filled_quantity,
            _native_recon_cover_image(cover),
            current.machine.boot_id,
        )
        repository._protection_checkpoint_owned(initial, digest, abort_check=lambda: None)
        snapshots = repository._protection_snapshots_owned(
            before.scope.book, before.scope.venue_id, digest
        )
        assert len(snapshots) == 1
        evidence = (
            algo_data.observation(before, AlgoStatus.TRIGGERED, child=algo_data.CHILD_ID)
            if slot == "chain"
            else algo_data.observation(before)
        )
        after, effects = apply_algo_evidence(before, evidence)
        child: NativeAlgoChildStep | None = None
        if slot == "chain":
            # Explicit native read DATA from the original table fixture; no
            # donated opaque ID, Source pass, receipt or account permission.
            engine_evidence = declared_engine(after)
            final, engine_effects = apply_algo_evidence(after, engine_evidence)
            child = NativeAlgoChildStep(after, final, engine_evidence, engine_effects, "all_orders")
        second_evidence = algo_data.observation(second)
        second_after, second_effects = apply_algo_evidence(second, second_evidence)
        if slot == "chain":
            assert child is not None
            successor = replace(cover, algo=child.after)
        elif slot == "current":
            successor = replace(cover, algo=after)
        elif slot == "retired":
            successor = replace(cover, retired=(after,))
        elif slot == "mixed-group":
            successor = replace(cover, algo=after, retired=(second_after,))
        else:
            successor = replace(cover, retired=(after, second_after))
        image = replace(initial, image=_native_recon_cover_image(successor))
        previous = snapshots[0]
        if fault == "stale-cover":
            previous = replace(previous, financial_sha256="9" * 64)
        data: NativeAlgoCheckpoint | NativeAlgoGroupCheckpoint | NativeAlgoChainCheckpoint
        declared_source: NativeAlgoSourceRead | None = None
        if slot == "chain":
            assert child is not None
            declared_source = _declared_child_source(
                image,
                digest,
                child.evidence,
                duplicate=fault == "chain-duplicate",
                received_shift=1 if fault == "chain-reception" else 0,
            )
            data = NativeAlgoChainCheckpoint(
                previous,
                image,
                (NativeAlgoTargetChain((before, after, evidence, effects), child),),
                1,  # Replaced ONLY by the actual appended SAME FULL audit sequence.
                declared_source.native_pass_sha256,
                digest,
                digest,
            )
        elif slot in {"current", "retired"}:
            data = NativeAlgoCheckpoint(
                previous, image, (before, after, evidence, effects), "3" * 64, digest, digest
            )
        else:
            data = NativeAlgoGroupCheckpoint(
                previous,
                image,
                (
                    (before, after, evidence, effects),
                    (second, second_after, second_evidence, second_effects),
                ),
                "3" * 64,
                digest,
                digest,
            )
        entered, release = Event(), Event()
        financial = current.risk.durable.repository.financial_snapshot()
        owner = runtime.core_writer
        cross_first: tuple[int, int] | None = None
        cross_second_marker: int | None = None
        cross_second_refused = False
        cross_before_journal = None
        if fault == "chain-cross-full":
            assert declared_source is not None
            assert type(data) is NativeAlgoChainCheckpoint
            first_source = declared_source
            first_data = data

            def first_full(writer: WriterConnection) -> tuple[int, int]:
                # Exit this actual original FULL before the later controlled
                # chain FULL. Equal pass/finance does not merge intervals.
                with writer.transaction():
                    sequence = repository._algo_source_read_pending(writer, first_source)
                    marker = repository._publication_marker_pending(
                        writer, before.scope.book, first_data.native_pass_sha256, digest, digest
                    )
                    return sequence, marker

            cross_first = owner.call(first_full, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
            assert 0 < cross_first[0] < cross_first[1]
            assert current.risk.durable.repository.financial_snapshot() == financial
            assert repository._algo_pending_owned(before.scope.book, before.scope.venue_id) == ()
            cross_before_journal = owner.call(
                lambda writer: (
                    tuple(writer.query("SELECT * FROM audit_log ORDER BY seq")),
                    tuple(writer.query("SELECT * FROM event_outbox ORDER BY seq")),
                ),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )

        def write(writer: WriterConnection) -> str:
            nonlocal data, cross_second_marker
            with writer.transaction():
                if type(data) is NativeAlgoChainCheckpoint:
                    assert declared_source is not None
                    if fault == "chain-cross-full":
                        assert cross_first is not None
                        data = replace(data, source_read_sequence=cross_first[0])
                    elif fault != "chain-missing-source":
                        sequence = repository._algo_source_read_pending(writer, declared_source)
                        data = replace(data, source_read_sequence=sequence)
                    if fault == "chain-financial-root":
                        data = replace(data, financial_after_sha256="a" * 64)
                    key = repository._algo_chain_checkpoint_pending(writer, data)
                elif type(data) is NativeAlgoGroupCheckpoint:
                    key = repository._algo_group_checkpoint_pending(writer, data)
                elif type(data) is NativeAlgoCheckpoint:
                    key = repository._algo_checkpoint_pending(writer, data)
                else:
                    raise AssertionError("CLOSED_NATIVE_ALGO_DATA_REQUIRED")
                entered.set()
                assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                if fault != "missing-marker":
                    marker = repository._publication_marker_pending(
                        writer,
                        before.scope.book,
                        "f" * 64 if fault == "wrong-marker" else data.native_pass_sha256,
                        digest,
                        digest,
                    )
                    if fault == "chain-cross-full":
                        cross_second_marker = marker
                if fault == "rollback":
                    raise RuntimeError("DECLARED_NATIVE_FULL_ROLLBACK_DATA")
                return key

        async def scenario() -> str | None:
            nonlocal cross_second_refused
            await source.start(config)
            jobs = source._owned_jobs
            assert jobs is not None
            assert type(runtime.clock) is ManualClock
            jobs.start(
                lambda: owner.call(write),
                deadline_ns=runtime.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
            )
            physical = asyncio.create_task(source._collect_native_full_physical(jobs))
            try:
                if fault == "chain-cross-full":
                    # This oracle permits an original safe refusal before
                    # commit OR at replay. No future error string is invented.
                    release.set()
                    try:
                        actual_key = await physical
                    except RepositoryConflictError:
                        cross_second_refused = True
                        return None
                    assert type(actual_key) is str
                    return actual_key
                if fault.startswith("chain-"):
                    with pytest.raises(RepositoryConflictError, match="RECON_ALGO_CHAIN_"):
                        await physical
                    return None
                if fault == "stale-cover":
                    with pytest.raises(RepositoryConflictError, match="COVER_PREDECESSOR_CHANGED"):
                        await physical
                    return None
                assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

                async def observe() -> object:
                    return await asyncio.shield(physical)

                observer = asyncio.create_task(observe())
                await asyncio.sleep(0)
                observer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await observer
                assert not physical.done()
                assert jobs.pending
                assert current.risk.durable.repository.financial_snapshot() == financial
                release.set()
                if fault == "rollback":
                    with pytest.raises(RuntimeError, match="DECLARED_NATIVE_FULL_ROLLBACK_DATA"):
                        await physical
                    return None
                result = await physical
                assert type(result) is str
                return result
            finally:
                release.set()
                if not physical.done():
                    await asyncio.shield(physical)
                await source.quiesce()

        key = asyncio.run(scenario())
        assert current.risk.durable.repository.financial_snapshot() == financial
        if fault == "chain-cross-full":
            assert cross_first is not None
            assert cross_before_journal is not None
            # This SQL/collector test has no real Source install receipt, so
            # no RAM Cover or external effect can have been installed/cleared.
            assert _native_recon_cover_image(cover) == initial.image
            if cross_second_refused:
                assert key is None
                assert (
                    repository._protection_snapshots_owned(
                        before.scope.book, before.scope.venue_id, digest
                    )
                    == snapshots
                )
                assert (
                    owner.call(
                        lambda writer: (
                            tuple(writer.query("SELECT * FROM audit_log ORDER BY seq")),
                            tuple(writer.query("SELECT * FROM event_outbox ORDER BY seq")),
                        ),
                        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                    )
                    == cross_before_journal
                )
                assert (
                    repository._algo_pending_owned(before.scope.book, before.scope.venue_id) == ()
                )
                return
            assert key is not None
            assert cross_second_marker is not None
            rows = owner.call(
                lambda writer: writer.query(
                    "SELECT seq,action FROM audit_log WHERE seq>? ORDER BY seq", (cross_first[1],)
                ),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            (cover_sequence,) = [seq for seq, action in rows if action == "protection.native.cover"]
            (debt_sequence,) = [
                seq for seq, action in rows if action == "execution.native.algo.chain_pending"
            ]
            assert type(cover_sequence) is int
            assert type(debt_sequence) is int
            assert (
                cross_first[0]
                < cross_first[1]
                < cover_sequence
                < debt_sequence
                < cross_second_marker
            )
            try:
                returned = repository._algo_pending_owned(before.scope.book, before.scope.venue_id)
            except RepositoryConflictError:
                return
            # Retain the actual accepted journal's source/cover/debt/markers
            # in the causal failure. This is not a native RootREADY receipt.
            refs = tuple((item.key, item.audit_sequence, item.marker_sequence) for item in returned)
            assert len(returned) == 1, refs
            assert returned[0].key == key, refs
            pytest.fail(
                "ORIGINAL_CROSS_FULL_CHAIN_REPLAY_ACCEPTED "
                f"source={cross_first[0]} first_marker={cross_first[1]} "
                f"cover={cover_sequence} debt={debt_sequence} second_marker={cross_second_marker} "
                f"pass={data.native_pass_sha256} before={digest} after={digest} returned={refs!r}"
            )
        if fault.startswith("chain-") or fault in {"rollback", "stale-cover"}:
            assert key is None
            assert repository._algo_pending_owned(before.scope.book, before.scope.venue_id) == ()
        elif fault in {"missing-marker", "wrong-marker"}:
            with pytest.raises(RepositoryConflictError, match=r"(?:FINALIZED|SOURCE_FULL)_MARKER_"):
                repository._algo_pending_owned(before.scope.book, before.scope.venue_id)
        else:
            pending = repository._algo_pending_owned(before.scope.book, before.scope.venue_id)
            assert len(pending) == 1
            assert pending[0].key == key
            assert pending[0].checkpoint == data
            assert pending[0].marker_sequence > pending[0].audit_sequence
            assert owner.call(lambda writer: AuditLog(writer, runtime.clock).verify().sequence) > 0
            covers = owner.call(
                lambda writer: AuditLog(writer, runtime.clock).rows_with_prefix(
                    "protection.native."
                )
            )
            assert len(covers) == len(snapshots) + 1


@pytest.mark.parametrize(
    "damage", ["chain-duplicate", "chain-reception", "chain-missing-source", "chain-financial-root"]
)
def test_actual_native_chain_requires_its_exact_unique_source_read_in_same_full(
    tmp_path: Path, damage: str
) -> None:
    """Original native SQL transaction/collector; bad read binding rolls back every row."""
    test_actual_native_sql_and_source_task_retain_pending_debt_until_physical_completion(
        tmp_path, damage, "chain"
    )


def test_actual_native_child_replay_refuses_a_source_read_from_an_earlier_full_interval(
    tmp_path: Path,
) -> None:
    """Original native two-FULL causal control; no Source/native acceptance grant.

    Root must run the unchanged same-FULL chain/none positive alongside this
    diagnostic before interpreting a refusal as evidence of this boundary.
    """
    test_actual_native_sql_and_source_task_retain_pending_debt_until_physical_completion(
        tmp_path, "chain-cross-full", "chain"
    )


def test_cancelled_observer_cannot_release_actual_preparation_task_cover_lock() -> None:
    original = filled_rig()

    async def scenario() -> None:
        rig, owner, cover, selected = await _case(original)
        entered, release = asyncio.Event(), asyncio.Event()
        prepared: list[_NativeReconAlgoPreparation] = []

        async def physical() -> None:
            stage = await rig.desk._prepare_native_recon_algo(owner, cover, selected)
            prepared.append(stage)
            entered.set()
            await release.wait()
            rig.desk._abort_native_recon_algo(stage)

        actual = asyncio.create_task(physical())
        await entered.wait()

        async def observe() -> None:
            await asyncio.shield(actual)

        observer = asyncio.create_task(observe())
        await asyncio.sleep(0)
        observer.cancel()
        with pytest.raises(asyncio.CancelledError):
            await observer
        assert not actual.done()
        assert prepared[0].lock.locked()
        with pytest.raises(ProtectionError, match="PREPARATION_CHANGED"):
            rig.desk._abort_native_recon_algo(prepared[0])
        assert prepared[0].lock.locked()
        release.set()
        await actual
        assert not prepared[0].lock.locked()
        assert rig.desk._native_recon_prepared == {}

    asyncio.run(scenario())


@pytest.mark.parametrize("observation", ["original-empty", "copied-empty", "changed-financial"])
def test_actual_retained_empty_census_never_grants_a_desk_restore(  # noqa: PLR0915 -- Keep genuine native census, original financial update and refusal in one causal control.
    tmp_path: Path, observation: str
) -> None:
    """Actual native read/root/Task custody, with no installed execution actor.

    Authenticated empty DATA is a legitimate empty census. Its original issued
    object, an equal copy, and a stale real financial predecessor all remain
    unable to authorize a donated simulation Desk or a native READY state.
    """
    from tests.unit.risk.test_durable_metadata_frame import (  # noqa: PLC0415
        native_case,
        restored_data,
    )
    from trader.risk.memory_store import StateEventsCommitted  # noqa: PLC0415
    from trader.store.repos.order_machine import OrderMachineRepository  # noqa: PLC0415
    from trader.sys.power.boot import read_boot_id  # noqa: PLC0415
    from trader_domain.venues import VenueId  # noqa: PLC0415

    config = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    model = filled_rig()
    cover = Cover(
        model.binding,
        model.binding.trade,
        model.fills,
        model.binding.trade.protection_deadline_mono_ns,
    )
    with native_case(directory) as current:
        machine = OrderMachineRepository(
            current.runtime.intents.owner,
            boot_id=read_boot_id(),
            timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            settle_window_ns=0,
        )
        current.publication._store.bind_order_machine(machine)
        current.runtime.journal.bind_order_machine(machine)
        source = NativeLocalStateSource(
            current.runtime,
            current.publication,
            machine,
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
        )
        before = current.publication.repository.financial_snapshot()

        async def scenario() -> None:
            await source.start(config)
            jobs = source._owned_jobs
            task = asyncio.current_task()
            assert jobs is not None
            assert task is not None
            deadline = current.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            jobs.start(
                lambda: source._load_native_cover_census(task, deadline), deadline_ns=deadline
            )
            try:
                digest = await jobs.collect(deadline_ns=deadline)
                assert type(digest) is str
                issued = source._cover_restore
                assert issued is not None
                assert issued.task is task
                assert issued.census.covers == ()
                assert issued.census.associations == ()
                assert issued.items == ()
                assert issued.unknown == ()
                assert issued in source._issued_cover_restores
                source._financial_frame(issued.root, issued.financial_sha256)
                if observation == "changed-financial":
                    unit = await asyncio.to_thread(restored_data, current, current.publication)
                    result = await asyncio.to_thread(
                        current.publication.repository.commit_state_events,
                        unit,
                    )
                    assert isinstance(result, StateEventsCommitted)
                    with pytest.raises(NativeReconHeldError, match="FINANCIAL_PREDECESSOR_CHANGED"):
                        source._financial_frame(issued.root, issued.financial_sha256)
                receipt = replace(issued) if observation == "copied-empty" else issued
                if observation == "copied-empty":
                    assert receipt not in source._issued_cover_restores
                model.desk._bind_native_checkpoint(source)
                async with model.desk._lock(cover.trade.trade_id):
                    with pytest.raises(NativeReconHeldError, match="ISSUED_CENSUS_REQUIRED"):
                        model.desk._restore_native_recon_cover(source, cover, receipt)
                assert model.desk.covers() == ()
            finally:
                await source.quiesce()

        asyncio.run(scenario())
        if observation != "changed-financial":
            assert current.publication.repository.financial_snapshot() == before


def test_retired_original_slot_stages_only_its_record_and_keeps_complete_history() -> None:
    original = filled_rig()

    async def scenario() -> None:
        rig, owner, cover, selected = await _case(original)
        prior = selected[0]
        current = _other_algo_record(prior)
        first, last = _other_algo_record(prior, 1), _other_algo_record(prior, 2)
        cover.algo = current
        cover.retired = (first, prior, last)
        before_image = _native_recon_cover_image(cover)
        staged = await rig.desk._prepare_native_recon_algo(owner, cover, selected)
        assert staged.selected is selected
        assert staged.retired_index == 1
        assert staged.staged.algo is current
        assert staged.staged.retired == (first, selected[1], last)
        assert cover.retired == (first, prior, last)
        assert staged.staged.trade is cover.trade
        assert staged.staged.binding is cover.binding
        assert staged.before_image == before_image
        assert _native_recon_cover_image(cover) == before_image
        # Even the original memory port cannot turn the valid slot into a real
        # Source post-COMMIT receipt or dispatch its original owed effects.
        with pytest.raises(ProtectionError, match="COMMIT_OWNER_REQUIRED"):
            rig.desk._install_native_recon_algo(staged, object())
        assert _native_recon_cover_image(cover) == before_image
        rig.desk._abort_native_recon_algo(staged)
        assert not staged.lock.locked()

    asyncio.run(scenario())


@pytest.mark.parametrize("ambiguity", ["current-retired", "duplicate-retired", "same-identity"])
def test_retired_original_slot_refuses_ambiguous_complete_history(ambiguity: str) -> None:
    original = filled_rig()

    async def scenario() -> None:
        rig, owner, cover, selected = await _case(original)
        before = selected[0]
        if ambiguity == "current-retired":
            cover.retired = (before,)
        else:
            cover.algo = _other_algo_record(before)
            second = before if ambiguity == "duplicate-retired" else selected[1]
            cover.retired = (before, second)
        image = _native_recon_cover_image(cover)
        with pytest.raises(ProtectionError, match="ORIGINAL_SLOT_REQUIRED"):
            await rig.desk._prepare_native_recon_algo(owner, cover, selected)
        assert _native_recon_cover_image(cover) == image
        assert rig.desk._native_recon_prepared == {}
        assert not rig.desk._locks[cover.trade.trade_id].locked()

    asyncio.run(scenario())


@pytest.mark.parametrize("bad_index", [True, -1, 3, 0])
def test_retired_original_slot_refuses_boolean_bounds_or_different_real_position(
    bad_index: int,
) -> None:
    original = filled_rig()

    async def scenario() -> None:
        rig, owner, cover, selected = await _case(original)
        before = selected[0]
        cover.algo = _other_algo_record(before)
        cover.retired = (_other_algo_record(before, 1), before, _other_algo_record(before, 2))
        image = _native_recon_cover_image(cover)
        staged = await rig.desk._prepare_native_recon_algo(owner, cover, selected)
        assert staged.retired_index == 1
        # Corrupt the actual retained preparation, preserving its issued object
        # identity so the strict slot checks themselves are exercised.
        object.__setattr__(staged, "retired_index", bad_index)
        with pytest.raises(ProtectionError, match="PREPARATION_CHANGED"):
            rig.desk._check_native_recon_algo(staged)
        assert _native_recon_cover_image(cover) == image
        assert staged.lock.locked()
        object.__setattr__(staged, "retired_index", 1)
        rig.desk._abort_native_recon_algo(staged)
        assert not staged.lock.locked()

    asyncio.run(scenario())


@pytest.mark.parametrize("corruption", ["other-slot", "current", "reorder", "duplicate-original"])
def test_closed_retired_image_data_refuses_any_unselected_cover_change(corruption: str) -> None:
    """Closed codec refusal DATA, independent of genuine SQL/Source custody controls."""
    original = filled_rig()

    async def scenario() -> None:
        _rig, _owner, cover, selected = await _case(original)
        before, after, _evidence, _effects = selected
        current = _other_algo_record(before)
        neighbor = _other_algo_record(before, 1)
        cover.algo = current
        cover.retired = (neighbor, before)
        image = _native_recon_cover_image(cover)
        successor = replace(cover, retired=(neighbor, after))
        if corruption == "other-slot":
            successor.retired = (
                replace(neighbor, last_observed_mono_ns=(neighbor.last_observed_mono_ns or 0) + 1),
                after,
            )
        elif corruption == "current":
            successor.algo = replace(
                current, last_observed_mono_ns=(current.last_observed_mono_ns or 0) + 1
            )
        elif corruption == "reorder":
            successor.retired = (after, neighbor)
        else:
            cover.algo = before
            image = _native_recon_cover_image(cover)
            successor.algo = before
        snapshot = NativeProtectionSnapshot(
            cover.trade.trade_id, cover.binding.intent_id, "DECLARED_BOOT_DATA", image, "0" * 64
        )
        produced = NativeProtectionImage(
            cover.trade.scope.book,
            cover.trade.scope.venue_id,
            cover.trade.trade_id,
            cover.binding.intent_id,
            cover.trade.entry_client_ids,
            cover.trade.filled_quantity,
            _native_recon_cover_image(successor),
            snapshot.boot_id,
        )
        data = NativeAlgoCheckpoint(snapshot, produced, selected, "1" * 64, "0" * 64, "2" * 64)
        expected = (
            "ORIGINAL_SLOT_REQUIRED"
            if corruption == "duplicate-original"
            else "SELECTION_OR_COVER_CHANGED"
        )
        with pytest.raises(RepositoryConflictError, match=expected):
            _native_algo_checkpoint_bytes(data)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "method_name",
    [
        "capture_fills",
        "capture_pass",
        "retire_pass",
        "_prepare_native_projection",
        "_capture_guard_binding",
        "_guard_work",
        "_query_orders",
        "_flush_receptions_owned",
        "_wait_receptions",
        "publish_pass",
        "projection_facts",
        "_verify_full_owner",
        "_validate_full_pass",
        "_publish_full_owned",
        "_commit_full_owned",
        "_recon_policy",
        "_desk_images",
        "_financial_frame",
        "corrected_utc_ns",
        "capture_clock_cut",
        "_prepare_native_algo_batch",
        "_complete_native_algo_publication",
        "_validate_native_algo_commit",
        "_collect_native_full_physical",
        "_observe_native_algo_completion",
        "_load_native_cover_census",
        "_restore_native_covers",
        "_validate_native_cover_restore",
        "_native_cover_projection",
    ],
)
def test_original_native_source_refuses_class_replaced_fill_capture_before_any_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method_name: str
) -> None:
    """Original native Source binding control: healthy baseline, then one class replacement.

    This checks the real original owner fence against a class replacement. An
    observation-only Source grants no execution/restore/READY permission here.
    """
    from tests.unit.risk.test_durable_metadata_frame import native_case  # noqa: PLC0415
    from trader.store.repos.order_machine import OrderMachineRepository  # noqa: PLC0415
    from trader.sys.power.boot import read_boot_id  # noqa: PLC0415
    from trader_domain.venues import VenueId  # noqa: PLC0415

    with native_case(tmp_path) as current:
        machine = OrderMachineRepository(
            current.runtime.intents.owner,
            boot_id=read_boot_id(),
            timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            settle_window_ns=0,
        )
        current.publication._store.bind_order_machine(machine)
        current.runtime.journal.bind_order_machine(machine)
        source = NativeLocalStateSource(
            current.runtime,
            current.publication,
            machine,
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
        )
        original = getattr(NativeLocalStateSource, method_name)
        before = current.publication.repository._capture_published()

        calls: list[bool] = []

        def substituted(*_args: object, **_kwargs: object) -> None:
            calls.append(True)
            raise AssertionError("CLASS_REPLACEMENT_MUST_NEVER_BE_CONSUMED")

        try:
            source._check()
            with monkeypatch.context() as changed:
                changed.setattr(NativeLocalStateSource, method_name, substituted)
                assert getattr(NativeLocalStateSource, method_name) is not original
                with pytest.raises(NativeReconHeldError, match="RECON_NATIVE_BINDING_CHANGED"):
                    source._check()
                assert calls == []
            assert getattr(NativeLocalStateSource, method_name) is original
            assert current.publication.repository._capture_published() == before
        finally:
            source.close()


async def _group_case(
    original: E12Rig, layout: str, *, reverse: bool = False
) -> tuple[
    E12Rig,
    _MemoryCheckpointData,
    Cover,
    tuple[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]], ...],
    Cover,
]:
    """Original reducer once per selected record; declared second query DATA only."""
    rig, owner, cover, first = await _case(original)
    # The declared different parent client has no donated opaque algo ID.
    # Its original query resolves that nullable ID through the existing reducer.
    second = _other_algo_record(first[0])
    evidence = algo_data.observation(second, update_ms=second.last_exchange_ms)
    after, effects = apply_algo_evidence(second, evidence)
    second_selection = (second, after, evidence, effects)
    untouched = _other_algo_record(first[0], 1)
    if layout == "mixed":
        cover.retired = (second, untouched)
        expected = replace(cover, algo=first[1], retired=(after, untouched))
    else:
        cover.algo = untouched
        cover.retired = (first[0], second)
        expected = replace(cover, retired=(first[1], after))
    selections = (second_selection, first) if reverse else (first, second_selection)
    return rig, owner, cover, selections, expected


@pytest.mark.parametrize("layout", ["mixed", "retired"])
@pytest.mark.parametrize("reverse", [False, True])
def test_grouped_original_sidecars_use_one_cover_lock_and_one_complete_successor(
    layout: str, *, reverse: bool
) -> None:
    original = filled_rig()

    async def scenario() -> None:
        rig, owner, cover, selections, expected = await _group_case(
            original, layout, reverse=reverse
        )
        before = _native_recon_cover_image(cover)
        prepared = await rig.desk._prepare_native_recon_algo_group(owner, cover, selections)
        assert prepared.selections is selections
        for actual, selected in zip(prepared.selections, selections, strict=True):
            assert actual is selected
        assert prepared.lock is rig.desk._locks[cover.trade.trade_id]
        assert prepared.lock.locked()
        assert len(rig.desk._native_recon_prepared) == 1
        assert len(set(prepared.slots)) == len(selections)
        assert prepared.before_image == before
        assert prepared.after_image == _native_recon_cover_image(expected)
        assert _native_recon_cover_image(cover) == before
        assert prepared.staged.trade is cover.trade
        assert prepared.staged.binding is cover.binding
        with pytest.raises(ProtectionError, match="COMMIT_OWNER_REQUIRED"):
            rig.desk._install_native_recon_algo_group(prepared, object())
        assert _native_recon_cover_image(cover) == before
        rig.desk._abort_native_recon_algo_group(prepared)
        assert not prepared.lock.locked()
        assert rig.desk._native_recon_prepared == {}

    asyncio.run(scenario())


@pytest.mark.parametrize("ambiguity", ["same-sidecar", "same-client-state", "current-retired"])
def test_grouped_original_sidecars_refuse_duplicates_before_any_cover_mutation(
    ambiguity: str,
) -> None:
    original = filled_rig()

    async def scenario() -> None:
        rig, owner, cover, selections, _expected = await _group_case(original, "mixed")
        if ambiguity == "current-retired":
            cover.retired = (*cover.retired, selections[0][0])
        elif ambiguity == "same-sidecar":
            selections = (selections[0], selections[0])
        else:
            changed = replace(
                selections[0][0],
                last_observed_mono_ns=(selections[0][0].last_observed_mono_ns or 0) + 1,
            )
            cover.retired = (*cover.retired, changed)
        before = _native_recon_cover_image(cover)
        with pytest.raises(
            ProtectionError, match=r"ORIGINAL_SLOT_REQUIRED|GROUP_SELECTION_CHANGED"
        ):
            await rig.desk._prepare_native_recon_algo_group(owner, cover, selections)
        assert _native_recon_cover_image(cover) == before
        assert not rig.desk._locks[cover.trade.trade_id].locked()
        assert rig.desk._native_recon_prepared == {}

    asyncio.run(scenario())


@pytest.mark.parametrize("bad_slot", [False, -1, 4])
def test_grouped_original_sidecars_require_real_bounded_original_slots(bad_slot: int) -> None:
    original = filled_rig()

    async def scenario() -> None:
        rig, owner, cover, selections, _expected = await _group_case(original, "mixed")
        prepared = await rig.desk._prepare_native_recon_algo_group(owner, cover, selections)
        original_slots = prepared.slots
        object.__setattr__(prepared, "slots", (None, bad_slot))
        with pytest.raises(ProtectionError, match="GROUP_SLOT_CHANGED"):
            rig.desk._check_native_recon_algo_group(prepared)
        object.__setattr__(prepared, "slots", original_slots)
        rig.desk._abort_native_recon_algo_group(prepared)
        assert not prepared.lock.locked()

    asyncio.run(scenario())


def test_cancelled_group_observer_cannot_release_the_original_single_cover_lock() -> None:
    original = filled_rig()

    async def scenario() -> None:
        rig, owner, cover, selections, _expected = await _group_case(original, "mixed")
        entered, release = asyncio.Event(), asyncio.Event()

        async def complete() -> None:
            prepared = await rig.desk._prepare_native_recon_algo_group(owner, cover, selections)
            entered.set()
            await release.wait()
            rig.desk._abort_native_recon_algo_group(prepared)

        actual = asyncio.create_task(complete())
        await entered.wait()

        async def observe() -> None:
            await asyncio.shield(actual)

        observer = asyncio.create_task(observe())
        await asyncio.sleep(0)
        observer.cancel()
        with pytest.raises(asyncio.CancelledError):
            await observer
        assert not actual.done()
        assert rig.desk._locks[cover.trade.trade_id].locked()
        release.set()
        await actual
        assert not rig.desk._locks[cover.trade.trade_id].locked()
        assert rig.desk._native_recon_prepared == {}

    asyncio.run(scenario())


@pytest.mark.parametrize("corruption", ["none", "unselected", "reordered", "duplicate", "missing"])
def test_grouped_closed_codec_preserves_all_original_sidecars_and_the_final_complete_image(
    corruption: str,
) -> None:
    """Strict DATA validation complements actual native grouped Writer controls."""
    original = filled_rig()

    async def scenario() -> None:
        _rig, _owner, cover, selections, expected = await _group_case(original, "mixed")
        snapshot = NativeProtectionSnapshot(
            cover.trade.trade_id,
            cover.binding.intent_id,
            "DECLARED_BOOT_DATA",
            _native_recon_cover_image(cover),
            "0" * 64,
        )
        if corruption == "unselected":
            expected.retired = (
                expected.retired[0],
                replace(
                    expected.retired[1],
                    last_observed_mono_ns=(expected.retired[1].last_observed_mono_ns or 0) + 1,
                ),
            )
        elif corruption == "reordered":
            expected.retired = tuple(reversed(expected.retired))
        elif corruption == "duplicate":
            selections = (selections[0], selections[0])
        elif corruption == "missing":
            selections = (selections[0],)
        image = NativeProtectionImage(
            cover.trade.scope.book,
            cover.trade.scope.venue_id,
            cover.trade.trade_id,
            cover.binding.intent_id,
            cover.trade.entry_client_ids,
            cover.trade.filled_quantity,
            _native_recon_cover_image(expected),
            snapshot.boot_id,
        )
        data = NativeAlgoGroupCheckpoint(snapshot, image, selections, "1" * 64, "0" * 64, "2" * 64)
        if corruption == "none":
            assert _native_algo_group_checkpoint_bytes(data)
            assert data.selections is selections
        else:
            with pytest.raises(RepositoryConflictError, match="RECON_ALGO_GROUP_"):
                _native_algo_group_checkpoint_bytes(data)

    asyncio.run(scenario())


def test_actual_native_census_changed_guard_row_is_not_an_incidental_clock_difference(
    tmp_path: Path,
) -> None:
    """Actual native row negative for the separate original census equality cause.

    The existing SystemClock empty-census Source loader controls are the
    unchanged-DB positive oracle. This adds no duplicate positive/native result.
    """
    from tests.unit.risk.test_durable_metadata_frame import native_case  # noqa: PLC0415
    from trader.store.audit_db import AuditContext  # noqa: PLC0415
    from trader.store.repos.base import Repository  # noqa: PLC0415
    from trader.store.repos.models import GuardJobRow  # noqa: PLC0415
    from trader.store.repos.order_machine import OrderMachineRepository  # noqa: PLC0415
    from trader.store.repos.recon_runtime import NativeReconRepository  # noqa: PLC0415
    from trader.sys.power.boot import read_boot_id  # noqa: PLC0415
    from trader_domain.contract_family import ContractVenue  # noqa: PLC0415
    from trader_domain.venues import VenueId  # noqa: PLC0415

    with native_case(tmp_path) as current:
        machine = OrderMachineRepository(
            current.runtime.intents.owner,
            boot_id=read_boot_id(),
            timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            settle_window_ns=0,
        )
        current.publication._store.bind_order_machine(machine)
        current.runtime.journal.bind_order_machine(machine)
        native = NativeReconRepository(
            current.runtime.intents, machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        digest = current.publication.repository.financial_digest()
        first = native._local_census_owned(RiskBook.LIVE, VenueId.BINANCE, digest)
        assert first.inventory.guard_jobs == ()
        at = first.inventory.ownership.observed_utc_ns
        job = GuardJobRow(
            job_id="census-actual-row-negative",
            kind="PROTECT",
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
            venue=ContractVenue.USD_M,
            symbol="BTCUSDT",
            state="UNKNOWN",
            deadline_utc_ns=at + 1_000_000_000,
            reason="DECLARED_NATIVE_CENSUS_ROW_NEGATIVE_DATA",
            ts_utc_ns=at,
        )
        rows = Repository(
            current.runtime.core_writer, AuditContext("SYSTEM", "census.row.control", RiskBook.LIVE)
        )
        assert rows.insert(job, event_kind=None) == job
        second = native._local_census_owned(RiskBook.LIVE, VenueId.BINANCE, digest)
        assert second.inventory.guard_jobs == (job,)
        assert second.inventory.audit != first.inventory.audit
        observed = replace(
            second.inventory.ownership,
            observed_monotonic_ns=first.inventory.ownership.observed_monotonic_ns,
            observed_utc_ns=first.inventory.ownership.observed_utc_ns,
        )
        only_clock_normalized = replace(
            second, inventory=replace(second.inventory, ownership=observed)
        )
        assert only_clock_normalized != first
        assert only_clock_normalized.inventory.guard_jobs == (job,)
        assert only_clock_normalized.inventory.audit == second.inventory.audit
        assert current.publication.repository.financial_digest() == digest


async def _real_child_case(
    original: E12Rig,
) -> tuple[E12Rig, _MemoryCheckpointData, Cover, _ParentStep, _EngineStep]:
    """The real Sim venue creates its own opaque child through the original stop."""
    rig, owner, cover, _prior_query = await _case(original)
    before = cover.algo
    assert before is not None
    rig.advance_ms(10)
    rig.mark("81500.00")
    deadline = rig.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    parent_result = await rig.venue.algo_by_client_id(
        before.key, before.client_id, deadline_ns=deadline
    )
    parent_evidence = AlgoEvidence(
        EvidenceSource.QUERY,
        before.scope,
        before.key,
        before.family,
        before.client_id,
        rig.clock.monotonic_ns(),
        result=parent_result,
    )
    parent_after, parent_effects = apply_algo_evidence(before, parent_evidence)
    assert parent_after.state is AlgoState.TRIGGERED
    opaque = parent_after.child_order_id
    assert opaque is not None
    history = await rig.venue.orders_since(before.key, 0, until_ms=None, deadline_ns=deadline)
    assert history.snapshot is not None
    rows = tuple(row for row in history.snapshot if row.order_id == opaque)
    assert len(rows) == 1
    row = rows[0]
    engine_evidence = AlgoEngineEvidence(
        EvidenceSource.QUERY,
        parent_after.scope,
        parent_after.key,
        parent_after.family,
        parent_after.client_id,
        rig.clock.monotonic_ns(),
        result=VenueResult(history.outcome, row, native_code=history.native_code),
    )
    final, engine_effects = apply_algo_evidence(parent_after, engine_evidence)
    assert final.state is AlgoState.FILLED
    return (
        rig,
        owner,
        cover,
        (before, parent_after, parent_evidence, parent_effects),
        (parent_after, final, engine_evidence, engine_effects),
    )


@pytest.mark.parametrize("retired", [False, True])
def test_real_sim_opaque_child_produces_one_ordered_parent_engine_chain(*, retired: bool) -> None:
    """Original engine/Desk/Sim; full Source authority remains separately required."""
    original = filled_rig()

    async def scenario() -> None:
        rig, owner, cover, parent, engine = await _real_child_case(original)
        before, final = parent[0], engine[1]
        current = cover.algo
        if retired:
            current = _other_algo_record(before)
            cover.algo = current
            cover.retired = (before,)
        image = _native_recon_cover_image(cover)
        staged = await rig.desk._prepare_native_recon_algo_chain(
            owner, cover, ((parent, (engine,)),)
        )
        assert staged.selections[0] is parent
        assert staged.target_steps[0][1][0] is engine
        assert engine[0] is parent[1]
        assert staged.staged.algo is (current if retired else final)
        assert staged.staged.retired == ((final,) if retired else cover.retired)
        assert staged.effect_steps == (parent, engine)
        assert _native_recon_cover_image(cover) == image
        with pytest.raises(ProtectionError, match="COMMIT_OWNER_REQUIRED"):
            rig.desk._install_native_recon_algo_chain(staged, object())
        assert _native_recon_cover_image(cover) == image
        rig.desk._abort_native_recon_algo_chain(staged)
        assert not staged.lock.locked()

    asyncio.run(scenario())


@pytest.mark.parametrize("damage", ["copied-parent", "reversed-step", "duplicate-target", "owner"])
def test_real_child_chain_refuses_wrong_original_predecessor_or_target_before_staging(
    damage: str,
) -> None:
    original = filled_rig()

    async def scenario() -> None:
        rig, owner, cover, parent, engine = await _real_child_case(original)
        image = _native_recon_cover_image(cover)
        if damage == "copied-parent":
            engine = (replace(engine[0]), *engine[1:])
        elif damage == "reversed-step":
            engine = (engine[1], engine[0], engine[2], engine[3])
        targets: tuple[tuple[_ParentStep, tuple[_EngineStep, ...]], ...] = ((parent, (engine,)),)
        if damage == "duplicate-target":
            targets = (*targets, *targets)
        with pytest.raises(ProtectionError, match="PROTECTION_NATIVE_CHAIN_"):
            await rig.desk._prepare_native_recon_algo_chain(
                _MemoryCheckpointData() if damage == "owner" else owner, cover, targets
            )
        assert _native_recon_cover_image(cover) == image
        assert rig.desk._native_recon_prepared == {}
        assert not rig.desk._locks[cover.trade.trade_id].locked()

    asyncio.run(scenario())


@pytest.mark.parametrize("damage", ["owner", "whole-before", "whole-after", "boolean-slot"])
def test_real_chain_rechecks_the_original_owner_and_complete_images_before_any_install(
    damage: str,
) -> None:
    original = filled_rig()

    async def scenario() -> None:
        rig, owner, cover, parent, engine = await _real_child_case(original)
        stage = await rig.desk._prepare_native_recon_algo_chain(
            owner, cover, ((parent, (engine,)),)
        )
        before = _native_recon_cover_image(cover)
        if damage == "owner":
            rig.desk._checkpoint_owner = _MemoryCheckpointData()
        elif damage == "whole-before":
            cover.incidents.append("ADVERSARIAL_ORIGINAL_BEFORE_IMAGE")
        elif damage == "whole-after":
            stage.staged.incidents.append("ADVERSARIAL_PREPARED_AFTER_IMAGE")
        else:
            object.__setattr__(stage, "slots", (False,))
        with pytest.raises(ProtectionError, match="PROTECTION_NATIVE_CHAIN_"):
            rig.desk._install_native_recon_algo_chain(stage, object())
        assert stage.lock.locked()
        assert cover.algo is parent[0]
        # Remove only deliberately injected test damage to retire this task's
        # actual lock. No restoration or publication authority is donated.
        rig.desk._checkpoint_owner = owner
        if damage == "whole-before":
            cover.incidents.pop()
        elif damage == "whole-after":
            stage.staged.incidents.pop()
        elif damage == "boolean-slot":
            object.__setattr__(stage, "slots", (None,))
        assert _native_recon_cover_image(cover) == before
        rig.desk._abort_native_recon_algo_chain(stage)
        assert not stage.lock.locked()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "damage", ["none", "child-before", "child-deadline", "child-id", "root", "sequence", "omitted"]
)
def test_closed_chain_data_keeps_parent_child_order_and_the_complete_original_root(
    damage: str,
) -> None:
    original = filled_rig()

    async def scenario() -> None:
        _rig, _owner, cover, parent, engine = await _real_child_case(original)
        snapshot = NativeProtectionSnapshot(
            cover.trade.trade_id,
            cover.binding.intent_id,
            "DECLARED_CHAIN_BOOT_DATA",
            _native_recon_cover_image(cover),
            "0" * 64,
        )
        image = NativeProtectionImage(
            cover.trade.scope.book,
            cover.trade.scope.venue_id,
            cover.trade.trade_id,
            cover.binding.intent_id,
            cover.trade.entry_client_ids,
            cover.trade.filled_quantity,
            _native_recon_cover_image(replace(cover, algo=engine[1])),
            snapshot.boot_id,
        )
        child = NativeAlgoChildStep(*engine, "all_orders")
        if damage == "child-before":
            child = replace(child, before=parent[0])
        elif damage == "child-deadline":
            child = replace(
                child,
                after=replace(
                    child.after,
                    protection_deadline_mono_ns=child.after.protection_deadline_mono_ns + 1,
                ),
            )
        elif damage == "child-id":
            result = child.evidence.result
            assert result is not None
            assert result.snapshot is not None
            changed = type(result.snapshot).model_validate(
                {**vars(result.snapshot), "order_id": "DECLARED_OTHER_OPAQUE_CHILD"}, strict=True
            )
            child = replace(
                child, evidence=replace(child.evidence, result=VenueResult(result.outcome, changed))
            )
        if damage == "root":
            image = replace(image, boot_id="DECLARED_DIFFERENT_BOOT_DATA")
        data = NativeAlgoChainCheckpoint(
            snapshot,
            image,
            (NativeAlgoTargetChain(parent, None if damage == "omitted" else child),),
            True if damage == "sequence" else 1,
            "1" * 64,
            "0" * 64,
            "2" * 64,
        )
        if damage == "none":
            assert _native_algo_chain_checkpoint_bytes(data)
            assert data.effect_steps == (parent, engine)
        else:
            with pytest.raises(RepositoryConflictError, match="RECON_ALGO_"):
                _native_algo_chain_checkpoint_bytes(data)

    asyncio.run(scenario())


def test_chain_observer_cancellation_keeps_the_same_original_task_and_cover_lock() -> None:
    original = filled_rig()

    async def scenario() -> None:
        rig, owner, cover, parent, engine = await _real_child_case(original)
        entered, release = asyncio.Event(), asyncio.Event()

        async def physical() -> None:
            stage = await rig.desk._prepare_native_recon_algo_chain(
                owner, cover, ((parent, (engine,)),)
            )
            entered.set()
            await release.wait()
            rig.desk._abort_native_recon_algo_chain(stage)

        actual = asyncio.create_task(physical())
        await entered.wait()

        async def observe() -> None:
            await asyncio.shield(actual)

        observer = asyncio.create_task(observe())
        await asyncio.sleep(0)
        observer.cancel()
        with pytest.raises(asyncio.CancelledError):
            await observer
        assert not actual.done()
        assert rig.desk._locks[cover.trade.trade_id].locked()
        assert cover.algo is parent[0]
        release.set()
        await actual
        assert not rig.desk._locks[cover.trade.trade_id].locked()

    asyncio.run(scenario())


def test_memory_checkpoint_data_cannot_authenticate_postcommit_cover_installation() -> None:
    original = filled_rig()

    async def scenario() -> None:
        rig, owner, cover, selected = await _case(original)
        stage = await rig.desk._prepare_native_recon_algo(owner, cover, selected)
        before = _native_recon_cover_image(cover)
        with pytest.raises(ProtectionError, match="COMMIT_OWNER_REQUIRED"):
            rig.desk._install_native_recon_algo(stage, object())
        assert _native_recon_cover_image(cover) == before
        assert stage.lock.locked()
        rig.desk._abort_native_recon_algo(stage)

    asyncio.run(scenario())


@pytest.mark.parametrize("damage", ["owner", "unregistered-cover", "mutable-staged-data"])
def test_actual_preparation_refuses_foreign_binding_or_changed_complete_data(damage: str) -> None:
    original = filled_rig()

    async def scenario() -> None:
        rig, owner, cover, selected = await _case(original)
        before = _native_recon_cover_image(cover)
        if damage == "owner":
            with pytest.raises(ProtectionError, match="OWNER_REQUIRED"):
                await rig.desk._prepare_native_recon_algo(_MemoryCheckpointData(), cover, selected)
        elif damage == "unregistered-cover":
            del rig.desk._covers[cover.trade.trade_id]
            with pytest.raises(ProtectionError, match="OWNER_REQUIRED"):
                await rig.desk._prepare_native_recon_algo(owner, cover, selected)
        else:
            stage = await rig.desk._prepare_native_recon_algo(owner, cover, selected)
            stage.staged.incidents.append("ADVERSARIAL_STAGED_DATA")
            with pytest.raises(ProtectionError, match="PREPARATION_CHANGED"):
                rig.desk._install_native_recon_algo(stage, object())
            assert stage.lock.locked()
            # Restore these same deliberately changed fixture bytes solely to
            # retire the actual original task's lock, never to pass publication.
            stage.staged.incidents.pop()
            rig.desk._abort_native_recon_algo(stage)
        assert _native_recon_cover_image(cover) == before

    asyncio.run(scenario())


@pytest.mark.parametrize("path", ["absence", "single", "group", "chain"])
@pytest.mark.parametrize("fault", ["error", "cancel"])
def test_preparation_constructor_failure_releases_only_its_actual_lock(  # noqa: PLR0915 -- Keep all four original locks, injected exception identity and healthy retry in one MODEL causal control.
    path: str, fault: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """MODEL cleanup only: no receipt, installation or native Source permission."""
    original = filled_rig()
    failure = (
        RuntimeError("DECLARED_PREPARATION_CONSTRUCTOR_FAILURE")
        if fault == "error"
        else asyncio.CancelledError("DECLARED_PREPARATION_CONSTRUCTOR_CANCEL")
    )

    class AbsenceData(_MemoryCheckpointData):
        def _validate_native_absence_commit(
            self, _desk: ProtectionDesk, _prepared: _NativeReconAbsencePreparation, _receipt: object
        ) -> None:
            pytest.fail("A MODEL preparation must never claim a physical absence COMMIT")

    async def scenario() -> None:  # noqa: PLR0915 -- Each branch uses its original constructor and abort with the same acquired lock.
        owner: _MemoryCheckpointData
        selected: _ParentStep | None = None
        selections: tuple[_ParentStep, ...] = ()
        targets: tuple[tuple[_ParentStep, tuple[_EngineStep, ...]], ...] = ()
        if path == "absence":
            rig, owner = original, AbsenceData()
            rig.desk._bind_native_checkpoint(owner)
            await rig.desk.protect(rig.binding, rig.fills)
            cover = rig.desk.cover(rig.binding.trade.trade_id)
        elif path == "group":
            rig, owner, cover, selections, _expected = await _group_case(original, "mixed")
        elif path == "chain":
            rig, owner, cover, parent, engine = await _real_child_case(original)
            targets = ((parent, (engine,)),)
        else:
            rig, owner, cover, selected = await _case(original)
        lock = rig.desk._locks[cover.trade.trade_id]
        image = _native_recon_cover_image(cover)
        calls = 0

        def fail_constructor(*args: object, **_kwargs: object) -> None:
            nonlocal calls
            calls += 1
            assert args[0] is rig.desk
            assert args[1] is owner
            assert args[2] is asyncio.current_task()
            assert args[3] is lock
            assert args[4] is cover
            assert lock.locked()
            assert rig.desk._native_recon_prepared == {}
            assert _native_recon_cover_image(cover) == image
            raise failure

        def held(prepared: _NativeReconHeldCover) -> None:
            assert prepared.lock is lock
            assert lock.locked()
            assert prepared.task is asyncio.current_task()
            assert rig.desk._native_recon_prepared == {cover.trade.trade_id: prepared}
            assert _native_recon_cover_image(cover) == image

        async def prepare_and_abort() -> None:
            if path == "absence":
                absence = await rig.desk._prepare_native_recon_absence(owner, cover)
                held(absence)
                rig.desk._abort_native_recon_absence(absence)
            elif path == "single":
                assert selected is not None
                single = await rig.desk._prepare_native_recon_algo(owner, cover, selected)
                held(single)
                rig.desk._abort_native_recon_algo(single)
            elif path == "group":
                group = await rig.desk._prepare_native_recon_algo_group(owner, cover, selections)
                held(group)
                rig.desk._abort_native_recon_algo_group(group)
            else:
                chain = await rig.desk._prepare_native_recon_algo_chain(owner, cover, targets)
                held(chain)
                rig.desk._abort_native_recon_algo_chain(chain)

        constructor = {
            "absence": "_NativeReconAbsencePreparation",
            "single": "_NativeReconAlgoPreparation",
            "group": "_NativeReconAlgoGroupPreparation",
            "chain": "_NativeReconAlgoChainPreparation",
        }[path]
        with monkeypatch.context() as changed:
            changed.setattr(protection_module, constructor, fail_constructor)
            with pytest.raises(type(failure)) as caught:
                await prepare_and_abort()
        assert caught.value is failure
        assert calls == 1
        assert not lock.locked()
        assert rig.desk._native_recon_prepared == {}
        assert _native_recon_cover_image(cover) == image
        await prepare_and_abort()
        assert not lock.locked()
        assert rig.desk._native_recon_prepared == {}
        assert _native_recon_cover_image(cover) == image

    asyncio.run(scenario())
