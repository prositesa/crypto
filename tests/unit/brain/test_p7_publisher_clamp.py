"""Original P7 protected publication, with only an externally moved fixture clock."""

from __future__ import annotations

import asyncio
import hashlib
from contextlib import suppress
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_slots import profiles
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import pack_builders as packs
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_original_window_p7_owner import BracketClock
from tests.unit.service import paper_v3_fixture as fixture
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Use the existing keyless context fixture.
from trader.agent.brain.prompts import compile_forecast_call
from trader.agent.brain.runtime import BrainJob, RuntimeRefusedError
from trader.sys.service.brain_account_context import raw_call_bytes
from trader_domain.brain_ids import cycle_id_of
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_wire import BrainInvocationV2, LinkVerb
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS, WALL_CLOCK_ALLOWANCE_NS
from trader_safebox.attestd.accounts import AccountContextError, _decode
from trader_safebox.attestd.protocol import bind_call, decode_call
from trader_safebox.attestd.spawn_profile import _DEADLINE_MARGIN_MS

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.runtime import CallReceipt
    from trader_domain.brain_invocation import OriginalCallWindowV1
    from trader_domain.brain_records import JournalEntry
    from trader_domain.brain_wire import NativeBrainInvocation
    from trader_domain.clock import ManualClock

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _original_forecast(
    given: fixture._P9ProducerWorld4, boundary: int
) -> tuple[BrainJob, OriginalCallWindowV1]:
    policy = given.cycle._policy()
    publisher = given.runtime._invocations
    assert publisher is not None
    deadline, window = publisher.capture_original_call_window(
        lambda: given.cycle._original_deadline(boundary, policy),
        observe=given.runtime.observe_timing,
    )
    cycle_id = cycle_id_of(boundary)
    routes = given.runtime.forecast_routes()
    pack = given.pack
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


def _assert_protected_export(
    raw: bytes, frame: BrainInvocationV2, now: int, original: OriginalCallWindowV1
) -> None:
    wire = raw_call_bytes(frame)
    call = bind_call(decode_call(wire), peer_uid=frame.context.runner_uid, profiles=profiles())

    def decode(at: int) -> None:
        admitted = _decode(
            raw,
            call.profile,
            clock_ns=at,
            boot_id=original.boot_id,
            time_namespace=original.time_namespace,
            call=call,
        )
        assert admitted.account_id == frame.request.account_id

    decode(now)
    saved = loads_strict(raw)
    assert isinstance(saved, dict)
    assert saved["issued_mono_ns"] == now
    assert saved["expires_mono_ns"] == original.expires_mono_ns
    with pytest.raises(AccountContextError):
        decode(original.expires_mono_ns)


def _move_before_publish(clock: ManualClock, window: OriginalCallWindowV1, case: str) -> None:
    if case == "rollback":
        clock.advance_ns(3 * NS_PER_MS)
        clock.step_utc_ns(-2 * NS_PER_MS)
    else:
        remaining = window.expires_mono_ns - clock.monotonic_ns()
        clock.advance_ns(remaining - (NS_PER_MS if case == "forward" else 0))
        if case == "forward":
            clock.step_utc_ns(2 * NS_PER_MS)


def _observe_sender_result(
    future: asyncio.Future[CallReceipt], *, forwarded_after_publication: bool
) -> None:
    try:
        future.result()
    except RuntimeRefusedError as error:
        # The separately owned Runtime can still expire its legacy wall-bound caller.
        # The channel must have actually sent before this known independent effect.
        if not forwarded_after_publication or error.code != "DEADLINE_ELAPSED":
            raise


async def _observe_original_native_cap(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    boundary = packs.AS_OF_MS
    # Existing original 30s offset plus 600s FORECAST bound from the fixture.
    end = (boundary + 630_000) * NS_PER_MS
    seed = end - _DEADLINE_MARGIN_MS * NS_PER_MS - WALL_CLOCK_ALLOWANCE_NS
    charter = fixture.PendingReader()
    charter.release.set()
    with monkeypatch.context() as declared:
        declared.setattr(fixture, "BracketClock", lambda _start: BracketClock(seed))
        async with fixture._p9_59_world(
            tmp_path,
            owned_status_files,
            initial_snapshots=False,
            charter_reader=charter,
            native_invocations=True,
        ) as given:
            job, original = _original_forecast(given, boundary)
            assert job.request.deadline_utc_ns == end
            publisher = given.status_owner.publisher
            publish = publisher.publish_invocation
            entered: list[NativeBrainInvocation] = []

            def observed(
                frame: NativeBrainInvocation, debit: JournalEntry, invocation: JournalEntry
            ) -> None:
                # Move only the external test clock at the same original publication
                # call. Upstream Runtime's older UTC checks cannot consume this event.
                entered.append(frame)
                _move_before_publish(given.clock, original, case)
                publish(frame, debit, invocation)

            declared.setattr(publisher, "publish_invocation", observed)
            future = given.runtime.submit(job)
            incoming = asyncio.create_task(given.channels[P].sent.get())
            try:
                done, _ = await asyncio.wait(
                    (incoming, future), timeout=_WAIT_S, return_when=asyncio.FIRST_COMPLETED
                )
                (frame,) = entered
                assert isinstance(frame, BrainInvocationV2)
                assert frame.request == job.request
                digest = hashlib.sha256(raw_call_bytes(frame)).hexdigest()
                path = owned_status_files / "calls" / f"{frame.context.call_id}.{digest}.json"
                if case == "mono-expired":
                    assert future in done
                    assert incoming not in done
                    with pytest.raises(RuntimeRefusedError, match=r"^DELIVERY_UNCERTAIN$"):
                        future.result()
                    assert given.clock.monotonic_ns() == original.expires_mono_ns
                    assert not path.exists()
                else:
                    if future in done:
                        _observe_sender_result(
                            future,
                            forwarded_after_publication=case == "forward" and incoming in done,
                        )
                    assert incoming in done, "original protected publication did not send"
                    sent = incoming.result()
                    assert sent.verb is LinkVerb.CALL_INVOKE_V2
                    assert sent.body == frame
                    if case == "forward":
                        assert given.clock.now_utc_ns() > job.request.deadline_utc_ns
                    _assert_protected_export(
                        path.read_bytes(), frame, given.clock.monotonic_ns(), original
                    )
            finally:
                future.cancel()
                incoming.cancel()
                with suppress(asyncio.CancelledError):
                    await incoming


@pytest.mark.parametrize("case", ["rollback", "forward", "mono-expired"])
def test_original_forecast_export_uses_its_immutable_native_cap(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    asyncio.run(_observe_original_native_cap(tmp_path, owned_status_files, monkeypatch, case))
