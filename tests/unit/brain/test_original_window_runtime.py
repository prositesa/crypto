"""Original-window controls using existing P7 journal, Core publisher and native test transport."""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import asynccontextmanager, suppress
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_slots import profiles
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import pack_builders as packs
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_original_window_p7_owner import BracketClock
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service import paper_v3_fixture as fixture
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Original keyless directory fixture.
from trader.agent.brain.prompts import compile_forecast_call
from trader.agent.brain.runtime import BrainJob, RuntimeRefusedError
from trader.agent.brain.timing import deadline_at_exchange
from trader.sys.service.brain_account_context import ContextIdentity, raw_call_bytes
from trader_domain.brain_ids import cycle_id_of
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_records import (
    AiCallRecordV3,
    AiDispatchRecordV3,
    CyclePolicySnapshotV1,
    CycleStartedRecordV3,
)
from trader_domain.brain_wire import BrainInvocationV2, LinkVerb
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS, WALL_CLOCK_ALLOWANCE_NS
from trader_safebox.attestd.accounts import AccountContextError, _decode
from trader_safebox.attestd.protocol import bind_call, decode_call
from trader_safebox.attestd.spawn_profile import _DEADLINE_MARGIN_MS

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.agent.brain.runtime import CallReceipt
    from trader_domain.brain_invocation import OriginalCallWindowV1
    from trader_domain.brain_records import OriginalDeadlineV1
    from trader_domain.brain_wire import BrainCallRequest

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@asynccontextmanager
async def _ready(tmp_path: Path, root: Path) -> AsyncIterator[fixture._P9ProducerWorld4]:
    reader = fixture.PendingReader()
    reader.release.set()
    # The original keyless fixture binds the real producer before STATUS/PROBE.
    async with fixture._p9_59_world(
        tmp_path, root, initial_snapshots=False, charter_reader=reader, native_invocations=True
    ) as given:
        yield given


def _planned(given: fixture._P9ProducerWorld4, *, legacy_start: bool = False) -> BrainJob:
    runtime, pack = given.runtime, given.pack
    producer = runtime._invocations
    assert producer is not None
    boundary = pack.as_of_exch_ms
    cycle = cycle_id_of(boundary)

    def original() -> OriginalDeadlineV1:
        return deadline_at_exchange(runtime.observe_timing(), boundary + 150_000)

    if legacy_start:
        deadline, window = original(), None
    else:
        deadline, window = producer.capture_original_call_window(
            original, observe=runtime.observe_timing
        )
    start = given.journal.append(
        CycleStartedRecordV3(
            at_utc_ns=given.clock.now_utc_ns(),
            cycle_id=cycle,
            boundary_exch_ms=boundary,
            pack_sha256=pack.content_sha256(),
            pack_ref=pack.pack_ref,
            symbols=tuple(sorted(pack.symbol_names())),
            providers=(P,),
            horizons_s=(3600, 14400),
            pool_min_ok=1,
            started=deadline.origin,
            forecast_deadline=deadline,
            original_call_window=window,
            original_cycle_policy=CyclePolicySnapshotV1(
                enabled=True,
                symbols=tuple(sorted(pack.symbol_names())),
                cycle_offset_s=30,
                forecast_deadline_s=120,
                horizons_s=(3600, 14400),
                max_repair=1,
            ),
        )
    )
    compiled = compile_forecast_call(
        runtime.forecast_routes()[0], cycle, pack, deadline.deadline_utc_ns, 0, None
    )
    plan = compiled.plan(
        provider_id=P,
        episode_id=None,
        symbol=None,
        round_no=0,
        attempt=0,
        started_record_hash=start.record_hash,
        episode_opened_record_hash=None,
        original_deadline=deadline,
        at_utc_ns=given.clock.now_utc_ns(),
    )
    return BrainJob(
        P, plan.request, None, None, 0, 0, pack, None, InvocationIntent.forecast(), plan=plan
    )


async def _before_terminal[T](observed: asyncio.Task[T], future: asyncio.Future[CallReceipt]) -> T:
    try:
        done, _ = await asyncio.wait(
            (observed, future), timeout=_WAIT_S, return_when=asyncio.FIRST_COMPLETED
        )
        if future in done:
            future.result()
        assert observed in done, "Core ended before reaching the expected admission stage"
        return observed.result()
    finally:
        if not observed.done():
            observed.cancel()
            with suppress(asyncio.CancelledError):
                await observed


async def _invocation(
    given: fixture._P9ProducerWorld4, future: asyncio.Future[CallReceipt]
) -> BrainCallRequest:
    channel = given.channels[P]
    frame = await _before_terminal(asyncio.create_task(channel.sent.get()), future)
    return channel.request_sent(frame, probe_request=False)


