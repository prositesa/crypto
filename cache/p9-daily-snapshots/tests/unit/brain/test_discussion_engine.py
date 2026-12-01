"""Actual B9 journal-bound preparation/terminal safety, no provider readiness claim.

The real runtime and journal are used. Empty advisory seats deliberately yield
NO_DECISION; this does not qualify a DECIDED multi-provider path. Each safety
control has a one-place source mutant, kept in memory only. No provider tool,
network, production clock or invented exchange-time recovery is involved.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Final

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import test_candidates as fixture
from tests.unit.brain.discussion_builders import advice
from tests.unit.brain.pack_builders import ACCOUNT, AS_OF_MS, CYCLE
from tests.unit.brain.test_runtime import activation, owner
from trader.agent.brain import candidates
from trader.agent.brain import discussion_engine as engine
from trader.agent.brain.debate import Episode, RoleCall
from trader.agent.brain.discussion import calibration_numbers
from trader.agent.brain.discussion_engine import (
    DiscussionEngine,
    DiscussionRefusedError,
    EpisodeLedger,
    SeatRoute,
    episode_ledger,
)
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader_domain.brain_calibration import CellCalibration, calibration_snapshot
from trader_domain.brain_catalog import ProviderId, Role, TermsStatus
from trader_domain.brain_context import prepare_grounded_context
from trader_domain.brain_ensemble import Candidate, EnsemblePolicy, OutcomeKind
from trader_domain.brain_ids import episode_id_of, request_id_of
from trader_domain.brain_outputs import SchemaMode
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    BrainAdminRecord,
    CalibrationSnapshotRecord,
    CheckStatus,
    DecisionRecord,
)
from trader_domain.brain_wire import BrainCallRequest, BrainReason, CallPurpose
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

    from trader.agent.brain.discussion import RoundMaterial
    from trader.agent.brain.runtime import CallReceipt
    from trader_domain.brain_context import PreparedGroundedContext
    from trader_domain.brain_pack import EvidencePack

SOURCE: Final = Path(engine.__file__).read_text(encoding="utf-8")
POLICY: Final = EnsemblePolicy()


class EmptySeats:
    def decision_routes(self, role: Role) -> tuple[SeatRoute, ...]:
        del role
        return ()


def prepared_chain() -> tuple[fixture.Chain, str]:
    chain = fixture.open_chain(AS_OF_MS)
    cycle = fixture.add_cycle(chain, fixture.Spec(AS_OF_MS, btc=(fixture.UP, fixture.FLAT)))
    fixture.add_pools(chain, cycle)
    fixture.gate(chain, cycle, candidates)
    return chain, episode_id_of(cycle, fixture.BTC)


def debit(chain: fixture.Chain, episode: str, *, attempt: int = 0) -> AiDispatchRecord:
    sample = next(
        entry.record for entry in chain.entries if isinstance(entry.record, AiDispatchRecord)
    )
    at = fixture.OWNER_NOW_NS + attempt * 2
    return AiDispatchRecord.model_validate(
        {
            **sample.model_dump(mode="python"),
            "at_utc_ns": at,
            "request_id": request_id_of(episode, Role.BULL, fixture.A, attempt, round_no=1),
            "episode_id": episode,
            "symbol": fixture.BTC,
            "role": Role.BULL,
            "round_no": 1,
            "attempt": attempt,
            "output_schema_id": "brain.advisor.v1",
            "deadline_utc_ns": fixture.OWNER_NOW_NS + 100_000_000_000,
        },
        strict=True,
    )


def completed(row: AiDispatchRecord, *, invalid: bool = False) -> AiCallRecord:
    payload = '{"invalid":true}' if invalid else advice("BULL").model_dump_json()
    # The result of the debit's own BULL request; a FORECASTER call_record cannot carry it.
    result = fixture.call_result(row.request_id, payload, row.at_utc_ns + 1)
    return AiCallRecord.model_validate(
        {
            "at_utc_ns": row.at_utc_ns + 1,
            "request_id": row.request_id,
            "cycle_id": row.cycle_id,
            "episode_id": row.episode_id,
            "symbol": row.symbol,
            "role": row.role,
            "purpose": row.purpose,
            "round_no": row.round_no,
            "attempt": row.attempt,
            "output_schema_id": row.output_schema_id,
            "pack_sha256": row.pack_sha256,
            "pack_ref": row.pack_ref,
            "prompt_sha256": row.prompt_sha256,
            "deadline_utc_ns": row.deadline_utc_ns,
            "result": result,
            "check": CheckStatus.ABSTAIN if invalid else CheckStatus.PARSED,
            "check_reason": BrainReason.INVALID_OUTPUT if invalid else None,
            "check_message": "invalid fixture" if invalid else None,
        },
        strict=True,
    )


def check_ledger_retains_dispatch_without_completion(module: ModuleType) -> None:
    chain, episode = prepared_chain()
    issued = debit(chain, episode)
    chain.add(issued)
    found = module.episode_ledger(chain.entries, episode)
    assert found.dispatches == (issued,)
    assert found.answers == ()


def check_duplicate_dispatch_refuses(module: ModuleType) -> None:
    chain, episode = prepared_chain()
    issued = debit(chain, episode)
    chain.add(issued)
    chain.add(issued)
    with pytest.raises(module.DiscussionRefusedError, match="DISCUSSION_DUPLICATE_DISPATCH"):
        module.episode_ledger(chain.entries, episode)


def check_call_must_bind_original_debit(module: ModuleType) -> None:
    chain, episode = prepared_chain()
    issued = debit(chain, episode)
    chain.add(issued)
    answer = completed(issued)
    changed = answer.model_copy(update={"prompt_sha256": canonical_sha256("another prompt")})
    chain.add(changed)
    with pytest.raises(module.DiscussionRefusedError, match="DISCUSSION_CALL_BINDING_REFUSED"):
        module.episode_ledger(chain.entries, episode)


def check_repair_requires_actual_invalid_output(module: ModuleType) -> None:
    chain, episode = prepared_chain()
    issued = debit(chain, episode)
    chain.add(issued)
    chain.add(completed(issued))
    chain.add(debit(chain, episode, attempt=1))
    with pytest.raises(module.DiscussionRefusedError, match="DISCUSSION_REPAIR_NOT_INVALID_OUTPUT"):
        module.episode_ledger(chain.entries, episode)


def check_missing_preparer_never_submits(module: ModuleType, directory: Path) -> None:
    directory.mkdir(mode=0o700)

    async def run() -> None:
        clock = ManualClock(fixture.OWNER_NOW_NS)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            chain, cycle = fixture.pooled_journal(
                journal, clock, fixture.Spec(AS_OF_MS, btc=(fixture.UP, fixture.FLAT))
            )
            fixture.gate(chain, cycle, candidates)
            runtime = owner(journal, clock, charter=True)
            before = journal.replay()
            instance = module.DiscussionEngine(
                runtime,
                clock,
                seats=EmptySeats(),
                prepare=None,
                marks=lambda _symbol: None,
                exchange_ms=lambda: AS_OF_MS + 600_000,
                load_pack=chain.packs.get,
                policy=POLICY,
            )
            result = await instance.run(episode_id_of(cycle, fixture.BTC))
            assert result.reason == "DISCUSSION_CONTEXT_OWNER_UNAVAILABLE"
            assert result.decision_hash is None
            assert journal.replay() == before
            await runtime.close()

    asyncio.run(run())


def check_restart_never_renews_dispatch(module: ModuleType, directory: Path) -> None:
    directory.mkdir(mode=0o700)

    async def run() -> None:
        clock = ManualClock(fixture.OWNER_NOW_NS)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            chain, cycle = fixture.pooled_journal(
                journal, clock, fixture.Spec(AS_OF_MS, btc=(fixture.UP, fixture.FLAT))
            )
            fixture.gate(chain, cycle, candidates)
            episode = episode_id_of(cycle, fixture.BTC)
            chain.add(debit(chain, episode))
            runtime = owner(journal, clock, charter=True)
            before = journal.replay()
            instance = module.DiscussionEngine(
                runtime,
                clock,
                seats=EmptySeats(),
                prepare=never_prepare,
                marks=lambda _symbol: Decimal(67000),
                exchange_ms=lambda: AS_OF_MS + 600_000,
                load_pack=chain.packs.get,
                policy=POLICY,
            )
            result = await instance.run(episode)
            assert result.reason == "DISCUSSION_EXCHANGE_DEADLINE_UNAVAILABLE"
            assert result.decision_hash is None
            assert journal.replay() == before
            await runtime.close()

    asyncio.run(run())


LEDGER_CONTROLS: Final = (
    (
        "dispatch-without-answer",
        check_ledger_retains_dispatch_without_completion,
        "return EpisodeLedger(tuple(debits.values()),",
        "return EpisodeLedger((),",
    ),
    (
        "duplicate-dispatch",
        check_duplicate_dispatch_refuses,
        "if row.request_id in debits:",
        "if False:",
    ),
    (
        "bound-call",
        check_call_must_bind_original_debit,
        "if debit is None or not _binding(row, debit, debit_hashes.get(row.request_id)):",
        "if debit is None:",
    ),
    (
        "repair-only-invalid",
        check_repair_requires_actual_invalid_output,
        "if failed is None or failed.check_reason is not BrainReason.INVALID_OUTPUT:",
        "if failed is None:",
    ),
)
OWNER_CONTROLS: Final = (
    (
        "preparer-required",
        check_missing_preparer_never_submits,
        (
            "self._board(entries, episode)  # Refuse unknown prior dispatch before any call.\n"
            "        if self._prepare is None:\n"
            '            raise DiscussionRefusedError("DISCUSSION_CONTEXT_OWNER_UNAVAILABLE")'
        ),
        (
            "self._board(entries, episode)  # Refuse unknown prior dispatch before any call.\n"
            "        if False:\n"
            '            raise DiscussionRefusedError("DISCUSSION_CONTEXT_OWNER_UNAVAILABLE")'
        ),
    ),
    (
        "restart-never-resubmits",
        check_restart_never_renews_dispatch,
        (
            "if original is None:\n"
            "                raise DiscussionRefusedError("
            '"DISCUSSION_EXCHANGE_DEADLINE_UNAVAILABLE")'
        ),
        "if original is None:\n                continue",
    ),
)


def mutant(old: str, new: str) -> ModuleType:
    assert SOURCE.count(old) == 1
    return fixture.loaded(
        "discussion_engine_mutant",
        compile(SOURCE.replace(old, new), "discussion_engine_mutant.py", "exec"),
    )


def killed(check: Callable[[ModuleType], None], subject: ModuleType) -> bool:
    try:
        check(subject)
    except (Exception, pytest.fail.Exception):  # noqa: BLE001 - mutation assertion outcome
        return True
    return False


@pytest.mark.parametrize(
    ("check", "old", "new"),
    [row[1:] for row in LEDGER_CONTROLS],
    ids=[row[0] for row in LEDGER_CONTROLS],
)
def test_ledger_control_and_mutant(check: Callable[[ModuleType], None], old: str, new: str) -> None:
    check(engine)
    assert killed(check, mutant(old, new))


@pytest.mark.parametrize(
    ("check", "old", "new"),
    [row[1:] for row in OWNER_CONTROLS],
    ids=[row[0] for row in OWNER_CONTROLS],
)
def test_owner_control_and_mutant(
    tmp_path: Path, check: Callable[[ModuleType, Path], None], old: str, new: str
) -> None:
    check(engine, tmp_path / "original")
    assert killed(lambda subject: check(subject, tmp_path / "mutant"), mutant(old, new))


def test_actual_invalid_output_allows_one_repair_and_preserves_both_debits() -> None:
    chain, episode = prepared_chain()
    first = debit(chain, episode)
    chain.add(first)
    chain.add(completed(first, invalid=True))
    second = debit(chain, episode, attempt=1)
    chain.add(second)
    chain.add(completed(second))
    found = episode_ledger(chain.entries, episode)
    assert isinstance(found, EpisodeLedger)
    assert found.dispatches == (first, second)
    assert len(found.answers) == 2
    assert found.answers[0].reason is BrainReason.INVALID_OUTPUT
    assert found.answers[1].answer == advice("BULL")


def test_a_policy_that_is_not_an_ensemble_policy_is_refused() -> None:
    with pytest.raises(DiscussionRefusedError, match="DISCUSSION_OWNER_REQUIRED"):
        DiscussionEngine(
            None,  # type: ignore[arg-type]
            ManualClock(fixture.OWNER_NOW_NS),
            seats=EmptySeats(),
            prepare=None,
            marks=lambda _symbol: None,
            exchange_ms=lambda: AS_OF_MS,
            load_pack=lambda _sha: None,
            policy=POLICY.min_edge,  # type: ignore[arg-type]
        )


def never_prepare(*args: object, **kwargs: object) -> PreparedGroundedContext:
    del args, kwargs
    raise AssertionError("an empty route roster calls no preparer")


def test_terminal_unavailable_is_written_once_and_replayed_without_seats(tmp_path: Path) -> None:
    async def run() -> None:
        clock = ManualClock(fixture.OWNER_NOW_NS)
        with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
            chain, cycle = fixture.pooled_journal(
                journal, clock, fixture.Spec(AS_OF_MS, btc=(fixture.UP, fixture.FLAT))
            )
            fixture.gate(chain, cycle, candidates)
            runtime = owner(journal, clock, charter=True)
            instance = DiscussionEngine(
                runtime,
                clock,
                seats=EmptySeats(),
                prepare=never_prepare,
                marks=lambda _symbol: Decimal(67000),
                exchange_ms=lambda: AS_OF_MS + 600_000,
                load_pack=chain.packs.get,
                policy=POLICY,
            )
            episode = episode_id_of(cycle, fixture.BTC)
            result = await instance.run(episode)
            assert result.reason is None
            assert result.decision_hash is not None
            written = journal.replay()
            decisions = [
                entry.record for entry in written if isinstance(entry.record, DecisionRecord)
            ]
            assert len(decisions) == 1
            assert decisions[0].outcome.kind is OutcomeKind.NO_DECISION
            # A distinct owner has no transient deadlines, and reads only the terminal.
            restored = DiscussionEngine(
                runtime,
                clock,
                seats=EmptySeats(),
                prepare=None,
                marks=lambda _symbol: None,
                exchange_ms=lambda: AS_OF_MS + 600_000,
                load_pack=chain.packs.get,
                policy=POLICY,
            )
            assert await restored.run(episode) == result
            assert journal.replay() == written
            await runtime.close()

    asyncio.run(run())


def test_missing_candidate_refuses_before_the_preparer(tmp_path: Path) -> None:
    async def run() -> None:
        clock = ManualClock(fixture.OWNER_NOW_NS)
        with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock, charter=True)
            before = journal.replay()
            instance = DiscussionEngine(
                runtime,
                clock,
                seats=EmptySeats(),
                prepare=never_prepare,
                marks=lambda _symbol: Decimal(67000),
                exchange_ms=lambda: AS_OF_MS + 600_000,
                load_pack=lambda _sha: None,
                policy=POLICY,
            )
            result = await instance.run(episode_id_of(CYCLE, fixture.BTC))
            assert result.reason == "DISCUSSION_DURABLE_CANDIDATE_REQUIRED"
            assert journal.replay() == before
            await runtime.close()

    asyncio.run(run())


@dataclass(frozen=True)
class OneRoute:
    provider_id: ProviderId
    account_id: str
    model_id: str


class OneSeat:
    def decision_routes(self, role: Role) -> tuple[SeatRoute, ...]:
        if role is Role.BULL:
            return (OneRoute(fixture.A, ACCOUNT, fixture.MODEL),)
        return ()


def wrong_original_context(  # noqa: PLR0913, PLR0917 - original preparer port
    route: SeatRoute,
    episode: Episode,
    call: RoleCall,
    material: RoundMaterial,
    pack: EvidencePack,
    deadline_utc_ns: int,
    attempt: int,
    repair_message: str | None,
) -> PreparedGroundedContext:
    from trader_domain.brain_context import prepare_grounded_context  # noqa: PLC0415
    from trader_domain.brain_outputs import SchemaMode  # noqa: PLC0415
    from trader_domain.brain_wire import BrainCallRequest  # noqa: PLC0415

    del material, repair_message
    native = BrainCallRequest(
        request_id=request_id_of(
            episode.episode_id, call.role, call.provider, attempt, round_no=call.round_no
        ),
        cycle_id=episode.cycle_id,
        role=call.role,
        purpose=CallPurpose.DECISION,
        output_schema_id="brain.advisor.v1",
        account_id=route.account_id,
        model_id="wrong-model",
        system_text="owned test charter",
        user_text="owned test pack",
        pack_ref=pack.pack_ref,
        pack_sha256=pack.content_sha256(),
        deadline_utc_ns=deadline_utc_ns,
    )
    return prepare_grounded_context(
        route.provider_id, native, pack, mode=SchemaMode.NATIVE, symbol=episode.symbol
    )


def test_original_preparer_context_mismatch_refuses_before_runtime_submit(tmp_path: Path) -> None:
    async def run() -> None:
        clock = ManualClock(fixture.OWNER_NOW_NS)
        with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
            chain, cycle = fixture.pooled_journal(
                journal, clock, fixture.Spec(AS_OF_MS, btc=(fixture.UP, fixture.FLAT))
            )
            fixture.gate(chain, cycle, candidates)
            journal.append(
                BrainAdminRecord(
                    at_utc_ns=clock.now_utc_ns(),
                    verb=AdminVerb.ACCOUNT_ADD,
                    actor="HUMAN",
                    device_id="synthetic-device",
                    provider_id=fixture.A,
                    account_id=ACCOUNT,
                    before_sha256="a" * 64,
                    after_sha256="b" * 64,
                    terms_status=TermsStatus.ALLOWED,
                    switch_reason=None,
                    code_chars=None,
                )
            )
            activation(journal, clock)
            runtime = owner(journal, clock, charter=True)
            before = journal.replay()
            instance = DiscussionEngine(
                runtime,
                clock,
                seats=OneSeat(),
                prepare=wrong_original_context,
                marks=lambda _symbol: Decimal(67000),
                exchange_ms=lambda: AS_OF_MS + 600_000,
                load_pack=chain.packs.get,
                policy=POLICY,
            )
            result = await instance.run(episode_id_of(cycle, fixture.BTC))
            assert result.reason == "DISCUSSION_ORIGINAL_CONTEXT_REFUSED"
            assert result.decision_hash is None
            assert journal.replay() == before
            assert await instance.run(episode_id_of(cycle, fixture.BTC)) == result
            assert journal.replay() == before
            await runtime.close()

    asyncio.run(run())


def test_closed_forecasts_ignore_a_post_finish_parsed_contaminant() -> None:
    chain, episode_id = prepared_chain()
    cycle_id = CYCLE
    before = engine._closed_forecasts(chain.entries, cycle_id)
    late = next(entry.record for entry in chain.entries if isinstance(entry.record, AiCallRecord))
    changed = late.model_copy(update={"at_utc_ns": fixture.OWNER_NOW_NS})
    chain.add(changed)
    after = engine._closed_forecasts(chain.entries, cycle_id)
    assert before == after
    assert len(after) == 1
    assert episode_id == episode_id_of(cycle_id, fixture.BTC)


def test_episode_keeps_the_pools_original_calibration_after_a_backdated_append(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        clock = ManualClock(fixture.OWNER_NOW_NS)
        with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
            chain, cycle = fixture.pooled_journal(
                journal, clock, fixture.Spec(AS_OF_MS, btc=(fixture.UP, fixture.FLAT))
            )
            fixture.gate(chain, cycle, candidates)
            original = next(
                entry
                for entry in journal.replay()
                if isinstance(entry.record, CalibrationSnapshotRecord)
            )
            assert isinstance(original.record, CalibrationSnapshotRecord)
            later = calibration_snapshot(
                tuple(
                    CellCalibration(**{**row.model_dump(mode="python"), "n_eff": Decimal(999)})
                    for row in original.record.snapshot.cells
                ),
                original.record.snapshot.as_of_ms,
            )
            journal.append(
                CalibrationSnapshotRecord(
                    at_utc_ns=original.record.at_utc_ns,
                    snapshot=later,
                    snapshot_sha256=later.sha256(),
                )
            )
            runtime = owner(journal, clock, charter=True)
            try:
                instance = DiscussionEngine(
                    runtime,
                    clock,
                    seats=EmptySeats(),
                    prepare=None,
                    marks=lambda _symbol: Decimal(67000),
                    exchange_ms=lambda: AS_OF_MS + 600_000,
                    load_pack=chain.packs.get,
                    policy=POLICY,
                )
                episode, _pack, _completed = instance._open(
                    journal.replay(), episode_id_of(cycle, fixture.BTC)
                )
                assert episode.calibration is not None
                assert episode.calibration.record_hash == original.record_hash
                facts = calibration_numbers(episode.pool, episode.calibration)
                assert facts["snapshot_sha256"] == original.record.snapshot_sha256
                assert facts["snapshot_sha256"] != later.sha256()
                assert facts["status"] == "UNKNOWN"
                cells = facts["pool_cells"]
                assert isinstance(cells, list)
                assert len(cells) == 1
                assert cells[0]["n_eff"] == Decimal(0)
                assert cells[0]["horizon_s"] == episode.pool.subject.horizon_s
            finally:
                await runtime.close()

    asyncio.run(run())


def check_concurrent_episode_is_busy(module: ModuleType, directory: Path) -> None:
    directory.mkdir(mode=0o700)

    async def run() -> None:
        clock = ManualClock(fixture.OWNER_NOW_NS)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            chain, cycle = fixture.pooled_journal(
                journal, clock, fixture.Spec(AS_OF_MS, btc=(fixture.UP, fixture.FLAT))
            )
            fixture.gate(chain, cycle, candidates)
            journal.append(
                BrainAdminRecord(
                    at_utc_ns=clock.now_utc_ns(),
                    verb=AdminVerb.ACCOUNT_ADD,
                    actor="HUMAN",
                    device_id="synthetic-device",
                    provider_id=fixture.A,
                    account_id=ACCOUNT,
                    before_sha256="a" * 64,
                    after_sha256="b" * 64,
                    terms_status=TermsStatus.ALLOWED,
                    switch_reason=None,
                    code_chars=None,
                )
            )
            activation(journal, clock)
            runtime = owner(journal, clock, charter=True)
            prepared = asyncio.Event()
            requests: list[str] = []

            def prepare(  # noqa: PLR0913, PLR0917 -- Original discussion preparer port.
                route: SeatRoute,
                episode: Episode,
                call: RoleCall,
                material: RoundMaterial,
                pack: EvidencePack,
                deadline_utc_ns: int,
                attempt: int,
                repair_message: str | None,
            ) -> PreparedGroundedContext:
                del material, repair_message
                native = BrainCallRequest(
                    request_id=request_id_of(
                        episode.episode_id,
                        call.role,
                        call.provider,
                        attempt,
                        round_no=call.round_no,
                    ),
                    cycle_id=episode.cycle_id,
                    role=call.role,
                    purpose=CallPurpose.DECISION,
                    output_schema_id="brain.advisor.v1",
                    account_id=route.account_id,
                    model_id=route.model_id,
                    system_text="owned test charter",
                    user_text="owned test pack",
                    pack_ref=pack.pack_ref,
                    pack_sha256=pack.content_sha256(),
                    deadline_utc_ns=deadline_utc_ns,
                )
                context = prepare_grounded_context(
                    route.provider_id, native, pack, mode=SchemaMode.NATIVE, symbol=episode.symbol
                )
                requests.append(native.request_id)
                prepared.set()
                return context

            instance = module.DiscussionEngine(
                runtime,
                clock,
                seats=OneSeat(),
                prepare=prepare,
                marks=lambda _symbol: Decimal(67000),
                exchange_ms=lambda: AS_OF_MS + 600_000,
                load_pack=chain.packs.get,
                policy=POLICY,
            )
            episode_id = episode_id_of(cycle, fixture.BTC)
            before = journal.replay()
            # The actual runtime owns the pending queued Future. It is not started,
            # so no fake provider or synthesized dispatch is needed for this wait.
            first = asyncio.create_task(instance.run(episode_id))
            second: asyncio.Task[engine.EpisodeRun] | None = None
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await prepared.wait()
                assert not first.done()
                second = asyncio.create_task(instance.run(episode_id))
                await asyncio.sleep(0)  # One scheduling turn; no wall-clock wait or advance.
                assert second.done(), "a concurrent caller waited behind provider I/O"
                rejected = await second
                assert rejected.reason == "DISCUSSION_BUSY"
                assert rejected.decision_hash is None
                assert len(requests) == 1
                first.cancel()
                with pytest.raises(asyncio.CancelledError):
                    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        await first
                assert instance.cleanup_debt == ()
                after = await instance.run(episode_id)
                assert after.reason == "DISCUSSION_PENDING_RESTART_UNAVAILABLE"
                assert len(requests) == 1
                assert journal.replay() == before
            finally:
                tasks = [task for task in (first, second) if task is not None]
                for task in tasks:
                    if not task.done():
                        task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                await runtime.close()

    asyncio.run(run())


def test_concurrent_episode_refuses_without_waiting_and_cancellation_releases_owner(
    tmp_path: Path,
) -> None:
    check_concurrent_episode_is_busy(engine, tmp_path / "original")
    subject = mutant(
        'if self._running:\n            return EpisodeRun(None, "DISCUSSION_BUSY")',
        'if False:\n            return EpisodeRun(None, "DISCUSSION_BUSY")',
    )
    assert killed(
        lambda module: check_concurrent_episode_is_busy(module, tmp_path / "mutant"), subject
    )


def test_original_exchange_completion_deadline_overrides_unchanged_utc(tmp_path: Path) -> None:
    clock = ManualClock(fixture.OWNER_NOW_NS)
    chain, episode_id = prepared_chain()
    pack = next(iter(chain.packs.values()))
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        runtime = owner(journal, clock, charter=True)
        instance = DiscussionEngine(
            runtime,
            clock,
            seats=EmptySeats(),
            prepare=None,
            marks=lambda _symbol: Decimal(67000),
            exchange_ms=lambda: AS_OF_MS + 100_001,
            load_pack=chain.packs.get,
            policy=POLICY,
        )
        plan = candidates.candidate_plan(
            chain.entries, CYCLE, load_pack=chain.packs.get, policy=POLICY
        )
        selected = next(item for item in plan.gated if isinstance(item.verdict, Candidate))
        candidate = selected.verdict
        assert isinstance(candidate, Candidate)
        episode = Episode(CYCLE, candidate, selected.result, None, AS_OF_MS + 900_000)
        role_call = RoleCall(
            1,
            Role.BULL,
            fixture.A,
            request_id_of(episode_id, Role.BULL, fixture.A, 0, round_no=1),
            AS_OF_MS + 100_000,
        )
        issued = engine._Issued(role_call, engine._Route(fixture.A, ACCOUNT, fixture.MODEL), {}, {})
        utc_before = clock.now_utc_ns()
        assert instance._completion_late(issued, episode)
        assert clock.now_utc_ns() == utc_before
        assert instance._local_absences[role_call.request_id].reason is BrainReason.LATE
        assert pack.pack_ref == candidate.subject.pack_ref


class StalledCancelRuntime:
    """Only for direct cleanup-helper control; not accepted by the engine constructor."""

    def __init__(self) -> None:
        self.entered = asyncio.Event()
        self.cancelled = asyncio.Event()

    async def cancel(self, request_id: str) -> None:
        del request_id
        self.entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            self.cancelled.set()


def test_stalled_cleanup_has_a_finite_bound_and_retains_debt(tmp_path: Path) -> None:
    async def run() -> None:
        clock = ManualClock(fixture.OWNER_NOW_NS)
        with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock, charter=True)
            instance = DiscussionEngine(
                runtime,
                clock,
                seats=EmptySeats(),
                prepare=None,
                marks=lambda _symbol: None,
                exchange_ms=lambda: AS_OF_MS,
                load_pack=lambda _sha: None,
                policy=POLICY,
                cleanup_timeout_ms=1,
            )
            stalled = StalledCancelRuntime()
            instance.runtime = stalled  # type: ignore[assignment] # direct helper control only
            future: asyncio.Future[CallReceipt] = asyncio.get_running_loop().create_future()
            with pytest.raises(DiscussionRefusedError, match="DISCUSSION_CLEANUP_UNCONFIRMED"):
                async with asyncio.timeout(2):
                    await instance._cancel("req-stalled-cleanup", future)
            assert instance.cleanup_debt == ("req-stalled-cleanup",)
            assert future.cancelled()
            async with asyncio.timeout(2):
                await stalled.cancelled.wait()
            await runtime.close()

    asyncio.run(run())


class HoldingCancelRuntime(StalledCancelRuntime):
    """Deliberately suppress cancellation until the test releases its owned event."""

    def __init__(self) -> None:
        super().__init__()
        self.release = asyncio.Event()
        self.finished = asyncio.Event()

    async def cancel(self, request_id: str) -> None:
        del request_id
        self.entered.set()
        try:
            await self.release.wait()
        except asyncio.CancelledError:
            self.cancelled.set()
            await self.release.wait()
        finally:
            self.finished.set()


def test_cancellation_does_not_wait_for_cancellation_suppressing_cleanup(tmp_path: Path) -> None:
    async def run() -> None:
        clock = ManualClock(fixture.OWNER_NOW_NS)
        with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock, charter=True)
            instance = DiscussionEngine(
                runtime,
                clock,
                seats=EmptySeats(),
                prepare=None,
                marks=lambda _symbol: None,
                exchange_ms=lambda: AS_OF_MS,
                load_pack=lambda _sha: None,
                policy=POLICY,
                cleanup_timeout_ms=1,
            )
            holding = HoldingCancelRuntime()
            instance.runtime = holding  # type: ignore[assignment] # direct helper control only
            future: asyncio.Future[CallReceipt] = asyncio.get_running_loop().create_future()
            cleanup = asyncio.create_task(instance._cancel("req-holding-cleanup", future))
            async with asyncio.timeout(2):
                await holding.entered.wait()
            cleanup.cancel()
            with pytest.raises(asyncio.CancelledError):
                async with asyncio.timeout(2):
                    await cleanup
            assert instance.cleanup_debt == ("req-holding-cleanup",)
            assert future.cancelled()
            async with asyncio.timeout(2):
                await holding.cancelled.wait()
            assert not holding.finished.is_set()
            holding.release.set()
            async with asyncio.timeout(2):
                await holding.finished.wait()
            await runtime.close()

    asyncio.run(run())
