"""Unsupported journal DATA cannot silently preserve an older non-LIVE grant.

The accepted V2 grant is produced by the existing real PackStore/OutputCheck/
quorum/authority fixture. Added records are strict codec DATA, not a claim that
an ordinary V3 producer, provider, native invocation or new PAPER authority ran.
Decision3's external opening reference is explicitly DECLARED UNPROVEN; its
FINAL result reference points to the physical legacy result entry. New call
records reference the physical dispatch appended immediately before them.
"""

from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from typing import TYPE_CHECKING, Literal

import pytest

from tests.unit.brain import management_builders as management
from tests.unit.brain import pack_builders as packs
from tests.unit.service.test_paper_brain_authority import published_authorities
from trader.agent.brain.check import OutputCheck
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.sys.service.brain_packs import PackStore
from trader.sys.service.paper_brain_authority import (
    BrainAuthorityUnavailableError,
    BrainOrderAuthorities,
    _answer,
)
from trader_domain.brain_catalog import Role
from trader_domain.brain_ensemble import discussion_outcome
from trader_domain.brain_ids import (
    cycle_id_of,
    episode_id_of,
    management_request_id_of,
    request_id_of,
)
from trader_domain.brain_management import management_scope_of
from trader_domain.brain_management_context import management_result_of
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_records import (
    AiCallRecord,
    AiCallRecordV2,
    AiCallRecordV3,
    AiCallRecordV4,
    AiDispatchRecord,
    AiDispatchRecordV2,
    CheckStatus,
    DecisionRecord,
    DecisionRecordV2,
    DecisionRecordV3,
    ExchangeTimingV1,
    JournalEntry,
)
from trader_domain.brain_specs import SPECS
from trader_domain.brain_wire import BrainCallRequest, BrainCallResult, BrainReason, CallPurpose
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import ManualClock
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

Family = Literal["decision3", "call3", "call4"]
Unrelated = Literal[
    "other_decision3", "other_call3", "other_call4", "forecaster3", "management2", "management4"
]
CLOCK_NS = 1_800_000_000_000_000_000  # Existing accepted-authority fixture clock.
DECLARED_OPENING = canonical_sha256({"unit_data": "DECLARED UNPROVEN external opening reference"})
DECLARED_CHARTER = canonical_sha256({"unit_data": "public synthetic charter, no native custody"})
DECLARED_CONTEXT = canonical_sha256({"unit_data": "synthetic call context, no native invocation"})


def _unknown_timing() -> ExchangeTimingV1:
    return ExchangeTimingV1(
        observation=None, exchange_ms=None, unavailable_reason="SOURCE_UNAVAILABLE"
    )


def _final(owner: BrainOrderAuthorities) -> JournalEntry:
    matches = [
        entry
        for entry in owner._journal.replay()
        if isinstance(entry.record, AiCallRecord)
        and entry.record.role is Role.FINAL
        and entry.record.output_schema_id == "brain.decision.v2"
    ]
    assert len(matches) == 1
    return matches[0]


def _decision_data(owner: BrainOrderAuthorities, *, other_episode: bool = False) -> None:
    final_entry = _final(owner)
    final = final_entry.record
    assert isinstance(final, AiCallRecord)
    assert final.symbol is not None
    assert final.pack_ref is not None
    answers = tuple(
        _answer(entry.record, SPECS)
        for entry in owner._journal.replay()
        if isinstance(entry.record, AiCallRecord) and entry.record.episode_id == final.episode_id
    )
    outcome = discussion_outcome(answers, pack_ref=final.pack_ref, symbol=final.symbol)
    cycle = final.cycle_id
    if other_episode:
        assert final.pack_sha256 is not None
        pack = owner._packs.get(final.pack_sha256)
        assert pack is not None
        cycle = cycle_id_of(pack.as_of_exch_ms)
        assert cycle != final.cycle_id
    legacy_data = DecisionRecord.of(outcome, cycle_id=cycle, at_utc_ns=owner._clock.now_utc_ns())
    record = DecisionRecordV3.model_validate(
        {
            **legacy_data.body(),
            "v": 3,
            "episode_opened_record_hash": DECLARED_OPENING,
            "final_call_record_hash": final_entry.record_hash,
            "published": _unknown_timing(),
        },
        strict=True,
    )
    owner._journal.append(record)


