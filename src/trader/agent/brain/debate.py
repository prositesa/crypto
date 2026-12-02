"""B9 discussion engine kernel: which brain to call next, and when the discussion has ended.

"A candidate was admitted; given the seats, the answers received so far and the exchange time,
whom do I call now, whom do I call instead of a brain that failed, and what did the discussion
decide?" This module answers that as pure DATA. It calls no brain, reads no clock, writes no
journal and holds no runtime: the runner, the journal and the cycle wiring are later slices and
consume these values. The materials each role reads come from ``discussion.round_material``; the
pool, the routing, the quorum, the risk veto and the outcome from ``brain_ensemble``; neither is
changed here.

ADMISSION (``open_episode``). An ``Episode`` is opened only when the debate
counters allow it: ``debate.dedupe_s`` (3600 s) since the last discussion of the same symbol ON
THE SAME SIDE gives ``Skip(DEDUPED)`` (a flipped side is admitted), and ``debate.max_per_day``
(12) discussions already started this UTC day gives ``Skip(DEBATE_CAP)``. The rules are those of
``brain_ensemble.candidate_gate`` (checked again here so an Episode cannot exist without them);
``counters_after`` is the counters once the episode started.

THE ROUNDS (``step``), in this order; each stage starts only when the previous one is settled:

1. round 1, BULL and BEAR in parallel (blind: their material holds the subject only);
2. round 1, RISK (reads both sides and the candidate plan);
3. round 2 when ``debate.rounds`` is 2: BULL, BEAR and RISK in parallel, each called on the
   provider that gave its counted round-1 answer (a revision of its own answer, so no hop: when
   the revision fails, the round-1 answer stands); a role without a counted round-1 answer has
   no round 2;
4. FINAL (the moderator; reads every advisor's latest answer, the plan and the pooled numbers).

A SEAT and its FALLBACK HOPS. A role is called on the first provider of its chain
(``RoleRouting.chain``: the separation rules of BULL/BEAR and RISK/FINAL are the routing's).
When that call fails (the answer is absent with its reason, the answer names another pack or
symbol, or no answer came by the call's deadline) the next provider of the chain is called, at
most ``MAX_HOPS`` (2) times; then the role is EXHAUSTED. An ABSTAIN is an answer (no hop); it does
not count. Calls already issued keep their place in the sequence even when the provider's state
changed since. Once a hop is issued, the call it replaced is SUPERSEDED: an answer to it that
arrives late is accepted as DATA but never read (no seat, no quote, no vote), so a role holds at
most one answer per round. FINAL is called apart from the families of the counted RISK answers
when its chain has another provider (the routing separates RISK from the FINAL SEAT; a FINAL hop
must not land on the RISK's family either).

EARLY ENDS. After stage 1 without a counted BULL or BEAR answer, and after stage 2 without a
counted RISK answer, the discussion ends NO_DECISION AI_UNAVAILABLE without calling the later
roles (the quorum, C22, can no longer be met). After FINAL, ``brain_ensemble.discussion_outcome``
judges the quorum, the risk veto and the moderator's action over each seat's LATEST COUNTED
answer: a counted round-2 revision replaces the round-1 answer of its seat, while a round-2
ABSTAIN or failure leaves the counted round-1 answer standing (the same answer
``discussion.quote_peers`` shows FINAL, so the moderator reads exactly the answers that vote).
A DECIDED outcome is then checked for drift (``discussion.drift_outcome``): beyond the threshold
it is NO_DECISION STALE_MOVED.

DEADLINES. A call of round 1 or 2 is due ``episode.timeout_s.advisor`` (150 s) after it is
issued, FINAL ``episode.timeout_s.final`` (210 s), never after the episode's deadline
``t0_next + 300 s``. A step strictly after the episode's deadline ends NO_DECISION LATE whatever
was received (``discussion.is_late``).

FREE TEXT. Nothing here reads a thesis or any other free text: the calls depend on which answers
exist and count, the outcome on structured fields (``brain_ensemble``, mutation M47), and a peer's
words reach a role only inside the quoted ``peer_answers`` field of its material.

THE RECORD (``decision_record``): ``DecisionRecord.of`` over the ended outcome (mode EARLY: a
hypothetical decision, scored, never sent; no discussion output reaches an order until B17).

Owner document: the brain plan of 2026-10-15, task B9 (discussion rounds, cap, dedupe, deadlines,
    drift, DECISION record) and task B4 (``RoleRouting.chain``, ``DiscussionState``,
    ``decide_quorum``, ``risk_veto``).
Filled in: the early brain (brain plan task B9, 2026-11-12), the engine kernel only.

Pure: no I/O, no clock, no randomness, no process state.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from trader.agent.brain.discussion import (
    DEFAULT_DRIFT_SIGMA,
    MAX_DRIFT_SIGMA,
    MIN_DRIFT_SIGMA,
    ROUND_1,
    ROUND_2,
    ROUND_FINAL,
    VISIBILITY,
    CalibrationContext,
    CandidatePlan,
    RoundMaterial,
    answer_round,
    counted,
    drift_outcome,
    is_late,
    late_deadline_ms,
    round_material,
)
from trader_domain.brain_catalog import FAMILY_OF, ProviderFamily, ProviderId, Role
from trader_domain.brain_ensemble import (
    DEFAULT_ENSEMBLE_POLICY,
    MAX_DEBATE_ROUNDS,
    MAX_HOPS,
    SECOND_MS,
    Candidate,
    DebateCounters,
    DiscussionOutcome,
    DiscussionPhase,
    EnsemblePolicy,
    NoDecisionReason,
    OutcomeKind,
    PoolResult,
    RoleAnswer,
    RoleRouting,
    SeatState,
    Skip,
    SkipReason,
    discussion_outcome,
    no_decision_outcome,
)
from trader_domain.brain_ids import MAX_ATTEMPT, MAX_INT64, episode_id_of, request_id_of
from trader_domain.brain_outputs import AdvisorV1, DecisionV1, DecisionV2
from trader_domain.brain_records import DecisionMode, DecisionRecord

_SIDES: Final = (Role.BULL, Role.BEAR)
_ADVISORS: Final = (Role.BULL, Role.BEAR, Role.RISK)
_PHASE_OF: Final = {
    ROUND_1: DiscussionPhase.ADVISORS_R1,
    ROUND_2: DiscussionPhase.CRITIQUE_R2,
    ROUND_FINAL: DiscussionPhase.FINAL,
}


def _whole(value: object, low: int, high: int, name: str) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in {low}..{high}")
    return value


# --- admission: the cap and the dedupe ------------------------------------------------------------


def _deduped(candidate: Candidate, counters: DebateCounters, policy: EnsemblePolicy) -> bool:
    """True when the last discussion of this symbol was on the same side within the dedupe."""
    return (
        counters.last_start_ms is not None
        and counters.last_side is candidate.side
        and counters.now_ms - counters.last_start_ms < policy.debate_dedupe_s * SECOND_MS
    )


def _capped(counters: DebateCounters, policy: EnsemblePolicy) -> bool:
    """True when ``debate.max_per_day`` discussions were already started this UTC day."""
    return counters.started_today >= policy.debate_max_per_day


def admission(
    candidate: Candidate,
    counters: DebateCounters,
    *,
    policy: EnsemblePolicy = DEFAULT_ENSEMBLE_POLICY,
) -> Skip | None:
    """``Skip(DEDUPED)``, ``Skip(DEBATE_CAP)`` (in that order, as the gate) or None: admitted.

    Raises:
        TypeError: an argument is not of its type.
    """
    given: tuple[object, object] = (candidate, counters)
    if not isinstance(given[0], Candidate) or not isinstance(given[1], DebateCounters):
        raise TypeError("a Candidate and DebateCounters are admitted")
    if _deduped(candidate, counters, policy):
        return Skip(SkipReason.DEDUPED)
    if _capped(counters, policy):
        return Skip(SkipReason.DEBATE_CAP)
    return None


def counters_after(counters: DebateCounters, candidate: Candidate) -> DebateCounters:
    """The counters once a discussion of ``candidate`` started at ``counters.now_ms``."""
    return DebateCounters(
        now_ms=counters.now_ms,
        started_today=counters.started_today + 1,
        last_side=candidate.side,
        last_start_ms=counters.now_ms,
    )


# --- the episode ----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Episode:
    """One admitted discussion: its cycle, candidate, pool, plan, deadline and settings.

    Raises:
        ValueError: the candidate is not of the pool, the plan is on another side, a time is not
            exchange milliseconds, or ``drift_sigma`` is out of its range.
    """

    cycle_id: str
    candidate: Candidate
    pool: PoolResult
    plan: CandidatePlan | None
    t0_next_ms: int
    policy: EnsemblePolicy = DEFAULT_ENSEMBLE_POLICY
    drift_sigma: Decimal = DEFAULT_DRIFT_SIGMA
    calibration: CalibrationContext | None = None

    def __post_init__(self) -> None:
        episode_id_of(self.cycle_id, self.candidate.subject.symbol)
        same = self.candidate.subject == self.pool.subject
        if not same or self.candidate.pool_sha256 != self.pool.sha256():
            raise ValueError("the candidate is not of this pool")
        if self.plan is not None and self.plan.side is not self.candidate.side:
            raise ValueError("the candidate plan is on another side than the candidate")
        late_deadline_ms(self.t0_next_ms)
        drift: object = self.drift_sigma
        if not isinstance(drift, Decimal) or not MIN_DRIFT_SIGMA <= drift <= MAX_DRIFT_SIGMA:
            raise ValueError(f"drift_sigma is in {MIN_DRIFT_SIGMA}..{MAX_DRIFT_SIGMA}")

    @property
    def episode_id(self) -> str:
        """The id of this discussion (``brain_ids.episode_id_of``)."""
        return episode_id_of(self.cycle_id, self.candidate.subject.symbol)

    @property
    def pack_ref(self) -> str:
        return self.candidate.subject.pack_ref

    @property
    def symbol(self) -> str:
        return self.candidate.subject.symbol

    @property
    def late_ms(self) -> int:
        """The moment after which the discussion ends NO_DECISION LATE."""
        return late_deadline_ms(self.t0_next_ms)


def open_episode(episode: Episode, counters: DebateCounters) -> Episode | Skip:
    """``episode`` when its candidate is admitted under its policy, else the ``Skip`` of the
    cap or the dedupe (``admission``).

    Raises:
        TypeError: an argument is not of its type.
    """
    given: object = episode
    if not isinstance(given, Episode):
        raise TypeError("an Episode is opened")
    skip = admission(episode.candidate, counters, policy=episode.policy)
    return episode if skip is None else skip


# --- calls, steps and marks -----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class RoleCall:
    """One issued call: a round, a role, a provider, its request id and its deadline.

    Raises:
        ValueError: the round does not fit the role, or a field is out of range.
        TypeError: ``role`` or ``provider`` is not a member of its enumeration.
    """

    round_no: int
    role: Role
    provider: ProviderId
    request_id: str
    deadline_ms: int

    def __post_init__(self) -> None:
        given: tuple[object, object] = (self.role, self.provider)
        if not isinstance(given[0], Role) or not isinstance(given[1], ProviderId):
            raise TypeError("a call names a Role and a ProviderId")
        if (self.round_no, self.role) not in VISIBILITY:
            raise ValueError(f"{self.role} is not called in round {self.round_no}")
        _whole(self.deadline_ms, 0, MAX_INT64, "deadline_ms")


@dataclass(frozen=True, slots=True)
class CallOrder:
    """A call to issue now and the material its role reads."""

    call: RoleCall
    material: RoundMaterial


@dataclass(frozen=True, slots=True)
class Pending:
    """The discussion is open: the calls to issue now (possibly none), and when to step again
    at the latest when nothing arrives (the first deadline that can change the next step)."""

    phase: DiscussionPhase
    orders: tuple[CallOrder, ...]
    wake_ms: int


@dataclass(frozen=True, slots=True)
class Ended:
    """The discussion ended with ``outcome`` (DECIDED or NO_DECISION)."""

    outcome: DiscussionOutcome


@dataclass(frozen=True, slots=True)
class Marks:
    """The marks of the drift check: now, the pack's, and the pack's relative ``sigma_1h``."""

    mark_now: Decimal
    pack_mark: Decimal
    sigma_1h: Decimal


# --- the engine's reading of calls and answers ----------------------------------------------------

type _Key = tuple[int, Role, ProviderId]


def _round_of(answer: RoleAnswer, episode_id: str) -> int | None:
    """The round of ``answer``'s request id in ``episode_id`` (FINAL: 3), else None."""
    if answer.role is Role.FINAL:
        ids = {
            request_id_of(episode_id, Role.FINAL, answer.provider, attempt, round_no=ROUND_FINAL)
            for attempt in range(MAX_ATTEMPT + 1)
        }
        return ROUND_FINAL if answer.request_id in ids else None
    return answer_round(answer, episode_id)


