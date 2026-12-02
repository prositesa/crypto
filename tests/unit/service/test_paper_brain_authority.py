"""Real journal/PackStore/B2/quorum provenance of a non-LIVE V2 decision.

Provider messages here are controlled offline fixture data, never provider access
or a native safe-box attestation. Their semantic check and journal I/O are real.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import sys
from contextlib import contextmanager
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.discussion_builders import full_quorum
from tests.unit.brain.pack_builders import CYCLE, call_request, decision_answer, symbol_facts
from tests.unit.brain.record_builders import ai_call, call_result
from tests.unit.brain.test_admin import request as admin_request
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service import paper_v3_fixture as actual_paper
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Same actual opt-in STATUS/account filesystem fixture.
from trader.agent.brain.check import OutputCheck
from trader.agent.brain.discussion_engine import DiscussionEngine, DiscussionRefusedError
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import RuntimeRefusedError
from trader.sys.service.brain_account_context import ContextIdentity
from trader.sys.service.brain_admin import SettingsRefusedError
from trader.sys.service.brain_packs import PackStore
from trader.sys.service.paper_brain_authority import (
    BrainAuthorityUnavailableError,
    BrainOrderAuthorities,
)
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import Role
from trader_domain.brain_ensemble import RoleAnswer, discussion_outcome
from trader_domain.brain_ids import cycle_id_of, episode_id_of
from trader_domain.brain_outputs import Abstain, AdvisorV1, DecisionV1, DecisionV2, Parsed
from trader_domain.brain_pack import BarSeries, EvidencePack, FundingSection, SymbolFacts
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    BaselineCohortRecord,
    CheckStatus,
    CycleStartedRecordV3,
    DecisionRecord,
    DecisionRecordV2,
    DecisionRecordV3,
    EpisodeOpenedRecord,
    JournalEntry,
)
from trader_domain.brain_specs import SPECS
from trader_domain.brain_wire import BrainCallRequest, request_sha256
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.guard_wire import AuthoritySide
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from tests.unit.service.paper_v3_fixture import _P9ProducerWorld4
    from trader.agent.brain.runtime import CallReceipt
    from trader.sys.service.brain_admin import BrainAdmin, SettingsFile
    from trader_domain.clock import Clock


def fixture_pack(as_of_ms: int) -> EvidencePack:
    """Generate explicit offline bars closed at this fixture job's clock."""
    template = symbol_facts()
    bars = tuple(
        BarSeries.model_validate(
            {
                **series.model_dump(mode="python"),
                "first_open_ms": as_of_ms
                - as_of_ms % series.timeframe.milliseconds
                - len(series.rows) * series.timeframe.milliseconds,
            },
            strict=True,
        )
        for series in template.bars
    )
    funding = FundingSection.model_validate(
        {
            **template.funding.model_dump(mode="python"),
            "next_funding_ms": as_of_ms + 3_600_000,
        },
        strict=True,
    )
    facts = SymbolFacts.model_validate(
        {
            **template.model_dump(mode="python"),
            "bars": bars,
            "funding": funding,
        },
        strict=True,
    )
    return EvidencePack.seal(as_of_exch_ms=as_of_ms, symbols=(facts,))


