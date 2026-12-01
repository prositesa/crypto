"""Properties of the pool and the discussion (brain plan task B4; property file 3 of 4).

The properties (a) to (g) of the test report, section 4, over generated answers:

* (a) no OK FINAL answer means no direction;
* (b) every direction traces to an OK FINAL answer that says it;
* (c) removing the ABSTAIN entries gives a byte-identical pool and decision;
* (d) an ABSTAIN is never recorded as LONG, SHORT or HOLD;
* (e) when every answer is an ABSTAIN there is no decision;
* (f) a standing RISK veto blocks any majority;
* (g) free text never changes a decision.

Plus: the order of the answers never changes a byte (mutation M44); scaling every weight by one
factor changes nothing (only the shares count); two accounts of one provider are one voter
(mutation M34); and the pool equals an exact ``fractions.Fraction`` oracle written here.

Inputs are built by construction from a fixed library of parsed answers (``discussion_builders``,
each built once); no ``max_examples`` is set (the profiles of tests/conftest.py decide).
"""

from collections import Counter
from decimal import Decimal
from fractions import Fraction
from typing import Any, Final

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from tests.unit.brain.discussion_builders import (
    ACCOUNT_2,
    CLIM,
    EPISODE,
    OLD_PACK_REF,
    PACK,
    PACK_REF,
    SUBJECT,
    SYMBOL,
    P,
    advice,
    forecast,
    probs,
    role_answer,
    ruling,
)
from tests.unit.brain.pack_builders import ACCOUNT, ADVISOR, CYCLE, DECISION, call_request
from tests.unit.brain.record_builders import ai_call
from tests.unit.brain.test_budget import debit
from tests.unit.brain.test_candidates import Chain, call_result
from tests.unit.brain.test_debate import AT_NS, HAPPY_KEYS, READY, STILL, default_reply, drive
from tests.unit.brain.test_debate import EPISODE as DEBATE_EPISODE
from trader.agent.brain.check import OutputCheck
from trader.agent.brain.debate import Ended, decision_record, step
from trader.agent.brain.discussion_engine import DiscussionRefusedError, episode_ledger
from trader_domain.brain_catalog import FAMILY_OF, ProviderId, Role
from trader_domain.brain_ensemble import (
    DEFAULT_ROUTING,
    DecisionSource,
    OutcomeKind,
    PoolForecast,
    RoleAnswer,
    RoleRouting,
    discussion_outcome,
    pool,
)
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_outputs import (
    Abstain,
    AdvisorV1,
    DecisionAction,
    DecisionV1,
    ObjectionLevel,
    Parsed,
    SchemaMode,
    Stance,
    parse_output,
)
from trader_domain.brain_records import AiDispatchRecord, CheckStatus
from trader_domain.brain_scoring import Probs
from trader_domain.brain_wire import BrainReason
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock

POOL_PROVIDERS: Final = (P.CLAUDE_CLI, P.AGY_CLI, P.CODEX_CLI, P.GROK_CLI, P.OLLAMA)
CLOUD_PROVIDERS: Final = (P.CLAUDE_CLI, P.AGY_CLI, P.CODEX_CLI, P.GROK_CLI)
W_CLIMS: Final = (Decimal(0), Decimal("0.1"), Decimal("0.25"), Decimal("0.5"))
STANCES: Final = ("LONG", "SHORT", "HOLD", "NO_TRADE", "ABSTAIN")
LEVELS: Final = ("NONE", "MINOR", "MATERIAL", "BLOCKING")
ACTIONS: Final = ("ENTER_LONG", "ENTER_SHORT", "NO_TRADE")
MODES: Final = ("ok", "ok", "ok", "missing", "old")
TEXT_FIELDS: Final = frozenset({"thesis", "bull_case", "bear_case", "rationale"})
"""The free-text fields of the answers that hold one text (lists and nested parts aside)."""
"""How an answer arrives: OK on the cycle's pack (most often), missing, or on an older pack."""

parts = st.tuples(st.integers(1, 20), st.integers(1, 20), st.integers(1, 20)).map(
    lambda value: probs(*value)
)


@st.composite
def pool_entries(draw: st.DrawFn, providers: tuple[Any, ...] = POOL_PROVIDERS) -> PoolForecast:
    provider = draw(st.sampled_from(providers))
    value = draw(st.one_of(st.none(), parts))
    fresh = draw(st.booleans()) or value is None
    account = draw(st.sampled_from((ACCOUNT, ACCOUNT_2)))
    return forecast(provider, value, account=account, pack_ref=PACK_REF if fresh else OLD_PACK_REF)