def _calls_by_key(calls: Sequence[RoleCall], episode_id: str) -> dict[_Key, RoleCall]:
    found: dict[_Key, RoleCall] = {}
    for call in calls:
        if not isinstance(call, RoleCall):
            raise TypeError("calls must be RoleCall values")
        expected = request_id_of(episode_id, call.role, call.provider, 0, round_no=call.round_no)
        if call.request_id != expected:
            raise ValueError("a call's request id is not of this episode, role, provider and round")
        key = (call.round_no, call.role, call.provider)
        if key in found:
            raise ValueError("one call per round, role and provider")
        found[key] = call
    return found


def _answers_by_key(
    answers: Sequence[RoleAnswer], episode_id: str, calls: Mapping[_Key, RoleCall]
) -> dict[_Key, RoleAnswer]:
    found: dict[_Key, RoleAnswer] = {}
    for answer in answers:
        if not isinstance(answer, RoleAnswer):
            raise TypeError("answers must be RoleAnswer values")
        round_no = _round_of(answer, episode_id)
        key = (round_no or 0, answer.role, answer.provider)
        if round_no is None or key not in calls:
            raise ValueError("an answer to no call of this episode")
        if key in found:
            raise ValueError("one answer per call")
        found[key] = answer
    return found


def _usable(answer: RoleAnswer, episode: Episode) -> bool:
    """True when the call gave an answer about this pack and symbol (an ABSTAIN included)."""
    given = answer.answer
    if not isinstance(given, AdvisorV1 | DecisionV1 | DecisionV2):
        return False
    same_pack = answer.pack_ref == episode.pack_ref and given.pack_hash == episode.pack_ref
    return same_pack and given.symbol == episode.symbol


