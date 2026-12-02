"""Original per-call SelfReview gap through actual production composition.

Market, charter and provider facts are explicit unit DATA. The actual owned
STATUS, compiler, queue, debit, INVALID completion and repair are exercised;
this supplies no provider inference, native image or financial authority.
"""

from __future__ import annotations

import asyncio
import hashlib
from contextlib import suppress
from dataclasses import replace
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_admin import request
from tests.unit.brain.test_budget import P, policy
from tests.unit.brain.test_original_timing_runtime import Channel
from tests.unit.brain.test_pack_builder import COUNTS, CUT, Facts
from tests.unit.brain.test_prompt_compiler import REPAIR_SEPARATOR
from tests.unit.brain.test_runtime import TREE
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing explicit owned-file STATUS fixture.
from tests.unit.service.test_brain_daily_snapshots import UnitObservedTime
from trader.agent.brain.cycle import CycleRun
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild, PackBuilder, PackPolicy
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, BrainRuntime
from trader.config.brain_keys import AI_EARLY_CYCLE_OFFSET_S
from trader.config.secret_scan import looks_like_prompt_secret
from trader.sys.service.brain_cycle import cycle_policy, production_cycle
from trader.sys.service.brain_packs import PackStore
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import Role
from trader_domain.brain_pack import EvidencePack, InvalidOutputs, pack_bytes
from trader_domain.brain_records import AiCallRecordV3, AiDispatchRecordV3, CheckStatus
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import BrainCallRequest, BrainReason, LinkFrame, LinkVerb
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from pathlib import Path


WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def pack_in(requested: BrainCallRequest) -> EvidencePack:
    document, separator, _message = requested.user_text.partition(REPAIR_SEPARATOR)
    assert separator == REPAIR_SEPARATOR
    value = loads_strict(document.encode("ascii"))
    assert isinstance(value, dict)
    return EvidencePack.model_validate_json(canonical_bytes(value["pack"]), strict=True)


async def frame_or_cycle(channel: Channel, running: asyncio.Task[CycleRun]) -> LinkFrame:
    """Expose the original terminal cycle instead of waiting for an impossible frame."""
    frame = asyncio.create_task(channel.sent.get())
    try:
        completed, _pending = await asyncio.wait(
            (frame, running), timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
        )
        if frame in completed:
            return frame.result()
        if running in completed:
            result = running.result()  # Preserve an actual cycle exception unchanged.
            raise AssertionError(f"original cycle ended before a call frame: {result.state}")
        raise TimeoutError("functional wait elapsed before a frame or original cycle completion")
    finally:
        if not frame.done():
            frame.cancel()
        with suppress(asyncio.CancelledError):
            await frame