weight_maps = st.dictionaries(
    st.sampled_from(POOL_PROVIDERS), st.integers(0, 1000).map(lambda n: Decimal(n) / 1000)
)


def pooled_bytes(
    entries: list[PoolForecast], weights: dict[Any, Decimal], w_clim: Decimal
) -> bytes:
    return canonical_bytes(pool(entries, weights, CLIM, w_clim, subject=SUBJECT).view())


def counted(entry: PoolForecast) -> bool:
    return entry.ok and entry.pack_ref == PACK_REF


# --- the pool -----------------------------------------------------------------------------------

LOCAL_CAP: Final = Fraction(15, 100)


def oracle(entries: list[PoolForecast], weights: dict[Any, Decimal], w_clim: Decimal) -> Probs:
    """The plan's formula, written out again (identity calibration, the local cap at 0.15)."""
    groups: dict[Any, list[Probs]] = {}
    for entry in entries:
        if counted(entry) and entry.probs is not None:
            groups.setdefault(entry.voter.provider, []).append(entry.probs)
    means = {
        provider: [sum((value[i] for value in values), Fraction(0)) / len(values) for i in range(3)]
        for provider, values in groups.items()
    }
    raw = {provider: Fraction(weights.get(provider, Decimal(0))) for provider in means}
    total = sum(raw.values(), Fraction(0))
    shares = {provider: raw[provider] / total if total else Fraction(0) for provider in means}
    local = shares.get(P.OLLAMA, Fraction(0))
    if local > LOCAL_CAP:
        shares[P.OLLAMA] = LOCAL_CAP
        others = sum((value for key, value in shares.items() if key is not P.OLLAMA), Fraction(0))
        for key, value in list(shares.items()):
            if key is not P.OLLAMA and others:
                shares[key] = value + (local - LOCAL_CAP) * value / others
    rest = 1 - sum(shares.values(), Fraction(0))
    share = Fraction(w_clim)
    result = [
        share * CLIM[i]
        + (1 - share)
        * (sum((shares[p] * means[p][i] for p in means), Fraction(0)) + rest * CLIM[i])
        for i in range(3)
    ]
    return (result[0], result[1], result[2])


@given(st.lists(pool_entries(), max_size=6), weight_maps, st.sampled_from(W_CLIMS))
@example([forecast(P.CLAUDE_CLI, None)], {P.CLAUDE_CLI: Decimal(1)}, Decimal("0.25"))
@example([forecast(P.OLLAMA, probs(8, 1, 1))], {P.OLLAMA: Decimal(1)}, Decimal(0))
def test_c_d_the_pool_is_the_oracle_and_abstains_or_stale_answers_are_absent(
    entries: list[PoolForecast], weights: dict[Any, Decimal], w_clim: Decimal
) -> None:
    result = pool(entries, weights, CLIM, w_clim, subject=SUBJECT)
    assert result.probs == oracle(entries, weights, w_clim)
    assert sum(result.probs) == 1
    kept = [entry for entry in entries if counted(entry)]
    assert pooled_bytes(entries, weights, w_clim) == pooled_bytes(kept, weights, w_clim)
    voters = {entry.voter.provider for entry in kept}
    assert {member.provider for member in result.members} == voters
    assert result.ok_voters == len(voters)


@given(
    st.lists(pool_entries(), max_size=6).flatmap(st.permutations),
    weight_maps,
    st.sampled_from((Decimal(1), Decimal("0.5"), Decimal("0.25"), Decimal("0.1"))),
)
def test_neither_the_order_of_the_answers_nor_a_common_weight_factor_changes_a_byte(
    entries: list[PoolForecast], weights: dict[Any, Decimal], factor: Decimal
) -> None:
    scaled = {provider: weight * factor for provider, weight in weights.items()}
    assert pooled_bytes(entries, scaled, Decimal("0.25")) == pooled_bytes(
        sorted(entries, key=repr), weights, Decimal("0.25")
    )


@given(
    st.dictionaries(st.sampled_from(POOL_PROVIDERS), parts, max_size=5),
    weight_maps,
    st.sampled_from(W_CLIMS),
)
def test_two_accounts_of_one_provider_vote_once(
    answers: dict[Any, Probs], weights: dict[Any, Decimal], w_clim: Decimal
) -> None:
    single = [forecast(provider, value) for provider, value in answers.items()]
    doubled = single + [
        forecast(provider, value, account=ACCOUNT_2) for provider, value in answers.items()
    ]
    once = pool(single, weights, CLIM, w_clim, subject=SUBJECT)
    twice = pool(doubled, weights, CLIM, w_clim, subject=SUBJECT)
    assert twice.probs == once.probs
    assert [(m.provider, m.weight) for m in twice.members] == [
        (m.provider, m.weight) for m in once.members
    ]


