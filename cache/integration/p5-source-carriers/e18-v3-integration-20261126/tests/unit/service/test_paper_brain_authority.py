"""Real journal/PackStore/B2/quorum provenance of a non-LIVE V2 decision.

Provider messages here are controlled offline fixture data, never provider access
or a native safe-box attestation. Their semantic check and journal I/O are real.
"""

from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.discussion_builders import full_quorum
from tests.unit.brain.pack_builders import CYCLE, call_request, decision_answer, symbol_facts
from tests.unit.brain.record_builders import ai_call, call_result
from trader.agent.brain.check import OutputCheck
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.sys.service.brain_packs import PackStore
from trader.sys.service.paper_brain_authority import BrainOrderAuthorities
from trader_domain.brain_catalog import Role
from trader_domain.brain_ensemble import RoleAnswer, discussion_outcome
from trader_domain.brain_ids import episode_id_of
from trader_domain.brain_outputs import Abstain, AdvisorV1, DecisionV1, DecisionV2, Parsed
from trader_domain.brain_pack import BarSeries, EvidencePack, FundingSection, SymbolFacts
from trader_domain.brain_records import CheckStatus, DecisionRecord, DecisionRecordV2
from trader_domain.brain_specs import SPECS
from trader_domain.brain_wire import BrainCallRequest, request_sha256
from trader_domain.clock import ManualClock
from trader_domain.guard_wire import AuthoritySide
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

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
