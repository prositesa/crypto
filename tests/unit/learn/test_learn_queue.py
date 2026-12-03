"""LE10 r6b: the proposal queue policy (learn_queue; PLAN LE10 sources, 5.10 freeze/UNFREEZE/PIN).

Every expectation is derived from the source contracts, never from a run: the order is TIGHTEN
before LOOSEN, then received_ns, then the plateau score descending (absent last), then the
proposal_id; the disposition precedence is the QueueDisposition declaration order. Each control
runs the real ``review_queue`` or ``QueueEntry`` on a concrete input, and each has a named mutant
(lesson 81) that replaces one function of the module and turns its golden RED:
* LM30 an unreadable freeze read as OFF releases a LOOSEN; LM28 a TIGHTEN delayed under HOLD;
  LM10 the freeze ignored for the L4 ParamChange or the L7 SymbolChange alone;
* the dedupe, the pin, the veto and the one-step-per-parameter rule each removed;
* a first entry anchors its vector whatever its disposition. Dedupe and anchor mutants fail
  closed at the review's link check; disabling that check separately exposes the original
  release/link error. Both CODE-first and AI-first veto anchors are covered on every brain;
* a released AI entry consumes its parameter's step, so a later CODE entry must wait;
* the 7-day UNFREEZE boundary: exactly 7 days is not stale (the >= mutant is RED), 7 days plus
  1 ns is stale (the removed re-check is RED);
* each provenance guard deleted lets its own refusal row through (the guards are disjoint); the
  member half of the AI gate-number guard reading one prediction field alone is RED;
* the canonical order: direction, reception, plateau direction and absent-score place;
* a forged review: a second kept row of one vector and a duplicate naming another than the first
  row of its vector are each refused, and each link guard deleted lets its own row through.
Every AI row (the acceptance, each AI provenance refusal with its deletion mutant, every
disposition, the vetoed vector) runs on every brain: each brain_catalog.ProviderId (Gemini
through agy and its API, Codex, Claude, Grok, Copilot, Kimi, Vibe and the two APIs), with OLLAMA
twice, as the local Qwen and as Meta's Llama. None has an eligibility rule here, and a guard or a
disposition rule that singles out any one brain is RED on that brain's own row alone.

These tests run only in the Linux legs (NO-WINDOWS-TESTS-20261112).
"""

import ast
import inspect
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from itertools import permutations
from typing import Any, Final

import pytest
from pydantic import ValidationError

from tests.unit.learn.test_learn_static import DOMAIN, findings, learn_modules
from trader_domain import learn_queue
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_pack import RegimeBucket
from trader_domain.contract_family import ContractFamily
from trader_domain.learn_adapt import (
    ParamChange,
    ParamSpec,
    Proposer,
    SymbolChange,
    classify_change,
)
from trader_domain.learn_admission import AdmissionCandidate, AdmissionScope
from trader_domain.learn_queue import (
    EVIDENCE_RECHECK_NS,
    ProposalSource,
    QueueDirection,
    QueueDisposition,
    QueueEntry,
    QueueReview,
    QueueRow,
    review_queue,
)
from trader_domain.learn_vocab import Direction, FreezeMode

D = Decimal
Q = QueueDisposition
S = ProposalSource
DAY: Final = 86_400 * 10**9
NOW: Final = 400 * DAY
RECEIVED: Final = NOW - DAY
STALE: Final = NOW - EVIDENCE_RECHECK_NS - 1
FRESH: Final = NOW - DAY
"""Evidence that ended one day before now: younger than EVIDENCE_RECHECK_NS."""
PERP: Final = ContractFamily.CRYPTO_PERPETUAL
UP: Final = RegimeBucket.UP_NORMAL
RANGE: Final = RegimeBucket.RANGE_NORMAL
SCOPE: Final = AdmissionScope(lineage_id="lin-a", family=PERP, regime_bucket=UP)
OTHER: Final = AdmissionScope(lineage_id="lin-b", family=PERP, regime_bucket=UP)
PIN_B: Final = AdmissionScope(lineage_id="lin-b", family=None, regime_bucket=None)
TIGHT: Final = "1.1"
"""Raising entry.z_min (registered TIGHTEN when raised): a TIGHTEN."""
LOOSE: Final = "0.9"
SAME: Final = "1.0"


def pid(n: int) -> str:
    return f"prp_{n:026d}"


def rule(n: int) -> str:
    return f"rv_{n:026d}"


def spec(name: str) -> ParamSpec:
    return ParamSpec(
        name=name,
        lo=D(0),
        hi=D(2),
        grid_step=D("0.1"),
        default=D(1),
        direction_when_raised=Direction.TIGHTEN,
        frequency_proxy=True,
    )


SPECS: Final = (spec("entry.z_min"), spec("exit.z_max"))


def step(
    new: str,
    *,
    name: str = "entry.z_min",
    base: int = 1,
    before: Decimal | None = None,
    after: Decimal | None = None,
) -> ParamChange:
    """One step of parameter ``name`` of base rule version ``base`` from 1.0 to ``new``."""
    return ParamChange(
        rule_version_id=rule(base),
        new_rule_version_id=rule(base + 1000),
        new_version_label="v1.1",
        name=name,
        old=D(SAME),
        new=D(new),
        predicted_frequency_before=before,
        predicted_frequency_after=after,
    )


SYMBOL_DOWN: Final = SymbolChange(symbol="BTCUSDT", old=D(1), new=D("0.5"), until_ns=NOW + DAY)
"""An L7 throttle: a TIGHTEN."""
SYMBOL_UP: Final = SymbolChange(symbol="BTCUSDT", old=D("0.5"), new=D(1), until_ns=NOW + DAY)


def candidate(
    *changes: ParamChange | SymbolChange,
    scope: AdmissionScope,
    vector: int,
    pair: str | None,
    joint: tuple[Decimal | None, Decimal | None],
) -> AdmissionCandidate:
    return AdmissionCandidate(
        candidate_ref=f"cand-{vector}",
        scope=scope,
        changes=changes,
        lab_pair_ref=pair,
        pair_frequency_before=joint[0],
        pair_frequency_after=joint[1],
        vector_hash=f"{vector:064x}",
    )


CODE: Final = Proposer(
    kind="CODE", provider=None, model=None, cli_version=None, episode_ref=None, actor_ref="learner"
)
HUMAN: Final = Proposer(
    kind="HUMAN", provider=None, model=None, cli_version=None, episode_ref=None, actor_ref="owner"
)


# --- every brain: one provider and one model of it ----------------------------------------------


@dataclass(frozen=True)
class Brain:
    provider: ProviderId
    model: str


LOCAL_QWEN: Final = "qwen3.5:2b-q4_K_M"
"""The local Qwen, spelled as brain_ids documents a local ModelId."""
LOCAL_LLAMA: Final = "llama-local-model"
"""Meta's Llama beside Qwen (P8-CODEX-COPILOT-LLAMA-20261112); its file is not chosen yet, so the
ModelId is a printable-ASCII label, not a claim about a downloaded model."""
EVERY_PROVIDER_NAME: Final = frozenset(
    {
        "CLAUDE_CLI",
        "CODEX_CLI",
        "AGY_CLI",
        "GEMINI_API",
        "OLLAMA",
        "GROK_CLI",
        "COPILOT_CLI",
        "KIMI_CLI",
        "VIBE_CLI",
        "ANTHROPIC_API",
        "OPENAI_API",
    }
)
BRAINS: Final[tuple[Brain, ...]] = (
    *(Brain(p, f"{p.value}-observed-model") for p in ProviderId if p is not ProviderId.OLLAMA),
    Brain(ProviderId.OLLAMA, LOCAL_QWEN),
    Brain(ProviderId.OLLAMA, LOCAL_LLAMA),
)
GEMINI: Final = Brain(ProviderId.AGY_CLI, "agy_cli-observed-model")


def brain_id(brain: Brain) -> str:
    return f"{brain.provider.value}:{brain.model}"


def ai(brain: Brain, episode: str = "epi-1") -> Proposer:
    return Proposer(
        kind="AI",
        provider=brain.provider,
        model=brain.model,
        cli_version="1",
        episode_ref=episode,
        actor_ref="research-analyst",
    )


def entry(n: int, *changes: ParamChange | SymbolChange, **fields: Any) -> QueueEntry:
    """Entry n: by default a CODE THROTTLE LOOSEN of its own base rule version n, in SCOPE, with
    vector n, received a day before now, holding no evidence. ``fields`` name QueueEntry fields,
    plus ``scope``, ``vector``, ``pair`` and ``joint`` of its candidate."""
    proposer: Proposer = fields.pop("proposer", CODE)
    made = candidate(
        *(changes or (step(LOOSE, base=n),)),
        scope=fields.pop("scope", SCOPE),
        vector=fields.pop("vector", n),
        pair=fields.pop("pair", None),
        joint=fields.pop("joint", (None, None)),
    )
    values: dict[str, Any] = {
        "proposal_id": pid(n),
        "source": S.THROTTLE,
        "source_ref": proposer.episode_ref or f"src-{n}",
        "proposer": proposer,
        "candidate": made,
        "received_ns": RECEIVED,
        "plateau_score": None,
        "evidence_end_ns": None,
    }
    return QueueEntry(**(values | fields))


def review(*entries: QueueEntry, **controls: Any) -> QueueReview:
    values: dict[str, Any] = {
        "freeze": FreezeMode.OFF,
        "pins": (),
        "vetoed": (),
        "specs": SPECS,
        "now_ns": NOW,
        "after_unfreeze": False,
    }
    return review_queue(entries, **(values | controls))