# --- the discussion -----------------------------------------------------------------------------

DISCUSSION_PROVIDERS: Final = (P.CLAUDE_CLI, P.AGY_CLI, P.CODEX_CLI, P.GROK_CLI, P.OLLAMA)


def _arrival(answer: Any, mode: str) -> dict[str, Any]:
    if mode == "missing":
        return {"answer": None, "reason": BrainReason.INVALID_OUTPUT}
    return {"answer": answer, "pack_ref": OLD_PACK_REF if mode == "old" else PACK_REF}


@st.composite
def advisor_answers(draw: st.DrawFn) -> RoleAnswer:
    role = draw(st.sampled_from((Role.BULL, Role.BEAR, Role.RISK)))
    provider = draw(st.sampled_from(DISCUSSION_PROVIDERS))
    given_answer = advice(role.value, draw(st.sampled_from(STANCES)), draw(st.sampled_from(LEVELS)))
    return role_answer(role, provider, **_arrival(given_answer, draw(st.sampled_from(MODES))))


@st.composite
def final_answers(draw: st.DrawFn) -> list[RoleAnswer]:
    """At most one FINAL answer that can count, and at most one that failed."""
    answers = []
    if draw(st.booleans()):
        provider = draw(st.sampled_from(DISCUSSION_PROVIDERS))
        mode = draw(st.sampled_from(MODES))
        answers.append(
            role_answer(
                Role.FINAL, provider, **_arrival(ruling(draw(st.sampled_from(ACTIONS))), mode)
            )
        )
    if draw(st.booleans()):
        failed = role_answer(Role.FINAL, P.COPILOT_CLI, None, reason=BrainReason.TIMEOUT)
        answers.append(failed)
    return answers


discussions = st.tuples(
    st.lists(
        advisor_answers(), max_size=6, unique_by=lambda answer: (answer.role, answer.provider)
    ),
    final_answers(),
).map(lambda pair: [*pair[0], *pair[1]])


def outcome_bytes(answers: list[RoleAnswer]) -> bytes:
    return canonical_bytes(discussion_outcome(answers, pack_ref=PACK_REF, symbol=SYMBOL).view())


def counts(answer: RoleAnswer) -> bool:
    """The test's own reading of "an OK answer of this discussion" (current pack, allowed role,
    not an ABSTAIN)."""
    given_answer = answer.answer
    if given_answer is None or answer.pack_ref != PACK_REF or answer.provider is P.OLLAMA:
        return False
    return not (isinstance(given_answer, AdvisorV1) and given_answer.stance is Stance.ABSTAIN)


def is_abstain(answer: RoleAnswer) -> bool:
    given_answer = answer.answer
    return given_answer is None or (
        isinstance(given_answer, AdvisorV1) and given_answer.stance is Stance.ABSTAIN
    )


def vetoed(answers: list[RoleAnswer]) -> bool:
    """The test's own reading of the veto rule."""
    risks = [answer for answer in answers if answer.role is Role.RISK and counts(answer)]
    levels = [
        (answer.provider, getattr(answer.answer, "objection_level", None)) for answer in risks
    ]
    blocking = [provider for provider, level in levels if level is ObjectionLevel.BLOCKING]
    if not blocking:
        return False
    if len(blocking) > 1:
        return True
    relieving = {ObjectionLevel.NONE, ObjectionLevel.MINOR}
    return not any(
        FAMILY_OF[provider] is not FAMILY_OF[blocking[0]] and level in relieving
        for provider, level in levels
    )


@given(discussions)
def test_a_b_d_directions_trace_to_an_ok_final_and_abstains_are_never_stances(
    answers: list[RoleAnswer],
) -> None:
    result = discussion_outcome(answers, pack_ref=PACK_REF, symbol=SYMBOL)
    finals = [answer for answer in answers if answer.role is Role.FINAL and counts(answer)]
    # (a) no OK FINAL answer, no direction (and no decision at all).
    if not finals:
        assert result.direction is None
        assert result.kind is OutcomeKind.NO_DECISION
    # (b) a direction is the action of the one OK FINAL answer, and its source is FINAL.
    if result.direction is not None:
        assert len(finals) == 1
        assert result.final is not None
        assert result.final.request_id == finals[0].request_id
        assert getattr(finals[0].answer, "action", None) is result.direction
        assert result.source is DecisionSource.FINAL
    # (d) the votes are the counted advisors' own stances; an ABSTAIN is none of them.
    assert all(vote.stance is not Stance.ABSTAIN for vote in result.votes)
    if result.kind is OutcomeKind.DECIDED:
        expected = Counter(
            (answer.role, answer.provider, getattr(answer.answer, "stance", None))
            for answer in answers
            if answer.role is not Role.FINAL and counts(answer)
        )
        assert Counter((v.role, v.provider, v.stance) for v in result.votes) == expected
        # (f) a standing RISK veto is the SYSTEM's NO_TRADE, whatever the majority says.
        assert (result.source is DecisionSource.SYSTEM) == vetoed(answers)
        if vetoed(answers):
            assert result.direction is None


