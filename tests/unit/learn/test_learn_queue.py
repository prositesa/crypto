"""LE10 r5c: the proposal queue policy (learn_queue; PLAN LE10 sources, 5.10 freeze/UNFREEZE/PIN).

Every expectation is derived from the source contracts, never from a run: the order is TIGHTEN
before LOOSEN, then received_ns, then the plateau score descending (absent last), then the
proposal_id; the disposition precedence is the QueueDisposition declaration order. Each control
runs the real ``review_queue`` or ``QueueEntry`` on a concrete input, and each has a named mutant
(lesson 81) that replaces one function of the module and turns its golden RED:
* LM30 an unreadable freeze read as OFF releases a LOOSEN; LM28 a TIGHTEN delayed under HOLD;
  LM10 the freeze ignored for the L4 ParamChange or the L7 SymbolChange alone;
* the dedupe, the pin, the veto and the one-step-per-parameter rule each removed;
* a vetoed first entry still anchors its vector: the mutant that skips vetoed entries as anchors
  releases the duplicate (an AI re-proposal of a vetoed vector), RED on every brain;
* the 7-day UNFREEZE boundary: exactly 7 days is not stale (the >= mutant is RED), 7 days plus
  1 ns is stale (the removed re-check is RED);
* each provenance guard deleted lets its own refusal row through (the guards are disjoint);
* the canonical order: direction, reception, plateau direction and absent-score place.
Every AI row (the acceptance, each AI provenance refusal with its deletion mutant, the vetoed
vector) runs on every brain: each brain_catalog.ProviderId (Gemini through agy and its API,
Codex, Claude, Grok, Copilot, Kimi, Vibe and the two APIs), with OLLAMA twice, as the local Qwen
and as Meta's Llama. None has an eligibility rule here, and a guard that exempts any one brain
is RED on that brain's own row.

These tests are UNRUN-PENDING-LINUX: they run only in the Linux legs (lesson 82,
NO-WINDOWS-TESTS-20261112).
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
    assert outcome(review(*made)) == tuple((pid(n), Q.RELEASE) for n in (1, 2, 3))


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
    mutated = review(*made, vetoed=(pid(1),))
    assert links(mutated) == ((pid(1), Q.VETOED, None, ()), (pid(2), Q.RELEASE, None, ()))
    assert mutated.released() == (made[1],)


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
    with pytest.raises(ValueError, match=r"received after now"):
        review(entry(1, received_ns=NOW + 1))
    with pytest.raises(ValueError, match=r"evidence after now"):
        review(entry(1, evidence_end_ns=NOW + 1))
    with pytest.raises(ValueError, match=r"ParamSpec names are unique"):
        review(entry(1), specs=(spec("entry.z_min"), spec("entry.z_min")))
    with pytest.raises(ValidationError):
        review(entry(1), vetoed=("prp_short",))
    text_mode: Any = "OFF"
    with pytest.raises(TypeError, match=r"native FreezeMode"):
        review(entry(1), freeze=text_mode)
    with pytest.raises(TypeError, match=r"native bool"):
        review(entry(1), after_unfreeze=1)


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
    with pytest.raises(ValidationError, match=r"earlier kept entry"):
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
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.extend(a.name for a in node.names if a.name in LANE_CHANGED | {ADMISSION})
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            named = {f"{module}.{a.name}" for a in node.names}
            found.extend(sorted(named & LANE_CHANGED))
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
    "planted",
    [
        "from trader_domain.learn_gate import DAY_NS\n",
        "import trader_domain.learn_memory\n",
        "from trader_domain import learn_pack\n",
        "from trader_domain.learn_stage import Stage\n",
        "from trader_domain.learn_admission import evaluate_admission\n",
        "import trader_domain.learn_admission\n",
    ],
)
def test_a_planted_boundary_import_is_found(planted: str) -> None:
    assert boundary_findings(planted) != []