def test_old_start_without_original_window_holds_before_plan_append(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with _ready(tmp_path, owned_status_files) as given:
            job = _planned(given, legacy_start=True)
            before, budget = given.journal.replay(), given.runtime.budget.view(P)
            with pytest.raises(RuntimeRefusedError, match="ORIGINAL_CALL_WINDOW_UNAVAILABLE"):
                given.runtime.submit(job)
            assert given.journal.replay() == before
            assert given.runtime.budget.view(P) == budget
            assert given.channels[P].sent.empty()

    asyncio.run(run())


@pytest.mark.parametrize("changed", ["boot", "namespace"])
def test_saved_original_window_rejects_current_domain_change_before_queue(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, changed: str
) -> None:
    async def run() -> None:
        async with _ready(tmp_path, owned_status_files) as given:
            job = _planned(given)
            before = given.journal.replay()
            actual = status_data._IdentityData().measure()
            replacement = ContextIdentity(
                "11234567-0123-4567-89ab-0123456789ab" if changed == "boot" else actual.boot_id,
                "time:[7]" if changed == "namespace" else actual.time_namespace,
            )
            with monkeypatch.context() as source:
                source.setattr(status_data._IdentityData, "measure", lambda _self: replacement)
                with pytest.raises(RuntimeRefusedError, match="ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE"):
                    given.runtime.submit(job)
            assert given.journal.replay() == before
            assert given.channels[P].sent.empty()

    asyncio.run(run())


def test_expired_original_mono_is_not_renewed_by_wall_rollback(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with _ready(tmp_path, owned_status_files) as given:
            job = _planned(given)
            assert job.plan is not None
            before = given.journal.replay()
            origin = job.plan.original_deadline.origin.observation
            assert origin is not None
            duration = job.request.deadline_utc_ns - origin.host_utc_ns
            given.clock.advance_ns(duration + NS_PER_MS)
            given.clock.step_utc_ns(-2 * NS_PER_MS)
            with pytest.raises(RuntimeRefusedError, match="DEADLINE_ELAPSED"):
                given.runtime.submit(job)
            assert given.journal.replay() == before
            assert given.channels[P].sent.empty()

    asyncio.run(run())


def test_forward_corrected_receipt_keeps_original_native_call_and_parsed_answer(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with _ready(tmp_path, owned_status_files) as given:
            job = _planned(given)
            assert job.plan is not None
            future = given.runtime.submit(job)
            request = await _invocation(given, future)
            assert request == job.request
            origin = job.plan.original_deadline.origin.observation
            assert origin is not None
            original_end = origin.monotonic_ns + request.deadline_utc_ns - origin.host_utc_ns
            given.clock.advance_ns(original_end - given.clock.monotonic_ns() - 100 * NS_PER_MS)
            given.observations.offset_ns = 200 * NS_PER_MS
            observed = given.runtime.observe_timing()
            assert observed.exchange_ms is not None
            assert observed.exchange_ms > job.plan.original_deadline.deadline_exch_ms
            text = json.dumps(packs.forecast_answer(given.pack))
            native = fixture._p9_97_native_answer(given, P, request, text)
            receipt = given.runtime.receive(given.sessions[P], native)
            assert receipt is await asyncio.wait_for(future, _WAIT_S)
            assert receipt is not None
            assert isinstance(receipt.parsed, Parsed)
            saved = next(e for e in given.journal.replay() if e.record_hash == receipt.journal_hash)
            assert isinstance(saved.record, AiCallRecordV3)
            assert saved.record.result == native
            assert saved.record.received == observed
            assert given.runtime.budget.view(P).in_flight == 0

    asyncio.run(run())


def test_forward_wall_label_does_not_retire_original_inflight_slot(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with _ready(tmp_path, owned_status_files) as given:
            job = _planned(given)
            assert job.plan is not None
            future = given.runtime.submit(job)
            request = await _invocation(given, future)
            debit = next(
                e.record for e in given.journal.replay() if isinstance(e.record, AiDispatchRecordV3)
            )
            assert given.runtime.budget.view(P).in_flight == 1
            given.clock.advance_ns(request.deadline_utc_ns - given.clock.now_utc_ns() - NS_PER_MS)
            given.clock.step_utc_ns(2 * NS_PER_MS)
            assert given.clock.now_utc_ns() > debit.deadline_utc_ns
            assert given.runtime.budget.view(P).in_flight == 1
            future.cancel()

    asyncio.run(run())


def _actual_late_forecast(
    given: fixture._P9ProducerWorld4, boundary: int
) -> tuple[BrainJob, OriginalCallWindowV1]:
    policy = given.cycle._policy()
    pack = given.pack
    original = given.runtime._invocations
    assert original is not None
    deadline, window = original.capture_original_call_window(
        lambda: given.cycle._original_deadline(boundary, policy),
        observe=given.runtime.observe_timing,
    )
    cycle_id = cycle_id_of(boundary)
    routes = given.runtime.forecast_routes()
    start = given.cycle._start_record(
        cycle_id, boundary, pack, routes, policy, deadline, original_call_window=window
    )
    compiled = compile_forecast_call(routes[0], cycle_id, pack, deadline.deadline_utc_ns, 0, None)
    plan = compiled.plan(
        provider_id=P,
        episode_id=None,
        symbol=None,
        round_no=0,
        attempt=0,
        started_record_hash=start.record_hash,
        episode_opened_record_hash=None,
        original_deadline=deadline,
        at_utc_ns=given.clock.now_utc_ns(),
    )
    return (
        BrainJob(
            P, plan.request, None, None, 0, 0, pack, None, InvocationIntent.forecast(), plan=plan
        ),
        window,
    )


def _assert_occupied_while_native_permit_is_current(
    given: fixture._P9ProducerWorld4, invocation: BrainInvocationV2, window: OriginalCallWindowV1
) -> None:
    wire = raw_call_bytes(invocation)
    digest = hashlib.sha256(wire).hexdigest()
    path = given.status_owner.root / "calls" / f"{invocation.context.call_id}.{digest}.json"
    raw = path.read_bytes()
    call = bind_call(decode_call(wire), peer_uid=invocation.context.runner_uid, profiles=profiles())
    metadata = loads_strict(raw)
    assert isinstance(metadata, dict)
    expiry = metadata["expires_mono_ns"]
    assert type(expiry) is int

    def permit(at: int) -> None:
        binding = _decode(
            raw,
            call.profile,
            clock_ns=at,
            boot_id=window.boot_id,
            time_namespace=window.time_namespace,
            call=call,
        )
        assert binding.account_id == invocation.request.account_id

    now = given.clock.monotonic_ns()
    permit(now)  # Unrelated codec/profile/path failures cannot look like an expired permit.
    assert (
        call.profile.timeout_budget_ms(
            category=call.request.kind.value, remaining_ms=(expiry - now) // NS_PER_MS
        )
        > 0
    )
    assert given.runtime.budget.view(P).in_flight == 1
    given.clock.advance_ns(window.expires_mono_ns - now)
    in_flight = given.runtime.budget.view(P).in_flight
    assert path.read_bytes() == raw
    try:
        permit(given.clock.monotonic_ns())
    except AccountContextError:
        still_current = False
    else:
        still_current = True
    assert not still_current or in_flight == 1, (
        f"attestd permit expires at {expiry}; original cap is {window.expires_mono_ns}; "
        f"Runtime still holds {in_flight} slots"
    )


def test_retained_attestd_permit_cannot_outlive_ordinary_slot_occupation(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        boundary = packs.AS_OF_MS
        # Seed all fixture records near the original 30s offset + 600s forecast cutoff.
        end = (boundary + 630_000) * NS_PER_MS
        seed = end - _DEADLINE_MARGIN_MS * NS_PER_MS - WALL_CLOCK_ALLOWANCE_NS
        reader = fixture.PendingReader()
        with monkeypatch.context() as declared:
            declared.setattr(fixture, "BracketClock", lambda _start: BracketClock(seed))
            async with fixture._p9_59_world(
                tmp_path,
                owned_status_files,
                initial_snapshots=False,
                charter_reader=reader,
                native_invocations=True,
            ) as given:
                job, window = _actual_late_forecast(given, boundary)
                assert job.request.deadline_utc_ns == end
                future = given.runtime.submit(job)
                try:
                    entered = await _before_terminal(
                        asyncio.create_task(reader.entered.get()), future
                    )
                    assert entered == window.expires_mono_ns
                    # Positive progress of both clocks from the actual budget anchor; only
                    # their relationship changes within the existing 20ms AAL allowance.
                    given.clock.advance_ns(3 * NS_PER_MS)
                    given.clock.step_utc_ns(-2 * NS_PER_MS)
                    assert given.clock.now_utc_ns() == seed + NS_PER_MS
                    reader.release.set()
                    sent = await _before_terminal(
                        asyncio.create_task(given.channels[P].sent.get()), future
                    )
                    assert sent.verb is LinkVerb.CALL_INVOKE_V2
                    native = sent.body
                    assert isinstance(native, BrainInvocationV2)
                    assert native.request == job.request
                    _assert_occupied_while_native_permit_is_current(given, native, window)
                finally:
                    reader.release.set()
                    future.cancel()

    asyncio.run(run())