@given(discussions.flatmap(st.permutations))
def test_c_removing_abstains_or_reordering_changes_no_byte_of_the_decision(
    answers: list[RoleAnswer],
) -> None:
    kept = [answer for answer in answers if not is_abstain(answer)]
    assert outcome_bytes(answers) == outcome_bytes(sorted(kept, key=repr))


@given(discussions)
def test_e_when_every_answer_abstains_there_is_no_decision(answers: list[RoleAnswer]) -> None:
    silent = [
        role_answer(answer.role, answer.provider, None, reason=BrainReason.TIMEOUT)
        for answer in answers
    ]
    abstaining = [
        role_answer(answer.role, answer.provider, advice(answer.role.value, "ABSTAIN"))
        for answer in answers
        if answer.role is not Role.FINAL
    ]
    for case in (silent, abstaining):
        result = discussion_outcome(case, pack_ref=PACK_REF, symbol=SYMBOL)
        assert result.kind is OutcomeKind.NO_DECISION
        assert (result.action, result.direction) == (None, None)


def checked_discussion_absence(
    seat: tuple[int, Role, ProviderId], reason: BrainReason
) -> tuple[RoleAnswer, AiDispatchRecord, Chain, ManualClock]:
    """Bind the actual output check to the journal rows for this call."""
    round_no, role, provider = seat
    schema = DECISION if role is Role.FINAL else ADVISOR
    original_id = request_id_of(EPISODE, role, provider, 0, round_no=round_no)
    deadline = 20
    request = call_request(PACK, schema, role).model_copy(
        update={"request_id": original_id, "deadline_utc_ns": deadline}
    )
    clock = ManualClock(10)
    checker = OutputCheck(request, PACK, clock, provider=provider, symbol=SYMBOL)
    answer = ruling("NO_TRADE") if role is Role.FINAL else default_reply(role)
    if reason is BrainReason.UNGROUNDED_OUTPUT:
        answer = answer.model_copy(update={"pack_hash": OLD_PACK_REF})
    raw = "{}" if reason is BrainReason.INVALID_OUTPUT else answer.model_dump_json()
    received = deadline + 1 if reason is BrainReason.LATE else 12
    result = call_result(original_id, raw, received).model_copy(
        update={"provider_id": provider, "model": request.model_id}
    )

    first = debit(
        clock,
        request_id=original_id,
        cycle_id=CYCLE,
        episode_id=EPISODE,
        symbol=SYMBOL,
        role=role,
        round_no=round_no,
        attempt=0,
        purpose=request.purpose,
        output_schema_id=schema,
        pack_ref=request.pack_ref,
        pack_sha256=request.pack_sha256,
        prompt_sha256="a" * 64,
        deadline_utc_ns=deadline,
        provider_id=provider,
        model_id=request.model_id,
        charter_sha256="c" * 64,
    )
    # A future runner timestamp is stale until the owner's clock has reached it.
    if reason is not BrainReason.STALE_RESPONSE:
        clock.advance_ns(received - clock.now_utc_ns())
    checked = checker.check(result)
    assert isinstance(checked, Abstain)
    assert checked.reason is reason
    chain = Chain()
    chain.add(first)
    chain.add(
        ai_call(
            request_id=first.request_id,
            cycle_id=first.cycle_id,
            episode_id=first.episode_id,
            symbol=first.symbol,
            role=first.role,
            round_no=first.round_no,
            attempt=first.attempt,
            purpose=first.purpose,
            output_schema_id=first.output_schema_id,
            pack_ref=first.pack_ref,
            pack_sha256=first.pack_sha256,
            prompt_sha256=first.prompt_sha256,
            deadline_utc_ns=first.deadline_utc_ns,
            result=result,
            at_utc_ns=clock.now_utc_ns(),
            check=CheckStatus.ABSTAIN,
            check_reason=checked.reason,
            check_message=checked.message,
        )
    )
    (absent,) = episode_ledger(chain.entries, EPISODE).answers
    assert absent.request_id == original_id
    assert absent.reason is reason
    assert absent.answer is None
    return absent, first, chain, clock