def _counts(answer: RoleAnswer, episode: Episode) -> bool:
    """True when ``answer`` counts: an advisor's (``discussion.counted``) or a usable FINAL."""
    if answer.role is Role.FINAL:
        return _usable(answer, episode)
    return counted(answer, pack_ref=episode.pack_ref, symbol=episode.symbol)


@dataclass(frozen=True, slots=True)
class _Seat:
    """How one role stands in one round: answered, waiting, to call, or exhausted."""

    answer: RoleAnswer | None = None
    pending: RoleCall | None = None
    to_call: ProviderId | None = None


def _chain(
    routing: RoleRouting, role: Role, states: Mapping[ProviderId, SeatState]
) -> list[ProviderId]:
    """The role's fallback chain as the routing gives it (its separation rules included)."""
    return list(routing.chain(role, states))


def _apart_from_risk(
    chain: list[ProviderId], risk_families: frozenset[ProviderFamily]
) -> list[ProviderId]:
    """FINAL's chain without the counted RISK answers' families when another provider remains."""
    apart = [provider for provider in chain if FAMILY_OF[provider] not in risk_families]
    return apart or chain


def _sequence(issued: list[ProviderId], chain: list[ProviderId], *, hops: bool) -> list[ProviderId]:
    """The providers a role is tried on: those already called, then the chain; capped."""
    if not hops:
        return issued[:1] or chain[:1]
    rest = [provider for provider in chain if provider not in issued]
    return (issued + rest)[: 1 + MAX_HOPS]