def outcome(result: QueueReview) -> tuple[tuple[str, QueueDisposition], ...]:
    return tuple((row.entry.proposal_id, row.disposition) for row in result.rows)


def links(
    result: QueueReview,
) -> tuple[tuple[str, QueueDisposition, str | None, tuple[str, ...]], ...]:
    return tuple(
        (row.entry.proposal_id, row.disposition, row.duplicate_of, row.merged)
        for row in result.rows
    )


# --- vocabulary, no defaults -------------------------------------------------------------------


def test_the_five_plan_sources_and_the_total_precedence() -> None:
    assert tuple(x.value for x in ProposalSource) == (
        "THROTTLE",
        "WEEKLY_SCHEDULE",
        "LAB_RESULT",
        "KNOWLEDGE_CARD",
        "AI_RESEARCH_ANALYST",
    )
    assert tuple(x.value for x in QueueDisposition) == (
        "VETOED",
        "DUPLICATE",
        "PINNED",
        "WOULD_CHANGE",
        "RECHECK_EVIDENCE",
        "WAITS_FOR_PARAMETER",
        "RELEASE",
    )
    assert EVIDENCE_RECHECK_NS == 7 * 86_400 * 10**9


def test_no_entry_field_and_no_review_control_has_a_default() -> None:
    """No configuration default and no default provider: every input is the caller's."""
    assert all(field.is_required() for field in QueueEntry.model_fields.values())
    parameters = tuple(inspect.signature(review_queue).parameters.values())
    assert all(p.default is inspect.Parameter.empty for p in parameters)
    assert [p.name for p in parameters if p.kind is inspect.Parameter.KEYWORD_ONLY] == [
        "freeze",
        "pins",
        "vetoed",
        "specs",
        "now_ns",
        "after_unfreeze",
    ]


# --- provenance ----------------------------------------------------------------------------------


@pytest.mark.parametrize("source", [x for x in ProposalSource if x is not S.AI_RESEARCH_ANALYST])
def test_every_code_source_is_a_code_proposer(source: ProposalSource) -> None:
    score = D("0.7") if source is S.LAB_RESULT else None
    made = entry(1, source=source, plateau_score=score)
    assert (made.source, made.proposer.kind, made.plateau_score) == (source, "CODE", score)


@pytest.mark.parametrize("source", list(ProposalSource))
def test_a_person_is_never_a_queued_proposer(source: ProposalSource) -> None:
    """HUMAN acts through the learn.* verbs of PLAN section 13 (veto, pin, freeze ...)."""
    with pytest.raises(ValidationError, match=r"learn verbs"):
        entry(1, source=source, proposer=HUMAN)


GUARD_ROWS: Final[tuple[tuple[str, Callable[[], QueueEntry], str], ...]] = (
    ("_human_proposer", lambda: entry(1, proposer=HUMAN), r"learn verbs"),
    (
        "_analyst_by_code",
        lambda: entry(1, source=S.AI_RESEARCH_ANALYST, proposer=CODE),
        r"carries its AI proposer",
    ),
    ("_plateau_off_lab", lambda: entry(1, source=S.LAB_RESULT), r"plateau score"),
    (
        "_plateau_off_lab",
        lambda: entry(1, source=S.KNOWLEDGE_CARD, plateau_score=D("0.5")),
        r"plateau score",
    ),
)
"""The refusal rows without an AI proposer; every AI row is in AI_GUARD_ROWS, on every brain."""


@pytest.mark.parametrize(("name", "build", "match"), GUARD_ROWS)
def test_each_provenance_guard_refuses_its_own_row(
    monkeypatch: pytest.MonkeyPatch, name: str, build: Callable[[], QueueEntry], match: str
) -> None:
    """The guards are disjoint: deleting one lets exactly its own row through, so no other
    guard's refusal stands in for it (lesson 46)."""
    with pytest.raises(ValidationError, match=match):
        build()
    monkeypatch.setattr(learn_queue, name, lambda _: False)
    assert isinstance(build(), QueueEntry)


def member_before_only(brain: Brain) -> QueueEntry:
    """The brain's analyst entry whose one member carries predicted_frequency_before alone."""
    return entry(1, step(LOOSE, before=D(10)), source=S.AI_RESEARCH_ANALYST, proposer=ai(brain))


def member_after_only(brain: Brain) -> QueueEntry:
    """The brain's analyst entry whose one member carries predicted_frequency_after alone."""
    return entry(1, step(LOOSE, after=D(12)), source=S.AI_RESEARCH_ANALYST, proposer=ai(brain))


AI_GUARD_ROWS: Final[tuple[tuple[str, Callable[[Brain], QueueEntry], str], ...]] = (
    (
        "_ai_outside_analyst",
        lambda brain: entry(1, source=S.WEEKLY_SCHEDULE, proposer=ai(brain)),
        r"enters only as an AI_RESEARCH_ANALYST",
    ),
    (
        "_episode_unbound",
        lambda brain: entry(
            1, source=S.AI_RESEARCH_ANALYST, proposer=ai(brain), source_ref="epi-2"
        ),
        r"proposer's episode",
    ),
    (
        "_ai_gate_number",
        lambda brain: entry(
            1,
            step(LOOSE, before=D(10), after=D(12)),
            source=S.AI_RESEARCH_ANALYST,
            proposer=ai(brain),
        ),
        r"no number the gate reads",
    ),
    ("_ai_gate_number", member_before_only, r"no number the gate reads"),
    ("_ai_gate_number", member_after_only, r"no number the gate reads"),
    (
        "_ai_gate_number",
        lambda brain: entry(
            1,
            step(LOOSE),
            step(LOOSE, name="exit.z_max"),
            source=S.AI_RESEARCH_ANALYST,
            proposer=ai(brain),
            pair="lab-pair-1",
            joint=(D(10), D(12)),
        ),
        r"no number the gate reads",
    ),
    (
        "_plateau_off_lab",
        lambda brain: entry(
            1, source=S.AI_RESEARCH_ANALYST, proposer=ai(brain), plateau_score=D("0.5")
        ),
        r"plateau score",
    ),
)
"""Each AI refusal row as a function of the brain that proposes it (the guards stay disjoint:
the episode, the gate numbers and the plateau score are each the only fault of their row)."""
AI_GUARD_IDS: Final = (
    "outside_analyst",
    "episode_unbound",
    "gate_number_member",
    "gate_number_member_before_only",
    "gate_number_member_after_only",
    "gate_number_joint",
    "plateau_off_lab",
)


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
@pytest.mark.parametrize(("name", "build", "match"), AI_GUARD_ROWS, ids=AI_GUARD_IDS)
def test_each_ai_provenance_guard_refuses_every_brain(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    build: Callable[[Brain], QueueEntry],
    match: str,
    brain: Brain,
) -> None:
    """Every AI refusal row on every brain, each with its deletion mutant (lesson 46)."""
    with pytest.raises(ValidationError, match=match):
        build(brain)
    monkeypatch.setattr(learn_queue, name, lambda _: False)
    made = build(brain)
    assert (made.proposer.provider, made.proposer.model) == (brain.provider, brain.model)


def _exempting(name: str, exempt: Brain) -> Callable[[QueueEntry], bool]:
    """Mutant: guard ``name`` exempts one brain (a "trusted provider" or "trusted local model"
    exception). It keeps the original guard for every other brain."""
    original: Callable[[QueueEntry], bool] = getattr(learn_queue, name)

    def mutant(made: QueueEntry) -> bool:
        proposer = made.proposer
        if proposer.provider is exempt.provider and proposer.model == exempt.model:
            return False
        return original(made)

    return mutant


@pytest.mark.parametrize("exempt", BRAINS, ids=brain_id)
@pytest.mark.parametrize(("name", "build", "match"), AI_GUARD_ROWS, ids=AI_GUARD_IDS)
def test_a_guard_exempting_one_brain_is_red_on_that_brains_row_alone(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    build: Callable[[Brain], QueueEntry],
    match: str,
    exempt: Brain,
) -> None:
    """A provider-conditional mutant (OLLAMA's Llama alone, Codex alone, ...) lets only the
    exempt brain's row through, so only a row per brain turns it RED."""
    monkeypatch.setattr(learn_queue, name, _exempting(name, exempt))
    made = build(exempt)
    assert (made.proposer.provider, made.proposer.model) == (exempt.provider, exempt.model)
    others = tuple(brain for brain in BRAINS if brain != exempt)
    assert len(others) == len(BRAINS) - 1
    for brain in others:
        with pytest.raises(ValidationError, match=match):
            build(brain)