def _ordinary_parts(
    owner: BrainOrderAuthorities,
    *,
    other_episode: bool = False,
    forecaster: bool = False,
    secret: bool = False,
) -> tuple[AiDispatchRecord, AiCallRecord]:
    final = _final(owner).record
    assert isinstance(final, AiCallRecord)
    assert final.pack_sha256 is not None
    assert final.symbol is not None
    pack = owner._packs.get(final.pack_sha256)
    assert pack is not None
    cycle = cycle_id_of(pack.as_of_exch_ms) if other_episode else final.cycle_id
    episode = None if forecaster else episode_id_of(cycle, final.symbol)
    role = Role.FORECASTER if forecaster else Role.FINAL
    round_no = 0 if forecaster else final.round_no
    schema = "brain.forecast.v1" if forecaster else final.output_schema_id
    provider = final.result.provider_id
    request = BrainCallRequest.model_validate(
        {
            **packs.call_request(pack, schema, role).model_dump(mode="python"),
            "cycle_id": cycle,
            "request_id": request_id_of(
                cycle if episode is None else episode, role, provider, 1, round_no=round_no
            ),
            "account_id": final.result.account_id,
            "model_id": final.result.model,
            "deadline_utc_ns": final.deadline_utc_ns,
        },
        strict=True,
    )
    raw: str | None
    if forecaster:
        document = packs.forecast_answer(pack)
        symbols = {row.symbol for row in pack.symbols}
        document["forecasts"] = [row for row in document["forecasts"] if row["symbol"] in symbols]
        raw = json.dumps(document)
    else:
        raw = final.result.output_json
    if secret:
        raw = json.dumps({"declared_public_test_token": "a" * 64})
    assert raw is not None
    result = BrainCallResult.model_validate(
        {
            **final.result.model_dump(mode="python"),
            "request_id": request.request_id,
            "output_json": raw,
            "output_sha256": hashlib.sha256(raw.encode()).hexdigest(),
        },
        strict=True,
    )
    if not secret:
        checked = OutputCheck(
            request,
            pack,
            owner._clock,
            provider=provider,
            symbol=None if forecaster else final.symbol,
            mode=SPECS[provider].schema_mode,
        ).check(result)
        assert isinstance(checked, Parsed)
    call = AiCallRecord(
        at_utc_ns=owner._clock.now_utc_ns(),
        request_id=request.request_id,
        cycle_id=cycle,
        episode_id=episode,
        symbol=None if forecaster else final.symbol,
        role=role,
        purpose=CallPurpose.DECISION,
        round_no=round_no,
        attempt=1,
        output_schema_id=schema,
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        prompt_sha256=canonical_sha256((request.system_text, request.user_text)),
        deadline_utc_ns=request.deadline_utc_ns,
        result=result,
        check=CheckStatus.ABSTAIN if secret else CheckStatus.PARSED,
        check_reason=BrainReason.INVALID_OUTPUT if secret else None,
        check_message="declared public secret refusal DATA" if secret else None,
    )
    debit = AiDispatchRecord(
        at_utc_ns=call.at_utc_ns,
        request_id=call.request_id,
        cycle_id=call.cycle_id,
        episode_id=call.episode_id,
        symbol=call.symbol,
        provider_id=provider,
        account_id=result.account_id,
        model_id=result.model,
        role=call.role,
        purpose=call.purpose,
        round_no=call.round_no,
        attempt=call.attempt,
        output_schema_id=call.output_schema_id,
        pack_sha256=call.pack_sha256,
        pack_ref=call.pack_ref,
        prompt_sha256=call.prompt_sha256,
        charter_sha256=DECLARED_CHARTER,
        context_ref="unit:unsupported-history",
        context_generation=0,
        context_sha256=DECLARED_CONTEXT,
        deadline_utc_ns=call.deadline_utc_ns,
    )
    return debit, call


def _append_call(
    owner: BrainOrderAuthorities,
    *,
    version: Literal[3, 4],
    other_episode: bool = False,
    forecaster: bool = False,
) -> None:
    debit, original = _ordinary_parts(
        owner, other_episode=other_episode, forecaster=forecaster, secret=version == 4
    )
    dispatched = owner._journal.append(debit)
    if version == 3:
        owner._journal.append(
            AiCallRecordV3.model_validate(
                {
                    **original.body(),
                    "v": 3,
                    "dispatch_record_hash": dispatched.record_hash,
                    "received": _unknown_timing(),
                },
                strict=True,
            )
        )
    else:
        owner._journal.append(
            _refusal(debit, dispatched.record_hash, original.result, original.at_utc_ns)
        )