@given(
    seat=st.sampled_from(HAPPY_KEYS),
    reason=st.sampled_from(
        (
            BrainReason.INVALID_OUTPUT,
            BrainReason.UNGROUNDED_OUTPUT,
            BrainReason.LATE,
            BrainReason.STALE_RESPONSE,
        )
    ),
)
def test_a_checked_abstention_in_its_discussion_round_cannot_cast_a_vote(
    seat: tuple[int, Role, ProviderId], reason: BrainReason
) -> None:
    """HB3: the checked call can contribute neither a stance nor an invented FINAL."""
    round_no, role, provider = seat
    absent, first, chain, clock = checked_discussion_absence(seat, reason)
    original_id = first.request_id
    assert absent.reason is not None

    # An elapsed deadline cannot admit a new debit. For timely answers, check the
    # actual ledger rule on the same account, model, deadline, role and round.
    if clock.now_utc_ns() <= first.deadline_utc_ns:
        repair_id = request_id_of(EPISODE, role, provider, 1, round_no=round_no)
        repair = first.model_copy(
            update={"request_id": repair_id, "attempt": 1, "at_utc_ns": clock.now_utc_ns()}
        )
        chain.add(repair)
        if reason is BrainReason.INVALID_OUTPUT:
            assert episode_ledger(chain.entries, EPISODE).dispatches == (first, repair)
            chain.add(repair)
            with pytest.raises(DiscussionRefusedError, match="DISCUSSION_DUPLICATE_DISPATCH"):
                episode_ledger(chain.entries, EPISODE)
            with pytest.raises(ValueError, match="attempt must be an integer"):
                request_id_of(EPISODE, role, provider, 2, round_no=round_no)
        else:
            with pytest.raises(
                DiscussionRefusedError, match="DISCUSSION_REPAIR_NOT_INVALID_OUTPUT"
            ):
                episode_ledger(chain.entries, EPISODE)

    routing = RoleRouting({**DEFAULT_ROUTING.chains, role: (provider,)})
    trace = drive({seat: absent.reason}, routing=routing)
    selected = [call.request_id for call in trace.calls if (call.round_no, call.role) == seat[:2]]
    assert selected == [original_id]
    answers = [absent if row.request_id == original_id else row for row in trace.answers]
    assert sum(row is absent for row in answers) == 1
    terminal = step(
        DEBATE_EPISODE,
        routing=routing,
        states=READY,
        calls=trace.calls,
        answers=answers,
        now_ms=trace.now_ms,
        marks=STILL,
    )
    assert isinstance(terminal, Ended)
    recorded = decision_record(DEBATE_EPISODE, terminal, at_utc_ns=AT_NS).outcome
    assert all(vote.request_id != original_id for vote in recorded.votes)
    if role is Role.FINAL:
        assert (recorded.kind, recorded.action, recorded.final) == (
            OutcomeKind.NO_DECISION,
            None,
            None,
        )
        positive = parse_output(
            ruling("NO_TRADE").model_dump_json(),
            DECISION,
            call_request(PACK, DECISION),
            PACK,
            mode=SchemaMode.NATIVE,
            symbol=SYMBOL,
        )
        assert isinstance(positive, Parsed)
        assert isinstance(positive.answer, DecisionV1)
        final_trace = drive({seat: positive.answer}, routing=routing)
        decided = decision_record(DEBATE_EPISODE, final_trace.ended, at_utc_ns=AT_NS).outcome
        assert (decided.kind, decided.action, decided.source) == (
            OutcomeKind.DECIDED,
            DecisionAction.NO_TRADE,
            DecisionSource.FINAL,
        )


@given(discussions, st.text(max_size=60))
def test_g_free_text_never_changes_a_decision(answers: list[RoleAnswer], text: str) -> None:
    rewritten = []
    for answer in answers:
        given_answer = answer.answer
        if given_answer is None:
            rewritten.append(answer)
            continue
        names = type(given_answer).free_text & TEXT_FIELDS
        changed = given_answer.model_copy(update=dict.fromkeys(names, text))
        rewritten.append(
            RoleAnswer(
                answer.role,
                answer.provider,
                answer.account_id,
                answer.request_id,
                answer.pack_ref,
                changed,
            )
        )
    assert outcome_bytes(answers) == outcome_bytes(rewritten)