def _gate_number_reading_only(field: str) -> Callable[[QueueEntry], bool]:
    """Mutant (lesson 46): the member half of ``_ai_gate_number`` reads one prediction field
    alone; the joint half stays whole."""

    def mutant(made: QueueEntry) -> bool:
        if made.proposer.kind != "AI":
            return False
        candidate = made.candidate
        members = any(
            isinstance(change, ParamChange) and getattr(change, field) is not None
            for change in candidate.changes
        )
        joint = (
            candidate.pair_frequency_before is not None
            or candidate.pair_frequency_after is not None
        )
        return members or joint

    return mutant


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
@pytest.mark.parametrize(
    ("field", "refused", "admitted"),
    [
        ("predicted_frequency_before", member_before_only, member_after_only),
        ("predicted_frequency_after", member_after_only, member_before_only),
    ],
    ids=["reads_before_alone", "reads_after_alone"],
)
def test_the_gate_number_guard_reading_one_member_field_alone_is_red(
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    refused: Callable[[Brain], QueueEntry],
    admitted: Callable[[Brain], QueueEntry],
    brain: Brain,
) -> None:
    """Either prediction alone is a number the gate reads (ParamChange ties no field to the
    other): a guard reading one field still refuses that field's row and lets the other in."""
    for build in (refused, admitted):
        with pytest.raises(ValidationError, match=r"no number the gate reads"):
            build(brain)
    monkeypatch.setattr(learn_queue, "_ai_gate_number", _gate_number_reading_only(field))
    with pytest.raises(ValidationError, match=r"no number the gate reads"):
        refused(brain)
    made = admitted(brain)
    assert (made.proposer.provider, made.proposer.model) == (brain.provider, brain.model)


# --- every brain proposes alike, and only as the research analyst --------------------------------


def test_every_brain_is_covered_by_the_fixtures() -> None:
    assert {provider.name for provider in ProviderId} == EVERY_PROVIDER_NAME
    assert {brain.provider for brain in BRAINS} == set(ProviderId)
    assert len(BRAINS) == len(EVERY_PROVIDER_NAME) + 1
    assert [b.model for b in BRAINS if b.provider is ProviderId.OLLAMA] == [LOCAL_QWEN, LOCAL_LLAMA]
    assert {ProviderId.AGY_CLI, ProviderId.GEMINI_API, ProviderId.CODEX_CLI} <= {
        brain.provider for brain in BRAINS
    }


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
def test_any_brain_proposes_as_the_research_analyst_alone(brain: Brain) -> None:
    """No provider eligibility rule (Phase 9 owns it, PLAN 3.2 N7): every brain's proposal is
    released alike, and none enters under a code source."""
    made = entry(1, source=S.AI_RESEARCH_ANALYST, proposer=ai(brain))
    result = review(made)
    assert outcome(result) == ((pid(1), Q.RELEASE),)
    assert (result.rows[0].entry.proposer.provider, result.rows[0].entry.proposer.model) == (
        brain.provider,
        brain.model,
    )
    for source in ProposalSource:
        if source is not S.AI_RESEARCH_ANALYST:
            with pytest.raises(ValidationError, match=r"enters only as"):
                entry(1, source=source, proposer=ai(brain))


def test_one_review_of_every_brain_ranks_them_by_id_alone() -> None:
    made = tuple(
        entry(n, source=S.AI_RESEARCH_ANALYST, proposer=ai(brain, f"epi-{n}"))
        for n, brain in enumerate(BRAINS, 1)
    )
    result = review(*reversed(made))
    assert outcome(result) == tuple((pid(n), Q.RELEASE) for n in range(1, len(BRAINS) + 1))


# --- every brain faces every disposition (LE10: "they face the same code evidence") --------------


def analyst(brain: Brain, n: int, change: ParamChange, **fields: Any) -> QueueEntry:
    """Entry n as the brain's research analyst proposes it (its episode is the source_ref)."""
    return entry(n, change, source=S.AI_RESEARCH_ANALYST, proposer=ai(brain), **fields)


@dataclass(frozen=True)
class DispositionCase:
    """One disposition an AI entry faces: ``run`` is one review of the brain's analyst entry,
    ``healthy`` its outcome. ``rule`` is the learn_queue function that decides it; the mutant
    makes that rule answer ``verdict`` for one chosen brain's entries alone (the entry is the
    rule's argument ``at``), and ``mutated`` is then the chosen brain's outcome."""

    name: str
    rule: str
    at: int
    verdict: bool
    run: Callable[[Brain], QueueReview]
    healthy: tuple[tuple[str, QueueDisposition], ...]
    mutated: tuple[tuple[str, QueueDisposition], ...]


def case_id(case: DispositionCase) -> str:
    return case.name


def _loosen_under(mode: FreezeMode | None) -> Callable[[Brain], QueueReview]:
    return lambda brain: review(analyst(brain, 1, step(LOOSE)), freeze=mode)


HOLDING_MODES: Final[tuple[tuple[str, FreezeMode | None], ...]] = (
    ("hold", FreezeMode.HOLD),
    ("full", FreezeMode.FULL),
    ("revert_to_baseline", FreezeMode.REVERT_TO_BASELINE),
    ("unreadable", None),
)
"""Every freeze state that holds a LOOSEN (5.10; None: unreadable, read as FULL)."""


DISPOSITION_CASES: Final[tuple[DispositionCase, ...]] = (
    *(
        DispositionCase(
            name=f"loosen_held_under_{label}",
            rule="_freeze_holds",
            at=2,
            verdict=False,
            run=_loosen_under(mode),
            healthy=((pid(1), Q.WOULD_CHANGE),),
            mutated=((pid(1), Q.RELEASE),),
        )
        for label, mode in HOLDING_MODES
    ),
    DispositionCase(
        name="tighten_released_under_hold",
        rule="_freeze_holds",
        at=2,
        verdict=True,
        run=lambda brain: review(analyst(brain, 1, step(TIGHT)), freeze=FreezeMode.HOLD),
        healthy=((pid(1), Q.RELEASE),),
        mutated=((pid(1), Q.WOULD_CHANGE),),
    ),
    DispositionCase(
        name="pinned",
        rule="_pinned",
        at=0,
        verdict=False,
        run=lambda brain: review(analyst(brain, 1, step(LOOSE)), pins=(SCOPE,)),
        healthy=((pid(1), Q.PINNED),),
        mutated=((pid(1), Q.RELEASE),),
    ),
    DispositionCase(
        name="vetoed",
        rule="_vetoed",
        at=0,
        verdict=False,
        run=lambda brain: review(analyst(brain, 1, step(LOOSE)), vetoed=(pid(1),)),
        healthy=((pid(1), Q.VETOED),),
        mutated=((pid(1), Q.RELEASE),),
    ),
    DispositionCase(
        name="stale_after_unfreeze",
        rule="_stale",
        at=0,
        verdict=False,
        run=lambda brain: review(
            analyst(brain, 1, step(LOOSE), evidence_end_ns=STALE), after_unfreeze=True
        ),
        healthy=((pid(1), Q.RECHECK_EVIDENCE),),
        mutated=((pid(1), Q.RELEASE),),
    ),
    DispositionCase(
        name="waits_after_a_released_code_step",
        rule="_waits",
        at=0,
        verdict=False,
        run=lambda brain: review(
            entry(1, step(LOOSE, base=1)), analyst(brain, 2, step(LOOSE, base=1))
        ),
        healthy=((pid(1), Q.RELEASE), (pid(2), Q.WAITS_FOR_PARAMETER)),
        mutated=((pid(1), Q.RELEASE), (pid(2), Q.RELEASE)),
    ),
)
"""The freeze table (HOLD, FULL, REVERT_TO_BASELINE, unreadable: an AI LOOSEN held; HOLD: an AI
TIGHTEN released at once, G1/LM28), the pin, the veto of its own proposal_id, the UNFREEZE
re-check and one step per parameter after a released CODE step of the same (rule_version_id,
name). The analyst entry is the last row of each outcome."""


def test_the_disposition_cases_cover_every_rule_and_read_the_entry_argument() -> None:
    """The census: every disposition rule, each disposition a lone entry can get, and each
    mutant wraps the argument that is the entry (by its name in the real signature)."""
    assert {case.rule for case in DISPOSITION_CASES} == {
        "_freeze_holds",
        "_pinned",
        "_vetoed",
        "_stale",
        "_waits",
    }
    assert {case.healthy[-1][1] for case in DISPOSITION_CASES} == set(QueueDisposition) - {
        Q.DUPLICATE
    }
    assert [case.name for case in DISPOSITION_CASES if case.healthy[-1][1] is Q.WOULD_CHANGE] == [
        "loosen_held_under_hold",
        "loosen_held_under_full",
        "loosen_held_under_revert_to_baseline",
        "loosen_held_under_unreadable",
    ]
    held: set[FreezeMode | None] = {mode for _, mode in HOLDING_MODES}
    assert held == (set(FreezeMode) - {FreezeMode.OFF}) | {None}
    for case in DISPOSITION_CASES:
        names = list(inspect.signature(getattr(learn_queue, case.rule)).parameters)
        assert names[case.at] in {"entry", "_entry"}, case.name
        assert case.mutated != case.healthy, case.name


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
@pytest.mark.parametrize("case", DISPOSITION_CASES, ids=case_id)
def test_every_brain_faces_every_disposition(case: DispositionCase, brain: Brain) -> None:
    """The per-brain disposition golden: the brain's analyst entry gets exactly the code
    entry's disposition (an AI DUPLICATE: the vetoed-vector rows)."""
    result = case.run(brain)
    assert outcome(result) == case.healthy
    proposer = result.rows[-1].entry.proposer
    assert (proposer.kind, proposer.provider, proposer.model) == ("AI", brain.provider, brain.model)
    assert result.rows[-1].entry.source is S.AI_RESEARCH_ANALYST