def _refusal(
    debit: AiDispatchRecord | AiDispatchRecordV2,
    dispatch_hash: str,
    result: BrainCallResult,
    at_utc_ns: int,
) -> AiCallRecordV4:
    assert result.output_sha256 is not None
    return AiCallRecordV4(
        at_utc_ns=at_utc_ns,
        request_id=debit.request_id,
        dispatch_record_hash=dispatch_hash,
        dispatch=debit,
        core_received_utc_ns=at_utc_ns,
        received=_unknown_timing(),
        result_started_utc_ns=result.started_utc_ns,
        result_received_utc_ns=result.received_utc_ns,
        output_sha256=result.output_sha256,
        native_result_sha256=canonical_sha256(result.model_dump(mode="python")),
    )


def _append_management(owner: BrainOrderAuthorities, *, refusal: bool) -> None:
    final = _final(owner).record
    assert isinstance(final, AiCallRecord)
    pack = management.management_pack()
    scope = management_scope_of(
        pack,
        original_request_ref="unit:unrelated-management",
        deadline_utc_ns=final.deadline_utc_ns,
    )
    request = management.management_request(
        pack,
        scope=scope,
        cycle_id=scope.review_id,
        request_id=management_request_id_of(scope.review_id, management.PROVIDER),
        deadline_utc_ns=scope.deadline_utc_ns,
    )
    debit = AiDispatchRecordV2(
        at_utc_ns=owner._clock.now_utc_ns(),
        request_id=request.request_id,
        cycle_id=request.cycle_id,
        episode_id=scope.episode_id,
        symbol=None,
        provider_id=management.PROVIDER,
        account_id=request.account_id,
        model_id=request.model_id,
        role=Role.FINAL,
        purpose=CallPurpose.DECISION,
        round_no=0,
        attempt=0,
        output_schema_id="review.v2",
        pack_sha256=pack.pack_sha256,
        pack_ref=pack.pack_ref,
        prompt_sha256=canonical_sha256((request.system_text, request.user_text)),
        charter_sha256=DECLARED_CHARTER,
        context_ref="unit:management-history",
        context_generation=0,
        context_sha256=DECLARED_CONTEXT,
        deadline_utc_ns=request.deadline_utc_ns,
        scope_kind="MANAGEMENT",
        scope=scope,
    )
    dispatched = owner._journal.append(debit)
    raw = (
        json.dumps({"declared_public_test_token": "a" * 64})
        if refusal
        else management.management_reply(pack.pack_ref)
    )
    if not refusal:
        assert isinstance(management_result_of(pack, raw), Parsed)
    result = BrainCallResult.model_validate(
        {
            **final.result.model_dump(mode="python"),
            "request_id": request.request_id,
            "provider_id": management.PROVIDER,
            "account_id": request.account_id,
            "model": request.model_id,
            "output_json": raw,
            "output_sha256": hashlib.sha256(raw.encode()).hexdigest(),
        },
        strict=True,
    )
    if refusal:
        owner._journal.append(_refusal(debit, dispatched.record_hash, result, debit.at_utc_ns))
    else:
        owner._journal.append(
            AiCallRecordV2(
                at_utc_ns=debit.at_utc_ns,
                request_id=debit.request_id,
                cycle_id=debit.cycle_id,
                episode_id=debit.episode_id,
                symbol=None,
                role=Role.FINAL,
                purpose=CallPurpose.DECISION,
                round_no=0,
                attempt=0,
                output_schema_id="review.v2",
                pack_sha256=debit.pack_sha256,
                pack_ref=debit.pack_ref,
                prompt_sha256=debit.prompt_sha256,
                deadline_utc_ns=debit.deadline_utc_ns,
                result=result,
                check=CheckStatus.PARSED,
                check_reason=None,
                check_message=None,
                scope_kind="MANAGEMENT",
                scope=scope,
            )
        )


def _append(owner: BrainOrderAuthorities, family: Family) -> None:
    if family == "decision3":
        _decision_data(owner)
    else:
        _append_call(owner, version=3 if family == "call3" else 4)


@contextmanager
def _reopened(directory: Path, clock: ManualClock) -> Iterator[BrainOrderAuthorities]:
    with (
        BrainJournal(directory / "journal", clock, state_digest=provider_state_digest) as journal,
        PackStore(directory / "packs") as packs_store,
    ):
        owner = BrainOrderAuthorities(journal, packs_store, clock, SPECS)
        try:
            yield owner
        finally:
            owner.close()