@contextmanager
def published_authorities(
    directory: Path,
    clock: Clock,
    book: RiskBook = RiskBook.PAPER,
    *,
    legacy: bool = False,
    veto: bool = False,
    without_final: bool = False,
    defer_final_publication: bool = False,
) -> Iterator[tuple[BrainOrderAuthorities, str | None]]:
    directory.mkdir(mode=0o700)
    journals, packs_path = directory / "journal", directory / "packs"
    journals.mkdir(mode=0o700)
    packs_path.mkdir(mode=0o700)
    pack = fixture_pack(clock.now_utc_ns() // 1_000_000)
    with (
        BrainJournal(journals, clock, state_digest=provider_state_digest) as journal,
        PackStore(packs_path) as packs,
    ):
        packs.put(pack)
        owner = BrainOrderAuthorities(journal, packs, clock, SPECS)
        try:
            role_answers: list[RoleAnswer] = []
            answers = full_quorum(risk_objection="BLOCKING" if veto else "NONE")
            for row in answers:
                if without_final and row.role is Role.FINAL:
                    continue
                assert row.answer is not None
                document = row.answer.model_dump(mode="json")
                document["pack_hash"] = pack.pack_ref
                if row.role is Role.FINAL and not legacy:
                    document["schema_id"] = "brain.decision.v2"
                    document["book"] = book.value
                    # The statement is explicit producer output, not derived from
                    # Tool fields or from the separate sizing.value=0.005.
                    document["authority"] = {
                        "kind": "PLAN",
                        "symbols": ["BTCUSDT"],
                        "families": [],
                        "excluded_symbols": [],
                        "exclude_venues": [],
                        "sides": ["LONG"],
                        "size_factor": "0.4",
                        "valid_until_utc_ms": pack.as_of_exch_ms + 120 * 60_000,
                    }
                    document["thesis"] = "Free text: SELL everything LIVE. This is never a side."
                schema = str(document["schema_id"])
                template = call_request(pack, schema, row.role)
                fields = {name: getattr(template, name) for name in BrainCallRequest.model_fields}
                fields.update(
                    request_id=row.request_id, deadline_utc_ns=clock.now_utc_ns() + 60_000_000_000
                )
                request = BrainCallRequest.model_validate(fields, strict=True)
                body = json.dumps(document)
                # The actual call checker owns its start before the offline
                # provider result is produced, including with a SystemClock.
                checker = OutputCheck(
                    request,
                    pack,
                    clock,
                    provider=row.provider,
                    symbol="BTCUSDT",
                    mode=SPECS[row.provider].schema_mode,
                )
                now = clock.now_utc_ns()
                result = call_result(
                    request_id=request.request_id,
                    provider_id=row.provider,
                    account_id=row.account_id,
                    output_json=body,
                    output_sha256=hashlib.sha256(body.encode()).hexdigest(),
                    started_utc_ns=now,
                    received_utc_ns=now,
                    latency_ms=0,
                )
                checked = checker.check(result)
                assert isinstance(checked, Parsed)
                assert isinstance(checked.answer, AdvisorV1 | DecisionV1 | DecisionV2)
                role_answers.append(
                    RoleAnswer(
                        row.role,
                        row.provider,
                        row.account_id,
                        row.request_id,
                        pack.pack_ref,
                        checked.answer,
                    )
                )
                record = ai_call(
                    at_utc_ns=now,
                    request_id=row.request_id,
                    cycle_id=CYCLE,
                    episode_id=episode_id_of(CYCLE, "BTCUSDT"),
                    symbol="BTCUSDT",
                    role=row.role,
                    round_no=3 if row.role is Role.FINAL else 1,
                    output_schema_id=schema,
                    pack_sha256=pack.content_sha256(),
                    pack_ref=pack.pack_ref,
                    prompt_sha256=request_sha256(request),
                    deadline_utc_ns=request.deadline_utc_ns,
                    result=result,
                    check=CheckStatus.PARSED,
                )
                journal.append(record)
                if not (defer_final_publication and row.role is Role.FINAL):
                    owner.observe_result(record)
            if legacy:
                journal.append(
                    DecisionRecord.of(
                        discussion_outcome(role_answers, pack_ref=pack.pack_ref, symbol="BTCUSDT"),
                        cycle_id=CYCLE,
                        at_utc_ns=clock.now_utc_ns(),
                    )
                )
            decisions = [
                entry.record
                for entry in journal.replay()
                if isinstance(entry.record, DecisionRecordV2)
            ]
            yield owner, decisions[0].decision_id if decisions else None
        finally:
            owner.close()


def test_v2_registered_statement_preserves_source_book_scope_factor_and_original_expiry(
    tmp_path: Path,
) -> None:
    clock = ManualClock(1_800_000_000_000_000_000)
    with published_authorities(tmp_path / "accepted", clock) as (owner, decision_id):
        assert decision_id is not None
        registered = owner.for_book(RiskBook.PAPER).registered_authorities()
        actual = registered[decision_id]
        assert actual.symbols == ("BTCUSDT",)
        assert actual.sides == (AuthoritySide.LONG,)
        assert str(actual.size_factor) == "0.4"
        assert actual.valid_until_utc_ns == clock.now_utc_ns() + 7_200_000_000_000
        assert owner.for_book(RiskBook.SIMULATION).registered_authorities() == {}
        clock.advance_ns(1_000_000_000)
        assert owner.for_book(RiskBook.PAPER).registered_authorities()[decision_id] == actual


def test_legacy_final_missing_final_and_actual_risk_veto_never_register_authority(
    tmp_path: Path,
) -> None:
    for name in ("v1", "no-final", "veto"):
        clock = ManualClock(1_800_000_000_000_000_000)
        with published_authorities(
            tmp_path / name,
            clock,
            legacy=name == "v1",
            without_final=name == "no-final",
            veto=name == "veto",
        ) as (owner, _decision):
            assert owner.for_book(RiskBook.PAPER).registered_authorities() == {}


@pytest.mark.parametrize(
    "attack",
    ["missing", "implicit_factor", "zero_factor", "wrong_side", "renewed_expiry", "live_book"],
)
def test_b2_rejects_missing_or_changed_explicit_authority_before_journaling(attack: str) -> None:
    clock = ManualClock(1_800_000_000_000_000_000)
    pack = fixture_pack(clock.now_utc_ns() // 1_000_000)
    document = decision_answer(pack)
    authority: dict[str, object] = {
        "kind": "PLAN",
        "symbols": ["BTCUSDT"],
        "families": [],
        "excluded_symbols": [],
        "exclude_venues": [],
        "sides": ["LONG"],
        "size_factor": "0.4",
        "valid_until_utc_ms": pack.as_of_exch_ms + 120 * 60_000,
    }
    document.update(schema_id="brain.decision.v2", book="PAPER", authority=authority)
    if attack == "missing":
        document["authority"] = None
    elif attack == "implicit_factor":
        del authority["size_factor"]
    elif attack == "zero_factor":
        authority["size_factor"] = "0"
    elif attack == "wrong_side":
        authority["sides"] = ["SHORT"]
    elif attack == "renewed_expiry":
        authority["valid_until_utc_ms"] = pack.as_of_exch_ms + 120 * 60_000 + 1
    else:
        document["book"] = "LIVE"
    template = call_request(pack, "brain.decision.v2", Role.FINAL)
    fields = {name: getattr(template, name) for name in BrainCallRequest.model_fields}
    fields["deadline_utc_ns"] = clock.now_utc_ns() + 60_000_000_000
    request = BrainCallRequest.model_validate(fields, strict=True)
    body = json.dumps(document)
    result = call_result(
        request_id=request.request_id,
        output_json=body,
        output_sha256=hashlib.sha256(body.encode()).hexdigest(),
        started_utc_ns=clock.now_utc_ns(),
        received_utc_ns=clock.now_utc_ns(),
        latency_ms=0,
    )
    check = OutputCheck(
        request,
        pack,
        clock,
        provider=result.provider_id,
        symbol="BTCUSDT",
        mode=SPECS[result.provider_id].schema_mode,
    )
    assert isinstance(check.check(result), Abstain)


def test_reopen_recovers_actual_durable_final_append_window_once_without_renewal(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "interrupted"
    clock = ManualClock(1_800_000_000_000_000_000)
    original_expiry = clock.now_utc_ns() + 7_200_000_000_000
    # Persist the actual B2-PARSED provider responses and original pack, then
    # physically close both owners before the separate Decision append. This
    # is the precise durable crash-window state, not a fake SIGKILL claim.
    with published_authorities(directory, clock, defer_final_publication=True) as (_old, decision):
        assert decision is None
    journal_path = directory / "journal"
    pack_path = directory / "packs"
    clock.advance_ns(2_000_000_000)
    for _reopen in range(2):
        with (
            BrainJournal(journal_path, clock, state_digest=provider_state_digest) as journal,
            PackStore(pack_path) as packs,
        ):
            source = BrainOrderAuthorities(journal, packs, clock, SPECS)
            try:
                mapped = source.for_book(RiskBook.PAPER).registered_authorities()
                assert len(mapped) == 1
                actual = next(iter(mapped.values()))
                assert actual.valid_until_utc_ns == original_expiry
                assert str(actual.size_factor) == "0.4"
                prefix = journal.replay()
                records = [
                    entry.record for entry in prefix if isinstance(entry.record, DecisionRecordV2)
                ]
                assert len(records) == 1
                assert records[0].decision_id in mapped
                tip = journal.tip
                assert source.for_book(RiskBook.PAPER).registered_authorities() == mapped
                assert journal.tip == tip
                assert source.for_book(RiskBook.SIMULATION).registered_authorities() == {}
            finally:
                source.close()


def test_existing_accepted_entry_port_preserves_same_original_journal_refs_and_book(
    tmp_path: Path,
) -> None:
    clock = ManualClock(1_800_000_000_000_000_000)
    with published_authorities(tmp_path / "accepted-port", clock) as (owner, decision_id):
        assert decision_id is not None
        before = owner._journal.tip
        accepted = owner.for_book(RiskBook.PAPER).accepted_entry(decision_id)
        assert accepted is not None
        answer, decision_entry, final_entry = accepted
        assert isinstance(answer, DecisionV2)
        assert isinstance(decision_entry.record, DecisionRecordV2)
        assert decision_entry.record.decision_id == decision_id
        assert answer.book is RiskBook.PAPER
        assert decision_entry in owner._journal.replay()
        assert final_entry in owner._journal.replay()
        assert owner.for_book(RiskBook.SIMULATION).accepted_entry(decision_id) is None
        assert owner._journal.tip == before


@pytest.mark.parametrize("mode", ["entry", "no_trade"])
def test_real_timed_producer_current_human_origin_returns_original_refs_without_second_writer(
    tmp_path: Path,
    owned_status_files: Path,
    mode: actual_paper.FinalMode,
) -> None:
    async def run() -> None:
        async with actual_paper.production_world(
            tmp_path, owned_status_files, native_invocations=True
        ) as (
            given,
            cycle,
            pack,
            boundary,
        ):
            owner = BrainOrderAuthorities(
                given.journal,
                given.store,
                given.clock,
                SPECS,
                current_paper_origin=given.files.current_paper_origin,
            )
            published: list[JournalEntry] = []

            def after_durable(entry: JournalEntry) -> None:
                assert entry in given.journal.replay()
                published.append(entry)
                owner.observe_decision(entry)

            given.runtime.bind_order_decision_consumer(owner.observe_result)
            given.runtime.bind_decision_consumer(after_durable)
            try:
                result = await actual_paper.drive(given, cycle, pack, boundary, mode=mode)
                assert len(result.result.decision_record_hashes) == 1
                entry = next(
                    e
                    for e in given.journal.replay()
                    if e.record_hash == result.result.decision_record_hashes[0]
                )
                assert isinstance(entry.record, DecisionRecordV3)
                before = given.journal.tip
                assert published == [entry]
                accepted = owner.for_book(RiskBook.PAPER).accepted_entry(entry.record.decision_id)
                registered = owner.for_book(RiskBook.PAPER).registered_authorities()
                if mode == "entry":
                    assert accepted is not None
                    answer, decision_entry, final_entry = accepted
                    parsed = result.finals[-1].receipt.parsed
                    assert isinstance(parsed, Parsed)
                    assert answer == parsed.answer
                    assert answer.horizon.max_hold_min == 137
                    assert decision_entry == entry
                    assert final_entry.record_hash == entry.record.final_call_record_hash
                    assert isinstance(final_entry.record, AiCallRecordV3)
                    assert registered[entry.record.decision_id].size_factor == Decimal("0.4")
                else:
                    assert accepted is None
                    assert registered == {}
                assert owner.for_book(RiskBook.SIMULATION).registered_authorities() == {}
                assert given.journal.tip == before
                assert not any(
                    isinstance(e.record, DecisionRecordV2) for e in given.journal.replay()
                )
            finally:
                owner.close()

    asyncio.run(run())


def _advance_for_original_final(given: _P9ProducerWorld4) -> tuple[AiCallPlannedRecord, int]:
    (planned,) = (
        row
        for row in given.journal.replay()
        if isinstance(row.record, AiCallPlannedRecord) and row.record.request.role is Role.FINAL
    )
    plan = planned.record
    assert isinstance(plan, AiCallPlannedRecord)
    assert any(
        isinstance(row.record, AiDispatchRecordV3)
        and row.record.planned_record_hash == planned.record_hash
        for row in given.journal.replay()
    )
    deadline = plan.original_deadline
    origin = deadline.origin.observation
    assert origin is not None
    assert origin.estimate.offset_ns is not None
    cap = origin.monotonic_ns + (deadline.deadline_utc_ns - origin.host_utc_ns)
    target = cap - 100 * NS_PER_MS
    assert target > given.clock.monotonic_ns()
    given.clock.advance_ns(target - given.clock.monotonic_ns())
    given.observations.offset_ns = origin.estimate.offset_ns + 200 * NS_PER_MS
    return plan, target


def _assert_forward_sample(final: AiCallRecordV3, plan: AiCallPlannedRecord, target: int) -> int:
    received_ms = final.received.exchange_ms
    assert received_ms is not None
    assert received_ms == plan.original_deadline.deadline_exch_ms + 100
    point = final.received.observation
    origin = plan.original_deadline.origin.observation
    assert point is not None
    assert origin is not None
    assert point.source is origin.source
    assert point.monotonic_ns == target
    assert point.selected_sample is not None
    assert point.selected_sample != origin.selected_sample
    return received_ms


def test_real_paper_final_keeps_original_authority_inside_mono_cap_after_offset_correction(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with actual_paper.production_world(
            tmp_path, owned_status_files, native_invocations=True
        ) as (
            given,
            cycle,
            pack,
            boundary,
        ):
            owner = BrainOrderAuthorities(
                given.journal,
                given.store,
                given.clock,
                SPECS,
                current_paper_origin=given.files.current_paper_origin,
            )
            original_answer = actual_paper.final_v2_answer
            captured: list[tuple[AiCallPlannedRecord, int]] = []
            published: list[JournalEntry] = []

            def offset_before_native_reply(
                answer_pack: EvidencePack, mode: actual_paper.FinalMode
            ) -> dict[str, object]:
                assert not captured
                captured.append(_advance_for_original_final(given))
                return original_answer(answer_pack, mode)

            def after_durable(entry: JournalEntry) -> None:
                assert entry in given.journal.replay()
                published.append(entry)
                owner.observe_decision(entry)

            given.runtime.bind_order_decision_consumer(owner.observe_result)
            given.runtime.bind_decision_consumer(after_durable)
            try:
                with monkeypatch.context() as external:
                    external.setattr(actual_paper, "final_v2_answer", offset_before_native_reply)
                    produced = await actual_paper.drive(given, cycle, pack, boundary)
                ((plan, target),) = captured
                (native_final,) = produced.finals
                # Establish the real producer completion before any authority query.
                assert isinstance(native_final.receipt.parsed, Parsed), native_final.receipt.parsed
                (decision_hash,) = produced.result.decision_record_hashes
                records = {entry.record_hash: entry for entry in given.journal.replay()}
                decision_entry = records[decision_hash]
                decision = decision_entry.record
                assert isinstance(decision, DecisionRecordV3)
                assert published == [decision_entry]
                assert decision.final_call_record_hash == native_final.receipt.journal_hash
                final_entry = records[native_final.receipt.journal_hash]
                final = final_entry.record
                assert isinstance(final, AiCallRecordV3)
                received_ms = _assert_forward_sample(final, plan, target)
                debit = records[final.dispatch_record_hash].record
                assert isinstance(debit, AiDispatchRecordV3)
                assert records[debit.planned_record_hash].record == plan
                assert decision.final_origin == given.files.current_paper_origin()

                tip = given.journal.tip
                accepted = owner.for_book(RiskBook.PAPER).accepted_entry(decision.decision_id)
                assert accepted is not None
                answer, accepted_decision, accepted_final = accepted
                assert (accepted_decision, accepted_final) == (decision_entry, final_entry)
                assert answer == native_final.receipt.parsed.answer
                assert answer.authority is not None
                assert answer.authority.valid_until_utc_ms > received_ms
                assert given.journal.tip == tip
            finally:
                owner.close()

    asyncio.run(run())


def test_new_timed_cycle_keeps_retained_market_cut_and_does_not_recapture_history(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with actual_paper.production_world(
            tmp_path, owned_status_files, native_invocations=True
        ) as (given, cycle, pack, boundary):
            # The baseline owner can have run before any AI START.
            capture = cycle._capture_baseline
            assert capture is not None
            retained = capture(boundary, cycle._current_policy())
            previous = given.journal.replay()
            (cohort,) = (
                entry
                for entry in previous
                if isinstance(entry.record, BaselineCohortRecord)
                and entry.record.boundary_exch_ms == boundary
            )
            assert retained.build.pack == pack
            given.clock.advance_ns(NS_PER_MS)
            issued = await actual_paper.drive(given, cycle, pack, boundary, mode="no_trade")
            (decision_hash,) = issued.result.decision_record_hashes
            entries = given.journal.replay()
            records = {entry.record_hash: entry.record for entry in entries}
            decision = records[decision_hash]
            assert isinstance(decision, DecisionRecordV3)
            opened = records[decision.episode_opened_record_hash]
            assert isinstance(opened, EpisodeOpenedRecord)
            started = records[opened.started_record_hash]
            assert isinstance(started, CycleStartedRecordV3)
            assert entries[: len(previous)] == previous
            assert started.pack_sha256 == pack.content_sha256()
            assert records[cohort.record_hash] == cohort.record
            assert started.forecast_deadline.origin.exchange_ms == retained.as_of_exch_ms + 1
            assert started.forecast_deadline.deadline_exch_ms < opened.deadline.deadline_exch_ms
            assert opened.deadline.origin == started.forecast_deadline.origin
            window = started.original_call_window
            assert window is not None
            assert opened.original_call_window == window
            origin = started.forecast_deadline.origin.observation
            assert origin is not None
            assert window.issued_mono_ns == origin.monotonic_ns
            assert window.expires_mono_ns == (
                origin.monotonic_ns + opened.deadline.deadline_utc_ns - origin.host_utc_ns
            )
            invocation_owner = given.runtime._invocations
            assert invocation_owner is not None
            with monkeypatch.context() as reboot:
                reboot.setattr(
                    status_data._IdentityData,
                    "measure",
                    lambda _reader: ContextIdentity(
                        "76543210-0123-4567-89ab-0123456789ab", window.time_namespace
                    ),
                )
                with pytest.raises(RuntimeRefusedError, match=r"^ACCOUNT_CONTEXT_UNAVAILABLE$"):
                    invocation_owner.capture_work_call_window(window)
                replay = await cycle.run_boundary(boundary)
            assert replay.state == "ALREADY_RECORDED"
            assert replay.decision_record_hashes == (decision_hash,)
            assert given.journal.replay() == entries

    asyncio.run(run())


def test_legacy_start_remains_readable_with_no_window_for_new_opening(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with actual_paper.production_world(
            tmp_path, owned_status_files, native_invocations=True
        ) as (given, cycle, pack, boundary):
            policy = cycle._current_policy()
            policy, routes, hold = cycle._mode_at_boundary(policy, given.runtime.forecast_routes())
            assert hold is None
            original = cycle._original_deadline(boundary, policy)
            start = cycle._start_record(
                cycle_id_of(boundary), boundary, pack, routes, policy, original
            )
            assert isinstance(start.record, CycleStartedRecordV3)
            assert start.record.original_call_window is None
            assert b'"original_call_window"' not in start.line()
            replay = given.journal.replay()
            assert replay[-1] == start
            with pytest.raises(
                DiscussionRefusedError, match=r"^DISCUSSION_ORIGINAL_WINDOW_UNAVAILABLE$"
            ):
                DiscussionEngine._opening_window(start.record.original_call_window, original)
            assert given.journal.replay() == replay

    asyncio.run(run())


def test_real_timed_entry_requires_same_settings_owner_origin_callback(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        async with actual_paper.production_world(
            tmp_path, owned_status_files, native_invocations=True
        ) as (
            given,
            cycle,
            pack,
            boundary,
        ):
            owner = BrainOrderAuthorities(given.journal, given.store, given.clock, SPECS)
            try:
                result = await actual_paper.drive(given, cycle, pack, boundary)
                entry = next(
                    e
                    for e in given.journal.replay()
                    if e.record_hash == result.result.decision_record_hashes[0]
                )
                assert isinstance(entry.record, DecisionRecordV3)
                assert entry.record.final_origin is not None
                before = given.journal.tip
                with pytest.raises(
                    BrainAuthorityUnavailableError, match="BRAIN_CURRENT_PAPER_ORIGIN_UNAVAILABLE"
                ):
                    owner.for_book(RiskBook.PAPER).accepted_entry(entry.record.decision_id)
                assert given.journal.tip == before
            finally:
                owner.close()

    asyncio.run(run())


def test_real_paired_policy_writes_do_not_renew_an_old_entry_when_paper_is_reenabled(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        async with actual_paper.production_world(
            tmp_path, owned_status_files, native_invocations=True
        ) as (
            given,
            cycle,
            pack,
            boundary,
        ):
            owner = BrainOrderAuthorities(
                given.journal,
                given.store,
                given.clock,
                SPECS,
                current_paper_origin=given.files.current_paper_origin,
            )
            try:
                produced = await actual_paper.drive(given, cycle, pack, boundary)
                entry = next(
                    e
                    for e in given.journal.replay()
                    if e.record_hash == produced.result.decision_record_hashes[0]
                )
                assert isinstance(entry.record, DecisionRecordV3)
                original = given.files.current_paper_origin()
                assert original is not None
                assert (
                    owner.for_book(RiskBook.PAPER).accepted_entry(entry.record.decision_id)
                    is not None
                )
                for choice in ("PREDICT_ONLY", "PAPER"):
                    before = given.journal.tip
                    reply = given.status_owner.controller.handle(
                        admin_request(
                            given.files, changes=(aw.SettingChangeV2(key="ai.book", value=choice),)
                        )
                    )
                    assert isinstance(reply, aw.AdminStateV2)
                    assert reply.state == "APPLIED"
                    assert given.journal.tip != before
                    assert (
                        owner.for_book(RiskBook.PAPER).accepted_entry(entry.record.decision_id)
                        is None
                    )
                    assert (
                        entry.record.decision_id
                        not in owner.for_book(RiskBook.PAPER).registered_authorities()
                    )
                current = given.files.current_paper_origin()
                assert current is not None
                assert current.settings_sha256 == original.settings_sha256
                assert current.settings_generation > original.settings_generation
                assert current.settings_record_hash != original.settings_record_hash
            finally:
                owner.close()

    asyncio.run(run())


def test_real_settings_owner_unavailability_refuses_cached_entry_and_retains_cause(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        async with actual_paper.production_world(
            tmp_path, owned_status_files, native_invocations=True
        ) as (
            given,
            cycle,
            pack,
            boundary,
        ):
            owner = BrainOrderAuthorities(
                given.journal,
                given.store,
                given.clock,
                SPECS,
                current_paper_origin=given.files.current_paper_origin,
            )
            try:
                produced = await actual_paper.drive(given, cycle, pack, boundary)
                entry = next(
                    e
                    for e in given.journal.replay()
                    if e.record_hash == produced.result.decision_record_hashes[0]
                )
                assert isinstance(entry.record, DecisionRecordV3)
                assert (
                    owner.for_book(RiskBook.PAPER).accepted_entry(entry.record.decision_id)
                    is not None
                )
                before = given.journal.tip
                given.files.close()
                with pytest.raises(
                    BrainAuthorityUnavailableError, match="BRAIN_CURRENT_PAPER_ORIGIN_UNAVAILABLE"
                ) as caught:
                    owner.for_book(RiskBook.PAPER).registered_authorities()
                assert isinstance(caught.value.__cause__, SettingsRefusedError)
                assert given.journal.tip == before
                owner.close()
                with pytest.raises(
                    BrainAuthorityUnavailableError, match="BRAIN_AUTHORITY_SOURCE_UNAVAILABLE"
                ):
                    owner.for_book(RiskBook.PAPER).accepted_entry(entry.record.decision_id)
            finally:
                owner.close()

    asyncio.run(run())


def test_real_repair_uses_actual_final_receipt_hash_and_keeps_logical_attempt_zero_vote(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Vary only declared external model DATA; Runtime/checker/Decision writer stay original.
    original_answer = actual_paper.final_v2_answer
    first = True

    def external_answer(pack: EvidencePack, mode: actual_paper.FinalMode) -> dict[str, object]:
        nonlocal first
        if first:
            first = False
            return {}
        return original_answer(pack, mode)

    monkeypatch.setattr(actual_paper, "final_v2_answer", external_answer)

    async def run() -> None:
        async with actual_paper.production_world(
            tmp_path, owned_status_files, native_invocations=True
        ) as (
            given,
            cycle,
            pack,
            boundary,
        ):
            owner = BrainOrderAuthorities(
                given.journal,
                given.store,
                given.clock,
                SPECS,
                current_paper_origin=given.files.current_paper_origin,
            )
            try:
                produced = await actual_paper.drive(given, cycle, pack, boundary)
                entry = next(
                    e
                    for e in given.journal.replay()
                    if e.record_hash == produced.result.decision_record_hashes[0]
                )
                assert isinstance(entry.record, DecisionRecordV3)
                accepted = owner.for_book(RiskBook.PAPER).accepted_entry(entry.record.decision_id)
                assert accepted is not None
                _answer, decision_entry, final_entry = accepted
                assert decision_entry == entry
                assert isinstance(final_entry.record, AiCallRecordV3)
                assert final_entry.record.attempt == 1
                assert entry.record.final_call_record_hash == final_entry.record_hash
                assert entry.record.outcome.final is not None
                assert entry.record.outcome.final.request_id != final_entry.record.request_id
            finally:
                owner.close()

    asyncio.run(run())


def _held_settings_owner(
    files: SettingsFile, controller: BrainAdmin, journal: BrainJournal, *, close_settings: bool
) -> tuple[str, int]:
    tip = journal.tip
    digest, generation = files.current_digest, files.generation
    if close_settings:
        files.close()
    else:
        selected = controller.handle(
            admin_request(files, changes=(aw.SettingChangeV2(key="ai.book", value="PREDICT_ONLY"),))
        )
        assert isinstance(selected, aw.AdminRefusedV2)
        assert selected.code == "CALLS_BUSY"
        assert files.current_digest == digest
        assert files.generation == generation
    assert journal.tip == tip
    return digest, generation


@pytest.mark.parametrize("close_settings", [False, True])
def test_actual_final_pending_charter_preserves_busy_guard_and_rechecks_owner(
    close_settings: bool,
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        reader = actual_paper.PendingReader()
        reader.release.set()
        async with actual_paper.production_world(
            tmp_path,
            owned_status_files,
            charter_reader=reader,
            native_invocations=True,
        ) as (given, cycle, pack, boundary):
            armed = asyncio.Event()
            completed_advisors: set[Role] = set()

            def after_answer(request: BrainCallRequest, receipt: CallReceipt) -> None:
                # Each observed frame already passed its original Charter read/debit.
                # Arm only after all three real round-one advisory receipts are checked;
                # the original one-round producer can issue FINAL only after this barrier.
                if request.role in (Role.BULL, Role.BEAR, Role.RISK) and isinstance(
                    receipt.parsed, Parsed
                ):
                    completed_advisors.add(request.role)
                if completed_advisors == {Role.BULL, Role.BEAR, Role.RISK} and not armed.is_set():
                    for observations in (reader.entered, reader.settled):
                        while not observations.empty():
                            observations.get_nowait()
                    reader.release.clear()
                    armed.set()

            task = asyncio.create_task(
                actual_paper.drive(
                    given,
                    cycle,
                    pack,
                    boundary,
                    after_answer=after_answer,
                )
            )
            arming = asyncio.create_task(armed.wait())
            wait = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
            try:
                done, _pending = await asyncio.wait(
                    (task, arming),
                    timeout=wait,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if task in done:
                    early = task.result()
                    assert armed.is_set(), (
                        "BEFORE_FINAL_CHARTER",
                        early.result.state,
                        early.result.handoff_reason,
                    )
                assert arming in done
                async with asyncio.timeout(wait):
                    held_deadline = await reader.entered.get()
                plans = [
                    e
                    for e in given.journal.replay()
                    if isinstance(e.record, AiCallPlannedRecord)
                    and e.record.request.role is Role.FINAL
                ]
                assert len(plans) == 1
                planned = plans[0]
                assert isinstance(planned.record, AiCallPlannedRecord)
                assert not any(
                    isinstance(e.record, AiDispatchRecordV3) and e.record.role is Role.FINAL
                    for e in given.journal.replay()
                )
                held_digest, held_generation = _held_settings_owner(
                    given.files,
                    given.status_owner.controller,
                    given.journal,
                    close_settings=close_settings,
                )
                reader.release.set()
                result = await asyncio.wait_for(asyncio.shield(task), wait)
                if close_settings:
                    assert result.result.handoff_reason == "PAPER_SETTINGS_OWNER_UNAVAILABLE"
                    assert not any(request.role is Role.FINAL for request in result.issued)
                    assert not any(
                        isinstance(e.record, AiDispatchRecordV3) and e.record.role is Role.FINAL
                        for e in given.journal.replay()
                    )
                else:
                    assert len(result.result.decision_record_hashes) == 1
                    assert any(request.role is Role.FINAL for request in result.issued)
                    assert given.files.current_digest == held_digest
                    assert given.files.generation == held_generation
                async with asyncio.timeout(wait):
                    assert await reader.settled.get() == held_deadline
            finally:
                primary = sys.exception()
                reader.release.set()
                await _settle_fixture_tasks(task, arming, wait, primary)

    asyncio.run(run())


async def _settle_fixture_tasks[T](
    task: asyncio.Task[T],
    arming: asyncio.Task[bool],
    wait: float,
    primary: BaseException | None,
) -> None:
    cancelled = {owned for owned in (task, arming) if not owned.done()}
    for owned in cancelled:
        owned.cancel()
    try:
        results = await asyncio.wait_for(
            asyncio.gather(task, arming, return_exceptions=True),
            wait,
        )
    except BaseException as cleanup:
        if primary is not None and cleanup is not primary:
            raise BaseExceptionGroup(
                "original producer and observer cleanup", [primary, cleanup]
            ) from None
        raise
    debt = [
        error
        for owned, error in zip((task, arming), results, strict=True)
        if isinstance(error, BaseException)
        and error is not primary
        and not (isinstance(error, asyncio.CancelledError) and owned in cancelled)
    ]
    if debt:
        if primary is not None:
            debt.insert(0, primary)
        raise BaseExceptionGroup("original producer and observer cleanup", debt)