def _ruling(case: DispositionCase, chosen: Brain) -> Callable[..., bool]:
    """Mutant: rule ``case.rule`` answers ``case.verdict`` for the chosen brain's entries alone
    (False: a "trusted provider" or "trusted local model" exemption from the freeze, the pin, the
    veto, the re-check or the step limit; True: that brain's TIGHTEN delayed under HOLD). It
    keeps the original rule for every other entry, in the style of ``_exempting``."""
    original: Callable[..., bool] = getattr(learn_queue, case.rule)

    def mutant(*args: object) -> bool:
        made = args[case.at]
        if not isinstance(made, QueueEntry):
            raise TypeError(f"{case.rule} reads its entry at argument {case.at}")
        proposer = made.proposer
        if proposer.provider is chosen.provider and proposer.model == chosen.model:
            return case.verdict
        return original(*args)

    return mutant


@pytest.mark.parametrize("chosen", BRAINS, ids=brain_id)
@pytest.mark.parametrize("case", DISPOSITION_CASES, ids=case_id)
def test_a_disposition_rule_singling_out_one_brain_is_red_on_that_brains_row_alone(
    monkeypatch: pytest.MonkeyPatch, case: DispositionCase, chosen: Brain
) -> None:
    """A provider-conditional mutant of each disposition rule (OLLAMA's Llama alone, Codex
    alone, Gemini's API alone, ...) changes the chosen brain's row and no other brain's."""
    assert outcome(case.run(chosen)) == case.healthy
    monkeypatch.setattr(learn_queue, case.rule, _ruling(case, chosen))
    assert outcome(case.run(chosen)) == case.mutated
    others = tuple(brain for brain in BRAINS if brain != chosen)
    assert len(others) == len(BRAINS) - 1
    for brain in others:
        assert outcome(case.run(brain)) == case.healthy


# --- G1 direction --------------------------------------------------------------------------------


DIRECTION_ROWS: Final[tuple[tuple[str, tuple[ParamChange | SymbolChange, ...], Direction], ...]] = (
    ("tighten", (step(TIGHT),), Direction.TIGHTEN),
    ("loosen", (step(LOOSE),), Direction.LOOSEN),
    ("neutral_counts_as_loosen", (step(SAME),), Direction.LOOSEN),
    ("pair_both_tighten", (step(TIGHT), step(TIGHT, name="exit.z_max")), Direction.TIGHTEN),
    ("mixed_counts_as_loosen", (step(TIGHT), step(LOOSE, name="exit.z_max")), Direction.LOOSEN),
    ("unregistered_counts_as_loosen", (step(TIGHT, name="other.k"),), Direction.LOOSEN),
    ("symbol_throttle", (SYMBOL_DOWN,), Direction.TIGHTEN),
    ("symbol_release", (SYMBOL_UP,), Direction.LOOSEN),
    ("param_and_symbol_tighten", (step(TIGHT), SYMBOL_DOWN), Direction.TIGHTEN),
)


@pytest.mark.parametrize(("name", "changes", "expected"), DIRECTION_ROWS)
def test_an_entry_is_a_tighten_only_when_every_member_is(
    name: str, changes: tuple[ParamChange | SymbolChange, ...], expected: Direction
) -> None:
    assert name
    assert review(entry(1, *changes)).rows[0].direction is expected


def _any_member_tightens(made: QueueEntry, specs: tuple[ParamSpec, ...]) -> Direction:
    """Mutant: MIXED counted as TIGHTEN (any member instead of every member)."""
    members = tuple(classify_change(x, specs) for x in made.candidate.changes)
    return Direction.TIGHTEN if Direction.TIGHTEN in members else Direction.LOOSEN


def test_mixed_counted_as_tighten_is_red(monkeypatch: pytest.MonkeyPatch) -> None:
    mixed = entry(1, step(TIGHT), step(LOOSE, name="exit.z_max"))
    assert review(mixed).rows[0].direction is Direction.LOOSEN
    monkeypatch.setattr(learn_queue, "_direction", _any_member_tightens)
    assert review(mixed).rows[0].direction is Direction.TIGHTEN


# --- canonical order -----------------------------------------------------------------------------


def order_entries() -> tuple[QueueEntry, ...]:
    return (
        entry(1, step(LOOSE, base=1)),
        entry(2, step(TIGHT, base=2), received_ns=RECEIVED + 10),
        entry(3, step(LOOSE, base=3), source=S.LAB_RESULT, plateau_score=D("0.5")),
        entry(4, step(LOOSE, base=4), source=S.LAB_RESULT, plateau_score=D("0.8")),
        entry(5, step(LOOSE, base=5), source=S.KNOWLEDGE_CARD, received_ns=RECEIVED - 10),
        entry(6, step(TIGHT, base=6), source=S.WEEKLY_SCHEDULE, received_ns=RECEIVED + 10),
        entry(7, step(LOOSE, base=7), source=S.AI_RESEARCH_ANALYST, proposer=ai(GEMINI)),
    )


ORDER_GOLDEN: Final = (2, 6, 5, 4, 3, 1, 7)
"""TIGHTEN 2 and 6 first (same reception: by id), then LOOSEN 5 (received first), then at one
reception the plateau scores 0.8 (4) and 0.5 (3), then the absent scores by id (1, 7)."""


def test_the_canonical_order_golden() -> None:
    result = review(*order_entries())
    assert outcome(result) == tuple((pid(n), Q.RELEASE) for n in ORDER_GOLDEN)


_RANK: Final = learn_queue._rank


def _rank_without_direction(made: QueueEntry, direction: QueueDirection) -> tuple[object, ...]:
    return _RANK(made, direction)[1:]


def _rank_without_reception(made: QueueEntry, direction: QueueDirection) -> tuple[object, ...]:
    key = _RANK(made, direction)
    return (key[0], key[2], key[3], key[4])


def _plateau_ascending(made: QueueEntry, direction: QueueDirection) -> tuple[object, ...]:
    key = _RANK(made, direction)
    return (key[0], key[1], key[2], -key[3], key[4])


def _absent_plateau_first(made: QueueEntry, direction: QueueDirection) -> tuple[object, ...]:
    key = _RANK(made, direction)
    return (key[0], key[1], -key[2], key[3], key[4])


@pytest.mark.parametrize(
    ("mutant", "mutated"),
    [
        (_rank_without_direction, (5, 4, 3, 1, 7, 2, 6)),
        (_rank_without_reception, (2, 6, 4, 3, 1, 5, 7)),
        (_plateau_ascending, (2, 6, 5, 3, 4, 1, 7)),
        (_absent_plateau_first, (2, 6, 5, 1, 7, 4, 3)),
    ],
)
def test_each_order_mutant_turns_the_golden_red(
    monkeypatch: pytest.MonkeyPatch,
    mutant: Callable[[QueueEntry, QueueDirection], tuple[object, ...]],
    mutated: tuple[int, ...],
) -> None:
    monkeypatch.setattr(learn_queue, "_rank", mutant)
    order = tuple(row.entry.proposal_id for row in review(*order_entries()).rows)
    assert order == tuple(pid(n) for n in mutated)
    assert mutated != ORDER_GOLDEN


def permutation_entries() -> tuple[QueueEntry, ...]:
    return (
        entry(1, step(LOOSE, base=1), vector=40),
        entry(2, step(LOOSE, base=2), vector=40),
        entry(3, step(LOOSE, base=3)),
        entry(5, step(LOOSE, base=1)),
        entry(6, step(TIGHT, base=6), received_ns=RECEIVED + 1),
    )


PERMUTATION_GOLDEN: Final = (
    (pid(6), Q.RELEASE, None, ()),
    (pid(1), Q.RELEASE, None, (pid(2),)),
    (pid(2), Q.DUPLICATE, pid(1), ()),
    (pid(3), Q.VETOED, None, ()),
    (pid(5), Q.WAITS_FOR_PARAMETER, None, ()),
)


def test_no_input_permutation_changes_the_review_bytes() -> None:
    made = permutation_entries()
    base = review(*made, vetoed=(pid(3),))
    assert links(base) == PERMUTATION_GOLDEN
    expected = base.canonical_bytes()
    for order in permutations(made):
        assert review(*order, vetoed=(pid(3),)).canonical_bytes() == expected


def test_an_identical_replay_is_one_entry_and_a_changed_one_is_refused() -> None:
    made = permutation_entries()
    assert review(made[0], *made, made[3]).canonical_bytes() == review(*made).canonical_bytes()
    changed = entry(1, step(LOOSE, base=9), vector=40)
    with pytest.raises(ValueError, match=r"two different entries"):
        review(*made, changed)


# --- dispositions and their precedence -----------------------------------------------------------


def test_every_disposition_golden_after_an_unfreeze() -> None:
    made = (
        entry(1, step(LOOSE, base=1)),
        entry(2, step(LOOSE, base=2), vector=70, received_ns=RECEIVED - DAY),
        entry(3, step(LOOSE, base=3), vector=70),
        entry(4, step(LOOSE, base=4), scope=OTHER),
        entry(5, step(LOOSE, base=5), evidence_end_ns=STALE),
        entry(6, step(LOOSE, base=2)),
        entry(7, step(TIGHT, base=7)),
    )
    result = review(*made, vetoed=(pid(1),), pins=(PIN_B,), after_unfreeze=True)
    assert links(result) == (
        (pid(7), Q.RELEASE, None, ()),
        (pid(2), Q.RELEASE, None, (pid(3),)),
        (pid(1), Q.VETOED, None, ()),
        (pid(3), Q.DUPLICATE, pid(2), ()),
        (pid(4), Q.PINNED, None, ()),
        (pid(5), Q.RECHECK_EVIDENCE, None, ()),
        (pid(6), Q.WAITS_FOR_PARAMETER, None, ()),
    )
    assert result.released() == (made[6], made[1])
    assert (result.now_ns, result.freeze, result.after_unfreeze) == (NOW, FreezeMode.OFF, True)