def test_actual_invalid_completion_reaches_its_own_production_repair_self_review(  # noqa: PLR0915 -- Preserve one actual journal/compiler/debit/repair lifetime.
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- All owners retire even when the original gap assertion fails.
        offset = AI_EARLY_CYCLE_OFFSET_S.default.value
        assert type(offset) is int
        clock = ManualClock((CUT + offset * 1000) * NS_PER_MS)
        journal_path, pack_path = tmp_path / "journal", tmp_path / "packs"
        journal_path.mkdir(mode=0o700)
        pack_path.mkdir(mode=0o700)
        with (
            BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal,
            PackStore(pack_path) as packs,
        ):
            runtime = BrainRuntime(
                journal,
                clock,
                policy(),
                {P: replace(CLAUDE_SPEC, tree_sha256=TREE)},
                {(P, "forecaster"): old.MODEL},
                prompt_guard=looks_like_prompt_secret,
                charter_hash=lambda: "c" * 64,
            )
            exchange = UnitObservedTime(clock)
            runtime.bind_timing_observer(exchange.observe)
            async with status_data.owned_runtime(runtime, owned_status_files, tmp_path) as owner:
                channel = Channel(journal)
                connected = await owner.connect(channel)
                await runtime.start()
                files = owner.controller._files
                changed = owner.controller.handle(
                    request(
                        files,
                        changes=(
                            aw.SettingChangeV2(key="ai.early.enabled", value=True),
                            aw.SettingChangeV2(key="ai.early.symbols", value=("BTCUSDT",)),
                        ),
                    )
                )
                assert isinstance(changed, aw.AdminStateV2)
                assert changed.state == "APPLIED"
                assert cycle_policy(files).cycle_offset_s == offset
                # Every real configuration write clears existing canaries.
                # Complete the original owned probe after this HUMAN write.
                assert runtime.forecast_routes() == ()
                configured_model = runtime._models[P, "forecaster"]
                assert configured_model == old.MODEL
                probe = connected.probe(clock)
                assert probe.request.model_id == configured_model
                probe_future = runtime.submit(probe)
                await asyncio.wait_for(channel.sent.get(), WAIT_S)
                runtime.receive(connected.session, connected.answer(clock, probe))
                await asyncio.wait_for(probe_future, WAIT_S)
                routes = runtime.forecast_routes()
                assert len(routes) == 1
                assert routes[0].provider_id is P
                assert routes[0].account_id == connected.account
                assert routes[0].model_id == configured_model
                builder = PackBuilder(Facts(), PackPolicy(COUNTS))
                stored: list[EvidencePack] = []

                def build(cut: int, symbols: tuple[str, ...]) -> PackBuild:
                    built = builder.build(cut, symbols)
                    assert built.pack is not None
                    receipt = packs.put(built.pack)
                    restored = packs.get(receipt.content_sha256)
                    assert restored is not None
                    assert pack_bytes(restored) == pack_bytes(built.pack)
                    assert restored.self_review is None
                    stored.append(restored)
                    return PackBuild(restored, built.skipped)

                engine = production_cycle(runtime, files, build, exchange, packs)
                running = asyncio.create_task(engine.run_boundary(CUT))
                try:
                    first = await frame_or_cycle(channel, running)
                    assert first.verb is LinkVerb.CALL_REQUEST
                    assert isinstance(first.body, BrainCallRequest)
                    assert len(stored) == 1
                    market_pack = stored[0]
                    job = BrainJob(P, first.body, None, None, 0, 0, market_pack, None)
                    invalid = connected.answer(
                        clock,
                        job,
                        output_json="{}",
                        output_sha256=hashlib.sha256(b"{}").hexdigest(),
                    )
                    completed = runtime.receive(connected.session, invalid)
                    assert completed is not None
                    entry = next(
                        row for row in journal.replay() if row.record_hash == completed.journal_hash
                    )
                    assert isinstance(entry.record, AiCallRecordV3)
                    assert entry.record.check is CheckStatus.ABSTAIN
                    assert entry.record.check_reason is BrainReason.INVALID_OUTPUT
                    assert entry.record.check_message is not None
                    repair = await frame_or_cycle(channel, running)
                    assert repair.verb is LinkVerb.CALL_REQUEST
                    assert isinstance(repair.body, BrainCallRequest)
                    assert repair.body.request_id != first.body.request_id
                    assert repair.body.account_id == first.body.account_id == connected.account
                    assert repair.body.role is Role.FORECASTER
                    assert repair.body.deadline_utc_ns == first.body.deadline_utc_ns
                    assert entry.record.check_message in repair.body.user_text
                    debits = tuple(
                        row.record
                        for row in journal.replay()
                        if isinstance(row.record, AiDispatchRecordV3)
                    )
                    assert len(debits) == 2
                    overlay = pack_in(repair.body)
                    assert overlay.content_sha256() == market_pack.content_sha256()
                    assert packs.get(market_pack.content_sha256()) == market_pack
                    review = overlay.self_review
                    assert review is not None, (
                        "actual production repair omitted code-built review "
                        "of its own completed INVALID"
                    )
                    assert isinstance(review.invalid_outputs, InvalidOutputs)
                    assert review.invalid_outputs.count_7d == 1
                    assert review.invalid_outputs.last[-1].message == entry.record.check_message
                finally:
                    try:
                        try:
                            await engine.close()
                        finally:
                            (result,) = await asyncio.wait_for(
                                asyncio.gather(running, return_exceptions=True), WAIT_S
                            )
                            if isinstance(result, BaseException) and not isinstance(
                                result, asyncio.CancelledError
                            ):
                                raise result
                            assert isinstance(result, (CycleRun, asyncio.CancelledError))
                    finally:
                        await runtime.close()

    asyncio.run(run())