@dataclass(frozen=True, slots=True)
class _Board:
    """Everything a step reads, checked once."""

    episode: Episode
    calls: Mapping[_Key, RoleCall]
    order: tuple[_Key, ...]
    answers: Mapping[_Key, RoleAnswer]
    now_ms: int

    def superseded(self, key: _Key) -> bool:
        """True when a later call of the same round and role was issued (a hop replaced it)."""
        later = self.order[self.order.index(key) + 1 :]
        return any(other[:2] == key[:2] for other in later)

    def failed(self, key: _Key) -> bool:
        if self.superseded(key):
            return True
        answer = self.answers.get(key)
        if answer is not None:
            return not _usable(answer, self.episode)
        return self.now_ms > self.calls[key].deadline_ms

    def seat(self, round_no: int, role: Role, chain: list[ProviderId], *, hops: bool) -> _Seat:
        issued = [k[2] for k in self.order if k[0] == round_no and k[1] is role]
        for provider in _sequence(issued, chain, hops=hops):
            key = (round_no, role, provider)
            if key not in self.calls:
                return _Seat(to_call=provider)
            if not self.failed(key):
                answer = self.answers.get(key)
                return (
                    _Seat(answer=answer) if answer is not None else _Seat(pending=self.calls[key])
                )
        return _Seat()

    def chosen(self) -> list[tuple[_Key, RoleAnswer]]:
        """The answers the seats hold: of calls not failed (so never a superseded call's)."""
        return [
            (key, self.answers[key])
            for key in sorted(self.answers, key=_key_order)
            if not self.failed(key)
        ]

    def counted_in(self, round_no: int, role: Role) -> list[RoleAnswer]:
        return [
            answer
            for key, answer in self.chosen()
            if key[0] == round_no and key[1] is role and _counts(answer, self.episode)
        ]

    def latest(self) -> list[RoleAnswer]:
        """Each role's latest COUNTED held answer (a counted revision replaces its round-1
        answer; a round-2 ABSTAIN does not withdraw it), as ``quote_peers`` shows FINAL."""
        by_role: dict[Role, tuple[int, RoleAnswer]] = {}
        held_final: list[RoleAnswer] = []
        for key, answer in self.chosen():
            if not _counts(answer, self.episode):
                continue
            if key[1] is Role.FINAL:
                held_final.append(answer)
                continue
            held = by_role.get(key[1])
            if held is None or held[0] < key[0]:
                by_role[key[1]] = (key[0], answer)
        return [answer for _, answer in by_role.values()] + held_final