def _held_everywhere(n: int = 1) -> QueueEntry:
    """Pinned (lin-b), held by FULL and stale after an UNFREEZE all at once."""
    return entry(n, step(LOOSE, base=n), scope=OTHER, evidence_end_ns=STALE)


PRECEDENCE_ROWS: Final[tuple[tuple[str, Callable[[], QueueReview], tuple[Any, ...]], ...]] = (
    (
        "veto_first",
        lambda: review(
            _held_everywhere(),
            vetoed=(pid(1),),
            pins=(PIN_B,),
            freeze=FreezeMode.FULL,
            after_unfreeze=True,
        ),
        ((pid(1), Q.VETOED, None, ()),),
    ),
    (
        "pin_before_freeze",
        lambda: review(
            _held_everywhere(), pins=(PIN_B,), freeze=FreezeMode.FULL, after_unfreeze=True
        ),
        ((pid(1), Q.PINNED, None, ()),),
    ),
    (
        "freeze_before_recheck",
        lambda: review(_held_everywhere(), freeze=FreezeMode.FULL, after_unfreeze=True),
        ((pid(1), Q.WOULD_CHANGE, None, ()),),
    ),
    (
        "unreadable_freeze_still_first_after_unfreeze",
        lambda: review(_held_everywhere(), freeze=None, after_unfreeze=True),
        ((pid(1), Q.WOULD_CHANGE, None, ()),),
    ),
    (
        "recheck_before_wait",
        lambda: review(
            entry(1, step(LOOSE, base=1)),
            entry(2, step(LOOSE, base=1), evidence_end_ns=STALE),
            after_unfreeze=True,
        ),
        ((pid(1), Q.RELEASE, None, ()), (pid(2), Q.RECHECK_EVIDENCE, None, ())),
    ),
    (
        "duplicate_before_pin",
        lambda: review(
            entry(1, step(LOOSE, base=1), vector=80),
            entry(2, step(LOOSE, base=2), vector=80, scope=OTHER),
            pins=(PIN_B,),
        ),
        ((pid(1), Q.RELEASE, None, (pid(2),)), (pid(2), Q.DUPLICATE, pid(1), ())),
    ),
    (
        "a_vetoed_first_entry_anchors_its_vector",
        lambda: review(
            entry(1, step(LOOSE, base=1), vector=81),
            entry(2, step(LOOSE, base=2), vector=81),
            vetoed=(pid(1),),
        ),
        ((pid(1), Q.VETOED, None, (pid(2),)), (pid(2), Q.DUPLICATE, pid(1), ())),
    ),
    (
        "a_stale_first_entry_anchors_its_vector",
        lambda: review(
            entry(1, step(LOOSE, base=1), vector=85, evidence_end_ns=STALE),
            entry(2, step(LOOSE, base=2), vector=85, evidence_end_ns=FRESH),
            after_unfreeze=True,
        ),
        ((pid(1), Q.RECHECK_EVIDENCE, None, (pid(2),)), (pid(2), Q.DUPLICATE, pid(1), ())),
    ),
    (
        "veto_before_duplicate_and_names_one_proposal",
        lambda: review(
            entry(1, step(LOOSE, base=1), vector=83),
            entry(2, step(LOOSE, base=2), vector=83),
            entry(3, step(LOOSE, base=3), vector=83),
            vetoed=(pid(2),),
        ),
        (
            (pid(1), Q.RELEASE, None, (pid(3),)),
            (pid(2), Q.VETOED, None, ()),
            (pid(3), Q.DUPLICATE, pid(1), ()),
        ),
    ),
    (
        "kept_entry_carries_the_decision",
        lambda: review(
            entry(1, step(LOOSE, base=1), vector=82, scope=OTHER),
            entry(2, step(LOOSE, base=2), vector=82),
            pins=(PIN_B,),
        ),
        ((pid(1), Q.PINNED, None, (pid(2),)), (pid(2), Q.DUPLICATE, pid(1), ())),
    ),
)


@pytest.mark.parametrize(("name", "run", "expected"), PRECEDENCE_ROWS)
def test_the_first_applicable_disposition_decides(
    name: str, run: Callable[[], QueueReview], expected: tuple[Any, ...]
) -> None:
    assert name
    assert links(run()) == expected


# --- the 5.10 freeze table and LM10 / LM28 / LM30 -----------------------------------------------


def freeze_entries() -> tuple[QueueEntry, ...]:
    """pid 1: an L4 TIGHTEN, pid 2: an L4 LOOSEN, pid 3: an L7 symbol throttle (TIGHTEN)."""
    return (entry(1, step(TIGHT, base=1)), entry(2, step(LOOSE, base=2)), entry(3, SYMBOL_DOWN))


@pytest.mark.parametrize(
    ("mode", "tighten", "loosen"),
    [
        (FreezeMode.OFF, Q.RELEASE, Q.RELEASE),
        (FreezeMode.HOLD, Q.RELEASE, Q.WOULD_CHANGE),
        (FreezeMode.FULL, Q.WOULD_CHANGE, Q.WOULD_CHANGE),
        (FreezeMode.REVERT_TO_BASELINE, Q.WOULD_CHANGE, Q.WOULD_CHANGE),
        (None, Q.WOULD_CHANGE, Q.WOULD_CHANGE),
    ],
)
def test_the_freeze_table(
    mode: FreezeMode | None, tighten: QueueDisposition, loosen: QueueDisposition
) -> None:
    result = review(*freeze_entries(), freeze=mode)
    assert outcome(result) == ((pid(1), tighten), (pid(3), tighten), (pid(2), loosen))
    assert result.freeze is mode


def _unreadable_read_as_off(mode: FreezeMode | None) -> FreezeMode:
    """Mutant LM30: an unreadable freeze state treated as OFF."""
    return FreezeMode.OFF if mode is None else mode


def test_lm30_an_unreadable_freeze_read_as_off_is_red(monkeypatch: pytest.MonkeyPatch) -> None:
    loosen = entry(1, step(LOOSE))
    assert outcome(review(loosen, freeze=None)) == ((pid(1), Q.WOULD_CHANGE),)
    monkeypatch.setattr(learn_queue, "_applied_freeze", _unreadable_read_as_off)
    assert outcome(review(loosen, freeze=None)) == ((pid(1), Q.RELEASE),)


def _tighten_held_under_hold(
    mode: FreezeMode, _direction: QueueDirection, _made: QueueEntry
) -> bool:
    """Mutant LM28: a TIGHTEN delayed under HOLD (every non-OFF mode holds everything)."""
    return mode is not FreezeMode.OFF


def test_lm28_a_tighten_delayed_under_hold_is_red(monkeypatch: pytest.MonkeyPatch) -> None:
    tighten = entry(1, step(TIGHT))
    assert outcome(review(tighten, freeze=FreezeMode.HOLD)) == ((pid(1), Q.RELEASE),)
    monkeypatch.setattr(learn_queue, "_freeze_holds", _tighten_held_under_hold)
    assert outcome(review(tighten, freeze=FreezeMode.HOLD)) == ((pid(1), Q.WOULD_CHANGE),)


_FREEZE_HOLDS: Final = learn_queue._freeze_holds


def _freeze_ignored_for(kind: str) -> Callable[[FreezeMode, QueueDirection, QueueEntry], bool]:
    """Mutant LM10: the freeze ignored for one layer (PARAM: L4, SYMBOL: L7)."""

    def mutant(mode: FreezeMode, direction: QueueDirection, made: QueueEntry) -> bool:
        if any(change.kind == kind for change in made.candidate.changes):
            return False
        return _FREEZE_HOLDS(mode, direction, made)

    return mutant


@pytest.mark.parametrize("mode", [FreezeMode.FULL, FreezeMode.REVERT_TO_BASELINE, None])
@pytest.mark.parametrize(
    ("kind", "mutated"),
    [
        ("PARAM", (Q.RELEASE, Q.WOULD_CHANGE, Q.RELEASE)),
        ("SYMBOL", (Q.WOULD_CHANGE, Q.RELEASE, Q.WOULD_CHANGE)),
    ],
)
def test_lm10_the_freeze_ignored_for_one_layer_is_red(
    monkeypatch: pytest.MonkeyPatch,
    mode: FreezeMode | None,
    kind: str,
    mutated: tuple[QueueDisposition, ...],
) -> None:
    """Rows in canonical order: pid 1 (L4 TIGHTEN), pid 3 (L7 TIGHTEN), pid 2 (L4 LOOSEN)."""
    healthy = review(*freeze_entries(), freeze=mode)
    assert tuple(row.disposition for row in healthy.rows) == (Q.WOULD_CHANGE,) * 3
    monkeypatch.setattr(learn_queue, "_freeze_holds", _freeze_ignored_for(kind))
    result = review(*freeze_entries(), freeze=mode)
    assert tuple(row.disposition for row in result.rows) == mutated


# --- pin, veto, dedupe, one step per parameter ---------------------------------------------------