def _assert_scoped_hold(owner: BrainOrderAuthorities, book: RiskBook) -> None:
    other = RiskBook.SIMULATION if book is RiskBook.PAPER else RiskBook.PAPER
    assert owner.for_book(other).registered_authorities() == {}
    with pytest.raises(BrainAuthorityUnavailableError) as refused:
        owner.for_book(book).registered_authorities()
    assert refused.value.args == ("BRAIN_UNSUPPORTED_HISTORY",)
    assert owner.for_book(other).registered_authorities() == {}


@pytest.mark.parametrize("family", ["decision3", "call3", "call4"])
@pytest.mark.parametrize("query", ["current", "reopen"])
@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_relevant_unsupported_history_holds_the_actual_accepted_v2_grant(
    tmp_path: Path, family: Family, query: str, book: RiskBook
) -> None:
    directory, clock = tmp_path / "accepted", ManualClock(CLOCK_NS)
    with published_authorities(directory, clock, book) as (owner, decision_id):
        assert decision_id is not None
        original = owner.for_book(book).registered_authorities()
        assert original[decision_id].symbols == ("BTCUSDT",)
        assert str(original[decision_id].size_factor) == "0.4"
        other = RiskBook.SIMULATION if book is RiskBook.PAPER else RiskBook.PAPER
        assert owner.for_book(other).registered_authorities() == {}
        _append(owner, family)
        if query == "current":
            _assert_scoped_hold(owner, book)
    if query == "reopen":
        with _reopened(directory, clock) as owner:
            _assert_scoped_hold(owner, book)


@pytest.mark.parametrize("family", ["decision3", "call3", "call4"])
def test_recovery_does_not_mint_v2_from_a_blocked_pending_final(
    tmp_path: Path, family: Family
) -> None:
    clock = ManualClock(CLOCK_NS)
    with published_authorities(tmp_path / "pending", clock, defer_final_publication=True) as (
        original,
        decision_id,
    ):
        assert decision_id is None
        _append(original, family)
        prefix = original._journal.replay()
        assert not any(isinstance(entry.record, DecisionRecordV2) for entry in prefix)
        original.close()
        recovered = BrainOrderAuthorities(original._journal, original._packs, clock, SPECS)
        try:
            # This case asserts no invented authority; it makes no query claim
            # about a pending discussion that has not published its V2 decision.
            assert original._journal.replay() == prefix
        finally:
            recovered.close()


@pytest.mark.parametrize(
    "family",
    ["other_decision3", "other_call3", "other_call4", "forecaster3", "management2", "management4"],
)
def test_unrelated_episode_forecast_and_management_history_do_not_poison(
    tmp_path: Path, family: Unrelated
) -> None:
    directory, clock = tmp_path / "accepted", ManualClock(CLOCK_NS)
    with published_authorities(directory, clock) as (owner, decision_id):
        assert decision_id is not None
        expected = dict(owner.for_book(RiskBook.PAPER).registered_authorities())
        assert decision_id in expected
        if family == "other_decision3":
            _decision_data(owner, other_episode=True)
        elif family in ("other_call3", "other_call4", "forecaster3"):
            _append_call(
                owner,
                version=4 if family == "other_call4" else 3,
                other_episode=family != "forecaster3",
                forecaster=family == "forecaster3",
            )
        else:
            _append_management(owner, refusal=family == "management4")
        assert owner.for_book(RiskBook.PAPER).registered_authorities() == expected
        assert owner.for_book(RiskBook.SIMULATION).registered_authorities() == {}
    with _reopened(directory, clock) as owner:
        assert owner.for_book(RiskBook.PAPER).registered_authorities() == expected
        assert owner.for_book(RiskBook.SIMULATION).registered_authorities() == {}


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_legacy_call1_v2_authority_remains_available_and_unchanged(
    tmp_path: Path, book: RiskBook
) -> None:
    directory, clock = tmp_path / "legacy", ManualClock(CLOCK_NS)
    with published_authorities(directory, clock, book) as (owner, decision_id):
        assert decision_id is not None
        expected = dict(owner.for_book(book).registered_authorities())
        assert decision_id in expected
    with _reopened(directory, clock) as owner:
        assert owner.for_book(book).registered_authorities() == expected