def _key_order(key: _Key) -> tuple[int, int, str]:
    return (key[0], tuple(Role).index(key[1]), key[2].value)


# --- the step -------------------------------------------------------------------------------------


def _timeout_s(round_no: int, policy: EnsemblePolicy) -> int:
    return policy.final_timeout_s if round_no == ROUND_FINAL else policy.advisor_timeout_s


def _order(board: _Board, round_no: int, role: Role, provider: ProviderId) -> CallOrder:
    episode = board.episode
    deadline = min(board.now_ms + _timeout_s(round_no, episode.policy) * SECOND_MS, episode.late_ms)
    call = RoleCall(
        round_no,
        role,
        provider,
        request_id_of(episode.episode_id, role, provider, 0, round_no=round_no),
        deadline,
    )
    readable = VISIBILITY[round_no, role].peer_rounds
    peers = [answer for key, answer in board.chosen() if key[0] in readable]
    material = round_material(
        round_no=round_no,
        role=role,
        episode_id=episode.episode_id,
        candidate=episode.candidate,
        answers=peers,
        plan=episode.plan,
        pool=episode.pool,
        calibration=episode.calibration,
    )
    return CallOrder(call, material)


def _stage(board: _Board, round_no: int, seats: Mapping[Role, _Seat]) -> Pending | None:
    """The Pending of an unsettled stage (calls to issue, deadlines to wait on), else None."""
    orders = tuple(
        _order(board, round_no, role, seat.to_call)
        for role, seat in seats.items()
        if seat.to_call is not None
    )
    waits = [order.call.deadline_ms for order in orders]
    waits += [seat.pending.deadline_ms for seat in seats.values() if seat.pending is not None]
    if not waits:
        return None
    wake = min([*waits, board.episode.late_ms]) + 1
    return Pending(_PHASE_OF[round_no], orders, wake)


def _unavailable(episode: Episode) -> Ended:
    return Ended(
        no_decision_outcome(
            NoDecisionReason.AI_UNAVAILABLE, pack_ref=episode.pack_ref, symbol=episode.symbol
        )
    )


def _decide(board: _Board) -> DiscussionOutcome:
    """The outcome over each seat's latest answer (``brain_ensemble.discussion_outcome``)."""
    episode = board.episode
    return discussion_outcome(board.latest(), pack_ref=episode.pack_ref, symbol=episode.symbol)


def _drifted(outcome: DiscussionOutcome, episode: Episode, marks: Marks) -> DiscussionOutcome:
    """A DECIDED outcome checked for drift: STALE_MOVED beyond the threshold, else unchanged."""
    if outcome.kind is not OutcomeKind.DECIDED:
        return outcome
    stale = drift_outcome(
        mark_now=marks.mark_now,
        pack_mark=marks.pack_mark,
        sigma_1h=marks.sigma_1h,
        drift_sigma=episode.drift_sigma,
        pack_ref=episode.pack_ref,
        symbol=episode.symbol,
    )
    return outcome if stale is None else stale