@pytest.mark.parametrize(
    ("pins", "expected"),
    [
        ((), Q.RELEASE),
        ((SCOPE,), Q.PINNED),
        ((AdmissionScope(lineage_id="lin-a", family=None, regime_bucket=None),), Q.PINNED),
        ((AdmissionScope(lineage_id="lin-a", family=None, regime_bucket=UP),), Q.PINNED),
        ((AdmissionScope(lineage_id="lin-a", family=PERP, regime_bucket=RANGE),), Q.RELEASE),
        ((PIN_B,), Q.RELEASE),
        ((PIN_B, SCOPE), Q.PINNED),
    ],
)
def test_a_pin_holds_every_overlapping_change_a_tighten_included(
    pins: tuple[AdmissionScope, ...], expected: QueueDisposition
) -> None:
    result = review(entry(1, step(TIGHT, base=1)), entry(2, step(LOOSE, base=2)), pins=pins)
    assert outcome(result) == ((pid(1), expected), (pid(2), expected))


def test_the_pin_removed_is_red(monkeypatch: pytest.MonkeyPatch) -> None:
    made = entry(1, step(TIGHT))
    assert outcome(review(made, pins=(SCOPE,))) == ((pid(1), Q.PINNED),)
    monkeypatch.setattr(learn_queue, "_pinned", lambda *_: False)
    assert outcome(review(made, pins=(SCOPE,))) == ((pid(1), Q.RELEASE),)


def test_a_veto_names_one_queued_proposal_and_its_removal_is_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    made = (entry(1), entry(2))
    assert outcome(review(*made, vetoed=(pid(1),))) == ((pid(1), Q.VETOED), (pid(2), Q.RELEASE))
    assert outcome(review(*made, vetoed=(pid(9),))) == ((pid(1), Q.RELEASE), (pid(2), Q.RELEASE))
    monkeypatch.setattr(learn_queue, "_vetoed", lambda *_: False)
    assert outcome(review(*made, vetoed=(pid(1),))) == ((pid(1), Q.RELEASE), (pid(2), Q.RELEASE))


def test_the_dedupe_removed_is_red(monkeypatch: pytest.MonkeyPatch) -> None:
    made = (entry(1, vector=60), entry(2, vector=60), entry(3, vector=60))
    assert links(review(*reversed(made))) == (
        (pid(1), Q.RELEASE, None, (pid(2), pid(3))),
        (pid(2), Q.DUPLICATE, pid(1), ()),
        (pid(3), Q.DUPLICATE, pid(1), ()),
    )
    monkeypatch.setattr(learn_queue, "_duplicate_of", lambda *_: None)
    with pytest.raises(ValidationError, match=r"only a vetoed entry follows"):
        review(*made)
    monkeypatch.setattr(learn_queue, "_second_kept", lambda _: False)
    result = review(*made)
    assert outcome(result) == tuple((pid(n), Q.RELEASE) for n in (1, 2, 3))
    assert result.released() == made


def vetoed_vector(brain: Brain) -> tuple[QueueEntry, QueueEntry]:
    """pid 1: a code proposal of vector 84; pid 2: the brain's research analyst proposes the
    same vector again under a new proposal_id, received one nanosecond later."""
    return (
        entry(1, step(LOOSE, base=1), vector=84),
        entry(
            2,
            step(LOOSE, base=1),
            vector=84,
            source=S.AI_RESEARCH_ANALYST,
            proposer=ai(brain, "epi-2"),
            received_ns=RECEIVED + 1,
        ),
    )


def _vetoed_skipped_as_anchor(
    kept: dict[str, str], made: QueueEntry, disposition: QueueDisposition
) -> None:
    """Mutant (the r5c review finding): a VETOED entry anchors no dedupe."""
    if disposition is not Q.VETOED:
        kept.setdefault(made.candidate.vector_hash, made.proposal_id)


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
def test_a_vetoed_vector_is_never_released_through_its_duplicate(
    monkeypatch: pytest.MonkeyPatch, brain: Brain
) -> None:
    """The portal shows kept pid 1 with its merged duplicate pid 2; a person vetoes pid 1
    (learn.veto). The next review releases neither: pid 2 stays pid 1's DUPLICATE."""
    made = vetoed_vector(brain)
    assert links(review(*made)) == (
        (pid(1), Q.RELEASE, None, (pid(2),)),
        (pid(2), Q.DUPLICATE, pid(1), ()),
    )
    vetoed = review(*reversed(made), vetoed=(pid(1),))
    assert links(vetoed) == (
        (pid(1), Q.VETOED, None, (pid(2),)),
        (pid(2), Q.DUPLICATE, pid(1), ()),
    )
    assert vetoed.released() == ()
    monkeypatch.setattr(learn_queue, "_anchor", _vetoed_skipped_as_anchor)
    with pytest.raises(ValidationError, match=r"only a vetoed entry follows"):
        review(*made, vetoed=(pid(1),))
    monkeypatch.setattr(learn_queue, "_second_kept", lambda _: False)
    mutated = review(*made, vetoed=(pid(1),))
    assert links(mutated) == ((pid(1), Q.VETOED, None, ()), (pid(2), Q.RELEASE, None, ()))
    assert mutated.released() == (made[1],)


def ai_first_vector(brain: Brain) -> tuple[QueueEntry, QueueEntry]:
    """An analyst proposes vector 96 before a CODE proposal of that same vector."""
    return (
        analyst(brain, 1, step(LOOSE, base=1), vector=96),
        entry(2, step(LOOSE, base=1), vector=96, received_ns=RECEIVED + 1),
    )


AI_FIRST_VETO_LINKS: Final = (
    (pid(1), Q.VETOED, None, (pid(2),)),
    (pid(2), Q.DUPLICATE, pid(1), ()),
)


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
def test_a_vetoed_ai_first_entry_anchors_its_code_duplicate(brain: Brain) -> None:
    made = ai_first_vector(brain)
    result = review(*reversed(made), vetoed=(pid(1),))
    assert links(result) == AI_FIRST_VETO_LINKS
    assert result.released() == ()
    assert (result.rows[0].entry.proposer.provider, result.rows[0].entry.proposer.model) == (
        brain.provider,
        brain.model,
    )


@pytest.mark.parametrize("chosen", BRAINS, ids=brain_id)
def test_an_anchor_exempting_one_brain_fails_closed_on_that_first_entry_alone(
    monkeypatch: pytest.MonkeyPatch, chosen: Brain
) -> None:
    """Skipping one brain's first entry breaks only that brain's vector review; keeping the
    link check makes it fail closed, while removing it exposes the veto bypass."""
    original = learn_queue._anchor

    def skip_chosen(kept: dict[str, str], made: QueueEntry, disposition: QueueDisposition) -> None:
        proposer = made.proposer
        if proposer.provider is chosen.provider and proposer.model == chosen.model:
            return
        original(kept, made, disposition)

    monkeypatch.setattr(learn_queue, "_anchor", skip_chosen)
    for brain in BRAINS:
        made = ai_first_vector(brain)
        if brain == chosen:
            with pytest.raises(ValidationError, match=r"only a vetoed entry follows"):
                review(*made, vetoed=(pid(1),))
        else:
            result = review(*made, vetoed=(pid(1),))
            assert links(result) == AI_FIRST_VETO_LINKS
            assert result.released() == ()

    made = ai_first_vector(chosen)
    monkeypatch.setattr(learn_queue, "_second_kept", lambda _: False)
    exposed = review(*made, vetoed=(pid(1),))
    assert links(exposed) == (
        (pid(1), Q.VETOED, None, ()),
        (pid(2), Q.RELEASE, None, ()),
    )
    assert exposed.released() == (made[1],)


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
def test_a_released_ai_first_entry_consumes_its_parameter_step(brain: Brain) -> None:
    """Different target vectors still step one parameter of one base rule version. The
    analyst's released step consumes the slot before the later CODE proposal is considered."""
    made = (
        analyst(brain, 1, step(LOOSE, base=1)),
        entry(2, step("0.8", base=1), received_ns=RECEIVED + 1),
    )
    result = review(*reversed(made))
    assert links(result) == (
        (pid(1), Q.RELEASE, None, ()),
        (pid(2), Q.WAITS_FOR_PARAMETER, None, ()),
    )
    assert result.released() == (made[0],)
    assert (result.rows[0].entry.proposer.provider, result.rows[0].entry.proposer.model) == (
        brain.provider,
        brain.model,
    )


type Links = tuple[tuple[str, QueueDisposition, str | None, tuple[str, ...]], ...]
type Anchor = Callable[[dict[str, str], QueueEntry, QueueDisposition], None]
type AnchorRow = tuple[QueueDisposition, tuple[QueueEntry, ...], dict[str, Any], Links, Links]


def _skipping_anchor(skipped: QueueDisposition) -> Anchor:
    """Mutant: an entry of disposition ``skipped`` anchors no dedupe."""

    def mutant(kept: dict[str, str], made: QueueEntry, disposition: QueueDisposition) -> None:
        if disposition is not skipped:
            kept.setdefault(made.candidate.vector_hash, made.proposal_id)

    return mutant