def _advisor_stages(
    board: _Board, routing: RoleRouting, states: Mapping[ProviderId, SeatState]
) -> Pending | Ended | None:
    episode = board.episode
    sides = {
        role: board.seat(ROUND_1, role, _chain(routing, role, states), hops=True) for role in _SIDES
    }
    waiting = _stage(board, ROUND_1, sides)
    if waiting is not None:
        return waiting
    if not any(board.counted_in(ROUND_1, role) for role in _SIDES):
        return _unavailable(episode)
    risk = {
        Role.RISK: board.seat(ROUND_1, Role.RISK, _chain(routing, Role.RISK, states), hops=True)
    }
    waiting = _stage(board, ROUND_1, risk)
    if waiting is not None:
        return waiting
    if not board.counted_in(ROUND_1, Role.RISK):
        return _unavailable(episode)
    if episode.policy.debate_rounds == MAX_DEBATE_ROUNDS:
        revisions = {
            role: board.seat(ROUND_2, role, [answers[0].provider], hops=False)
            for role in _ADVISORS
            if (answers := board.counted_in(ROUND_1, role))
        }
        waiting = _stage(board, ROUND_2, revisions)
        if waiting is not None:
            return waiting
    return None


def step(
    episode: Episode,
    *,
    routing: RoleRouting,
    states: Mapping[ProviderId, SeatState],
    calls: Sequence[RoleCall],
    answers: Sequence[RoleAnswer],
    now_ms: int,
    marks: Marks,
) -> Pending | Ended:
    """The next step of ``episode`` at exchange time ``now_ms`` (the module docstring).

    ``calls`` are every call issued so far (in the order they were issued), ``answers`` every
    answer received so far (absent answers with their reason included), ``states`` the routing
    states now and ``marks`` the drift check's marks now. A late answer to a call a hop already
    replaced may be given: it is accepted and never read (the module docstring, SUPERSEDED).

    Raises:
        ValueError: a call or an answer is not of this episode, is given twice, or an answer has
            no call; ``now_ms`` is not exchange milliseconds.
        TypeError: a call or an answer is not of its type.
    """
    given: tuple[object, object] = (episode, marks)
    if not isinstance(given[0], Episode) or not isinstance(given[1], Marks):
        raise TypeError("an Episode and Marks are stepped")
    _whole(now_ms, 0, MAX_INT64, "now_ms")
    by_call = _calls_by_key(calls, episode.episode_id)
    board = _Board(
        episode,
        by_call,
        tuple((call.round_no, call.role, call.provider) for call in calls),
        _answers_by_key(answers, episode.episode_id, by_call),
        now_ms,
    )
    if is_late(now_ms, episode.t0_next_ms):
        late = no_decision_outcome(
            NoDecisionReason.LATE, pack_ref=episode.pack_ref, symbol=episode.symbol
        )
        return Ended(late)
    advised = _advisor_stages(board, routing, states)
    if advised is not None:
        return advised
    risk_families = frozenset(
        FAMILY_OF[answer.provider] for answer in board.latest() if answer.role is Role.RISK
    )
    chain = _apart_from_risk(_chain(routing, Role.FINAL, states), risk_families)
    final = {Role.FINAL: board.seat(ROUND_FINAL, Role.FINAL, chain, hops=True)}
    waiting = _stage(board, ROUND_FINAL, final)
    if waiting is not None:
        return waiting
    return Ended(_drifted(_decide(board), episode, marks))


# --- the record -----------------------------------------------------------------------------------


def decision_record(
    episode: Episode,
    ended: Ended,
    *,
    at_utc_ns: int,
    mode: DecisionMode = DecisionMode.EARLY,
) -> DecisionRecord:
    """The DECISION record of an ended discussion (``DecisionRecord.of``).

    Raises:
        ValueError: the outcome is not of this episode's pack and symbol.
        pydantic.ValidationError: a field breaks a rule of the record.
    """
    outcome = ended.outcome
    if (outcome.pack_ref, outcome.symbol) != (episode.pack_ref, episode.symbol):
        raise ValueError("the outcome is not of this episode")
    return DecisionRecord.of(outcome, cycle_id=episode.cycle_id, at_utc_ns=at_utc_ns, mode=mode)