ANCHOR_ROWS: Final[tuple[AnchorRow, ...]] = (
    (
        Q.RELEASE,
        (entry(1, step(LOOSE, base=1), vector=86), entry(2, step(LOOSE, base=2), vector=86)),
        {},
        ((pid(1), Q.RELEASE, None, (pid(2),)), (pid(2), Q.DUPLICATE, pid(1), ())),
        ((pid(1), Q.RELEASE, None, ()), (pid(2), Q.RELEASE, None, ())),
    ),
    (
        Q.PINNED,
        (
            entry(1, step(LOOSE, base=1), vector=87, scope=OTHER),
            entry(2, step(LOOSE, base=2), vector=87),
        ),
        {"pins": (PIN_B,)},
        ((pid(1), Q.PINNED, None, (pid(2),)), (pid(2), Q.DUPLICATE, pid(1), ())),
        ((pid(1), Q.PINNED, None, ()), (pid(2), Q.RELEASE, None, ())),
    ),
    (
        Q.WOULD_CHANGE,
        (
            entry(1, step(LOOSE, base=1), vector=88),
            entry(2, step(LOOSE, base=2), vector=88),
        ),
        {"freeze": FreezeMode.HOLD},
        ((pid(1), Q.WOULD_CHANGE, None, (pid(2),)), (pid(2), Q.DUPLICATE, pid(1), ())),
        ((pid(1), Q.WOULD_CHANGE, None, ()), (pid(2), Q.WOULD_CHANGE, None, ())),
    ),
    (
        Q.RECHECK_EVIDENCE,
        (
            entry(1, step(LOOSE, base=1), vector=85, evidence_end_ns=STALE),
            entry(2, step(LOOSE, base=2), vector=85, evidence_end_ns=FRESH),
        ),
        {"after_unfreeze": True},
        ((pid(1), Q.RECHECK_EVIDENCE, None, (pid(2),)), (pid(2), Q.DUPLICATE, pid(1), ())),
        ((pid(1), Q.RECHECK_EVIDENCE, None, ()), (pid(2), Q.RELEASE, None, ())),
    ),
    (
        Q.WAITS_FOR_PARAMETER,
        (
            entry(1, step(LOOSE, base=1)),
            entry(2, step(LOOSE, base=1), vector=89),
            entry(3, step(LOOSE, base=3), vector=89),
        ),
        {},
        (
            (pid(1), Q.RELEASE, None, ()),
            (pid(2), Q.WAITS_FOR_PARAMETER, None, (pid(3),)),
            (pid(3), Q.DUPLICATE, pid(2), ()),
        ),
        (
            (pid(1), Q.RELEASE, None, ()),
            (pid(2), Q.WAITS_FOR_PARAMETER, None, ()),
            (pid(3), Q.RELEASE, None, ()),
        ),
    ),
)
"""For each non-VETOED disposition a first entry of a vector can have: its input entries and
controls, healthy links, and links with both its anchor and the second-kept check removed.
The anchor mutant alone fails closed. Separately disabling the link check exposes changed
releases, or only changed links under WOULD_CHANGE when the freeze still holds both rows."""


@pytest.mark.parametrize(
    ("skipped", "made", "controls", "healthy", "mutated"),
    ANCHOR_ROWS,
    ids=[row[0].value for row in ANCHOR_ROWS],
)
def test_each_disposition_skipped_as_an_anchor_is_red(
    monkeypatch: pytest.MonkeyPatch,
    skipped: QueueDisposition,
    made: tuple[QueueEntry, ...],
    controls: dict[str, Any],
    healthy: Links,
    mutated: Links,
) -> None:
    """The first entry of a vector anchors it whatever its disposition (the VETOED skip is the
    every-brain row above)."""
    assert links(review(*made, **controls)) == healthy
    assert [row[1] for row in healthy if row[3]] == [skipped]
    monkeypatch.setattr(learn_queue, "_anchor", _skipping_anchor(skipped))
    with pytest.raises(ValidationError, match=r"only a vetoed entry follows"):
        review(*made, **controls)
    monkeypatch.setattr(learn_queue, "_second_kept", lambda _: False)
    result = review(*made, **controls)
    assert links(result) == mutated
    assert mutated != healthy


def test_the_anchor_rows_cover_every_disposition_but_the_veto_and_the_duplicate() -> None:
    assert {row[0] for row in ANCHOR_ROWS} == set(QueueDisposition) - {Q.VETOED, Q.DUPLICATE}


def test_skipping_a_duplicate_as_an_anchor_is_equivalent(monkeypatch: pytest.MonkeyPatch) -> None:
    """A DUPLICATE is never the first entry of its vector: its vector is anchored already, so
    the DUPLICATE skip changes nothing (an equivalent mutant, measured here, lesson 46)."""
    made = (entry(1, vector=95), entry(2, vector=95), entry(3, vector=95))
    healthy = links(review(*made))
    assert healthy == (
        (pid(1), Q.RELEASE, None, (pid(2), pid(3))),
        (pid(2), Q.DUPLICATE, pid(1), ()),
        (pid(3), Q.DUPLICATE, pid(1), ()),
    )
    monkeypatch.setattr(learn_queue, "_anchor", _skipping_anchor(Q.DUPLICATE))
    assert links(review(*made)) == healthy


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        (step(LOOSE, base=1), step(LOOSE, base=1), Q.WAITS_FOR_PARAMETER),
        (step(LOOSE, base=1), step(LOOSE, base=1, name="exit.z_max"), Q.RELEASE),
        (step(LOOSE, base=1), step(LOOSE, base=2), Q.RELEASE),
        (SYMBOL_DOWN, SYMBOL_DOWN, Q.RELEASE),
    ],
)
def test_at_most_one_step_per_parameter_per_review(
    first: ParamChange | SymbolChange,
    second: ParamChange | SymbolChange,
    expected: QueueDisposition,
) -> None:
    """Only (rule_version_id, name) of a ParamChange is a parameter; a symbol throttle is not."""
    result = review(entry(1, first), entry(2, second))
    assert outcome(result) == ((pid(1), Q.RELEASE), (pid(2), expected))


def test_a_pair_steps_both_parameters() -> None:
    pair = entry(1, step(LOOSE, base=1), step(LOOSE, base=1, name="exit.z_max"), pair="lab-1")
    result = review(pair, entry(2, step(LOOSE, base=1, name="exit.z_max")))
    assert outcome(result) == ((pid(1), Q.RELEASE), (pid(2), Q.WAITS_FOR_PARAMETER))


def test_a_tighten_takes_the_step_first_and_a_held_entry_takes_none() -> None:
    later_tighten = review(
        entry(1, step(LOOSE, base=9), received_ns=RECEIVED - DAY),
        entry(2, step(TIGHT, base=9)),
    )
    assert outcome(later_tighten) == ((pid(2), Q.RELEASE), (pid(1), Q.WAITS_FOR_PARAMETER))
    pinned_first = review(
        entry(1, step(LOOSE, base=9), scope=OTHER), entry(2, step(LOOSE, base=9)), pins=(PIN_B,)
    )
    assert outcome(pinned_first) == ((pid(1), Q.PINNED), (pid(2), Q.RELEASE))


def test_one_step_per_parameter_removed_is_red(monkeypatch: pytest.MonkeyPatch) -> None:
    made = (entry(1, step(LOOSE, base=1)), entry(2, step(LOOSE, base=1)))
    assert outcome(review(*made)) == ((pid(1), Q.RELEASE), (pid(2), Q.WAITS_FOR_PARAMETER))
    monkeypatch.setattr(learn_queue, "_waits", lambda *_: False)
    assert outcome(review(*made)) == ((pid(1), Q.RELEASE), (pid(2), Q.RELEASE))


# --- the 7-day UNFREEZE re-check -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("evidence", "after_unfreeze", "expected"),
    [
        (NOW - EVIDENCE_RECHECK_NS, True, Q.RELEASE),
        (NOW - EVIDENCE_RECHECK_NS - 1, True, Q.RECHECK_EVIDENCE),
        (NOW - EVIDENCE_RECHECK_NS - 1, False, Q.RELEASE),
        (None, True, Q.RELEASE),
        (NOW, True, Q.RELEASE),
    ],
)
@pytest.mark.parametrize("change", [step(LOOSE), step(TIGHT)], ids=["loosen", "tighten"])
def test_stale_evidence_is_rechecked_only_after_an_unfreeze(
    change: ParamChange, evidence: int | None, after_unfreeze: bool, expected: QueueDisposition
) -> None:
    """Exactly 7 days is not older than 7 days; one nanosecond more is. A TIGHTEN's evidence is
    re-checked too (the literal 5.10 reading of "the queue")."""
    made = entry(1, change, evidence_end_ns=evidence)
    assert outcome(review(made, after_unfreeze=after_unfreeze)) == ((pid(1), expected),)


def _stale_at_seven_days(made: QueueEntry, now_ns: int) -> bool:
    """Mutant: >= for >, so evidence exactly 7 days old reads as stale."""
    end = made.evidence_end_ns
    return end is not None and now_ns - end >= EVIDENCE_RECHECK_NS


@pytest.mark.parametrize(
    ("mutant", "evidence", "healthy", "mutated"),
    [
        (_stale_at_seven_days, NOW - EVIDENCE_RECHECK_NS, Q.RELEASE, Q.RECHECK_EVIDENCE),
        (lambda *_: False, NOW - EVIDENCE_RECHECK_NS - 1, Q.RECHECK_EVIDENCE, Q.RELEASE),
    ],
    ids=["boundary_ge", "recheck_removed"],
)
def test_each_seven_day_mutant_is_red(
    monkeypatch: pytest.MonkeyPatch,
    mutant: Callable[[QueueEntry, int], bool],
    evidence: int,
    healthy: QueueDisposition,
    mutated: QueueDisposition,
) -> None:
    made = entry(1, evidence_end_ns=evidence)
    assert outcome(review(made, after_unfreeze=True)) == ((pid(1), healthy),)
    monkeypatch.setattr(learn_queue, "_stale", mutant)
    assert outcome(review(made, after_unfreeze=True)) == ((pid(1), mutated),)


# --- DATA errors and the review's own links ------------------------------------------------------


def test_data_errors_are_refused() -> None:
    """Each fixture is built before its block, so only the review itself can raise."""
    made = entry(1)
    assert outcome(review(made)) == ((pid(1), Q.RELEASE),)
    early = entry(1, received_ns=NOW + 1)
    with pytest.raises(ValueError, match=r"received after now"):
        review(early)
    ahead = entry(1, evidence_end_ns=NOW + 1)
    with pytest.raises(ValueError, match=r"evidence after now"):
        review(ahead)
    twice = (spec("entry.z_min"), spec("entry.z_min"))
    with pytest.raises(ValueError, match=r"ParamSpec names are unique"):
        review(made, specs=twice)
    with pytest.raises(ValidationError, match=r"should match pattern"):
        review(made, vetoed=("prp_short",))
    text_mode: Any = "OFF"
    with pytest.raises(TypeError, match=r"native FreezeMode"):
        review(made, freeze=text_mode)
    with pytest.raises(TypeError, match=r"native bool"):
        review(made, after_unfreeze=1)


def test_a_forged_review_with_broken_merge_links_is_refused() -> None:
    rows = review(entry(1, vector=90), entry(2, vector=90)).rows
    assert (rows[0].merged, rows[1].duplicate_of) == ((pid(2),), pid(1))
    with pytest.raises(ValidationError, match=r"exactly the duplicates merged"):
        QueueReview(
            now_ns=NOW,
            freeze=FreezeMode.OFF,
            after_unfreeze=False,
            rows=(rows[0].model_copy(update={"merged": ()}), rows[1]),
        )
    with pytest.raises(ValidationError, match=r"a duplicate merges into the first entry"):
        QueueReview(now_ns=NOW, freeze=FreezeMode.OFF, after_unfreeze=False, rows=rows[::-1])
    with pytest.raises(ValidationError, match=r"exactly a DUPLICATE"):
        QueueRow(
            entry=rows[1].entry,
            direction=Direction.LOOSEN,
            disposition=Q.DUPLICATE,
            duplicate_of=None,
            merged=(),
        )
    with pytest.raises(ValidationError, match=r"only a kept entry"):
        QueueRow(
            entry=rows[1].entry,
            direction=Direction.LOOSEN,
            disposition=Q.DUPLICATE,
            duplicate_of=pid(1),
            merged=(pid(3),),
        )


def test_a_vetoed_kept_entry_lists_its_duplicates_and_a_forged_list_is_refused() -> None:
    result = review(entry(1, vector=91), entry(2, vector=91), vetoed=(pid(1),))
    assert links(result) == (
        (pid(1), Q.VETOED, None, (pid(2),)),
        (pid(2), Q.DUPLICATE, pid(1), ()),
    )
    rows = result.rows
    with pytest.raises(ValidationError, match=r"exactly the duplicates merged"):
        QueueReview(
            now_ns=NOW,
            freeze=FreezeMode.OFF,
            after_unfreeze=False,
            rows=(rows[0].model_copy(update={"merged": ()}), rows[1]),
        )


def forged_row(
    made: QueueEntry,
    disposition: QueueDisposition,
    duplicate_of: str | None,
    merged: tuple[str, ...],
) -> QueueRow:
    """A row valid on its own (QueueRow._links holds); only the review's links are forged."""
    return QueueRow(
        entry=made,
        direction=Direction.LOOSEN,
        disposition=disposition,
        duplicate_of=duplicate_of,
        merged=merged,
    )


def forged_review(rows: tuple[QueueRow, ...]) -> QueueReview:
    return QueueReview(now_ns=NOW, freeze=FreezeMode.OFF, after_unfreeze=False, rows=rows)


def _two_kept_rows_of_one_vector() -> tuple[QueueRow, ...]:
    """Entries 1 and 2 share vector 92 and both claim RELEASE: review_queue makes entry 2 the
    DUPLICATE of entry 1, so the forged review releases one vector twice."""
    one, two = entry(1, vector=92), entry(2, step(LOOSE, base=2), vector=92)
    return (forged_row(one, Q.RELEASE, None, ()), forged_row(two, Q.RELEASE, None, ()))


def _a_duplicate_names_a_later_vetoed_row() -> tuple[QueueRow, ...]:
    """Entries 1, 2 and 3 share vector 93 and 2 is vetoed: review_queue merges 3 into the first
    entry 1. The forged review merges 3 into the vetoed 2 instead and releases 1 alone."""
    one, two, three = (entry(n, step(LOOSE, base=n), vector=93) for n in (1, 2, 3))
    return (
        forged_row(one, Q.RELEASE, None, ()),
        forged_row(two, Q.VETOED, None, (pid(3),)),
        forged_row(three, Q.DUPLICATE, pid(2), ()),
    )


FORGED_LINK_ROWS: Final[tuple[tuple[str, Callable[[], tuple[QueueRow, ...]], str], ...]] = (
    ("_second_kept", _two_kept_rows_of_one_vector, r"only a vetoed entry follows"),
    (
        "_misplaced_duplicate",
        _a_duplicate_names_a_later_vetoed_row,
        r"a duplicate merges into the first entry",
    ),
)


@pytest.mark.parametrize(
    ("name", "build", "match"), FORGED_LINK_ROWS, ids=[row[0] for row in FORGED_LINK_ROWS]
)
def test_a_forged_review_breaking_the_first_row_rule_is_refused(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    build: Callable[[], tuple[QueueRow, ...]],
    match: str,
) -> None:
    """The first row of a vector is its kept row: a second kept row of that vector (not
    VETOED) and a duplicate naming another row are refused, each by its own guard; deleting
    that guard lets exactly its own forged review through (lesson 46)."""
    rows = build()
    with pytest.raises(ValidationError, match=match):
        forged_review(rows)
    monkeypatch.setattr(learn_queue, name, lambda _: False)
    assert forged_review(rows).rows == rows


def test_a_vetoed_row_after_the_first_row_of_its_vector_is_accepted() -> None:
    """The positive control of both link guards: review_queue's own review, rebuilt."""
    made = tuple(entry(n, step(LOOSE, base=n), vector=93) for n in (1, 2, 3))
    result = review(*made, vetoed=(pid(2),))
    assert links(result) == (
        (pid(1), Q.RELEASE, None, (pid(3),)),
        (pid(2), Q.VETOED, None, ()),
        (pid(3), Q.DUPLICATE, pid(1), ()),
    )
    assert forged_review(result.rows) == result


# --- the module stays L0 and inside this round's import boundary ---------------------------------


QUEUE_FILE: Final = DOMAIN / "learn_queue.py"
LANE_CHANGED: Final = frozenset(
    {
        "trader_domain.learn_gate",
        "trader_domain.learn_stage",
        "trader_domain.learn_memory",
        "trader_domain.learn_pack",
    }
)
"""The modules r5a and r5d change this round; learn_queue imports none of them."""
ADMISSION_NAMES: Final = frozenset({"AdmissionCandidate", "AdmissionScope"})
ADMISSION: Final = "trader_domain.learn_admission"


def boundary_findings(source: str) -> list[str]:
    """Every import outside the boundary: a lane-changed module in any form, the whole
    learn_admission module (``import`` or ``from trader_domain import learn_admission``), a
    learn_admission name other than AdmissionCandidate and AdmissionScope, and any relative
    import (its target is not checked by name here)."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.extend(a.name for a in node.names if a.name in LANE_CHANGED | {ADMISSION})
        elif isinstance(node, ast.ImportFrom) and node.level:
            found.append(f"relative import {'.' * node.level}{node.module or ''}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            named = {f"{module}.{a.name}" for a in node.names}
            found.extend(sorted(named & (LANE_CHANGED | {ADMISSION})))
            if module in LANE_CHANGED:
                found.append(module)
            if module == ADMISSION:
                found.extend(
                    f"{module}.{a.name}" for a in node.names if a.name not in ADMISSION_NAMES
                )
    return found


def test_the_queue_module_is_scanned_as_l0_and_stays_inside_the_boundary() -> None:
    assert QUEUE_FILE in learn_modules()
    source = QUEUE_FILE.read_text(encoding="utf-8")
    assert findings(source) == []
    assert boundary_findings(source) == []


@pytest.mark.parametrize(
    ("planted", "expected"),
    [
        ("from trader_domain.learn_gate import DAY_NS\n", ["trader_domain.learn_gate"]),
        ("import trader_domain.learn_memory\n", ["trader_domain.learn_memory"]),
        ("from trader_domain import learn_pack\n", ["trader_domain.learn_pack"]),
        ("from trader_domain.learn_stage import Stage\n", ["trader_domain.learn_stage"]),
        (
            "from trader_domain.learn_admission import evaluate_admission\n",
            ["trader_domain.learn_admission.evaluate_admission"],
        ),
        ("import trader_domain.learn_admission\n", ["trader_domain.learn_admission"]),
        ("from trader_domain import learn_admission\n", ["trader_domain.learn_admission"]),
        ("from .learn_gate import DAY_NS\n", ["relative import .learn_gate"]),
        ("from . import learn_admission\n", ["relative import ."]),
        ("from ..trader_domain import learn_pack\n", ["relative import ..trader_domain"]),
    ],
)
def test_a_planted_boundary_import_is_found(planted: str, expected: list[str]) -> None:
    assert boundary_findings(planted) == expected


def test_the_allowed_admission_import_is_no_finding() -> None:
    """The positive control: the queue's own admission import is inside the boundary."""
    allowed = "from trader_domain.learn_admission import AdmissionCandidate, AdmissionScope\n"
    assert boundary_findings(allowed) == []
