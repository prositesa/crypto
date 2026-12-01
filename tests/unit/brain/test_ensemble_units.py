"""One voting unit per family in the discussion quorum and the risk veto (brain plan B4).

Brain plan amendment of 2026-10-26, BR-REF-20261026-3 and its acceptance "Coordinator judgment
without fake quorum": the children of one family add evidence, never extra votes or synthetic
diversity; a RISK BLOCKING cannot be outvoted by many children; FINAL + RISK + one BULL or BEAR
is still the quorum.

Every control below is a scenario that runs the real product on concrete answers. Each one is
run twice: on the product (it passes) and on a named mutant of the product's own source, where
one of the scenario's own assertions must fail (``_bites``). The mutants rewrite one module-level
function of ``brain_ensemble`` in memory through an exact anchor; a missing or repeated anchor is
``MutantNotAppliedError``, never an AssertionError, and nothing on disk changes.

    U1 the unit takes its mildest answer            -> a mixed family relieves
    U2 relief judged per answer, not per unit       -> one child of a mixed family relieves
    U3 blocking families counted per answer         -> a repeated BLOCKING is no longer relieved
    U4 units grouped per call, not per family       -> duplicate answers raise the unit count
    U5 the relief is the last answer, not the first -> a one-answer-per-family byte changes
    M38, M40, M42, M43, M45 (task B4) on the same refusal path, each on a scenario with children

The v1 rule is kept here as the test's own reference (``v1_veto``): it judges every RISK answer
alone. The product must equal it on every input with one answer per family, and differ from it
exactly where a family has several children.
"""

import ast
import itertools
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

from tests.unit.brain.discussion_builders import (
    OLD_PACK_REF,
    PACK_REF,
    SYMBOL,
    P,
    advice,
    full_quorum,
    role_answer,
    ruling,
)
from trader_domain import brain_ensemble as ens
from trader_domain.brain_catalog import FAMILY_OF, ProviderFamily, ProviderId, Role
from trader_domain.brain_ensemble import (
    DecisionSource,
    DiscussionOutcome,
    NoDecision,
    NoDecisionReason,
    OutcomeKind,
    Quorum,
    RiskVeto,
    RoleAnswer,
)
from trader_domain.brain_outputs import AdvisorV1, DecisionAction, ObjectionLevel

LEVELS: Final = ("NONE", "MINOR", "MATERIAL", "BLOCKING")
"""The objection levels from the mildest to the most severe (typed here, not read from the unit)."""
FAMILIES: Final = (P.CLAUDE_CLI, P.AGY_CLI, P.CODEX_CLI, P.GROK_CLI)
"""Four providers of four different families."""
CHILDREN: Final = 100


# --- builders -------------------------------------------------------------------------------------


def child(role: Role, provider: ProviderId, number: int, answer: AdvisorV1) -> RoleAnswer:
    """The ``number``-th further answer of ``provider`` in ``role`` (1..999): its own SYNTHETIC
    account and request id, the builder's ids with their last three characters replaced."""
    base = role_answer(role, provider, answer)
    tail = f"{number:03d}"
    return RoleAnswer(
        role,
        provider,
        base.account_id[:-3] + tail,
        base.request_id[:-3] + tail,
        base.pack_ref,
        answer,
    )


def risk(provider: ProviderId, level: str, number: int = 0) -> RoleAnswer:
    """A RISK answer of ``provider`` (HOLD) at ``level``; ``number`` > 0 is a further child."""
    answer = advice("RISK", "HOLD", level)
    if number == 0:
        return role_answer(Role.RISK, provider, answer)
    return child(Role.RISK, provider, number, answer)


def discussion(*risks: RoleAnswer) -> list[RoleAnswer]:
    """BULL (agy), BEAR (claude), an ENTER_LONG FINAL (claude) and the given RISK answers."""
    seats = [answer for answer in full_quorum("ENTER_LONG") if answer.role is not Role.RISK]
    return [*seats, *risks]


def outcome(answers: list[RoleAnswer]) -> DiscussionOutcome:
    return ens.discussion_outcome(answers, pack_ref=PACK_REF, symbol=SYMBOL)


def quorum(answers: list[RoleAnswer]) -> Quorum:
    found = ens.decide_quorum(answers, pack_ref=PACK_REF, symbol=SYMBOL)
    assert isinstance(found, Quorum)
    return found


def veto_of(answers: list[RoleAnswer]) -> RiskVeto:
    veto = outcome(answers).veto
    assert veto is not None
    return veto


def level_of(answer: RoleAnswer) -> ObjectionLevel:
    given = answer.answer
    assert isinstance(given, AdvisorV1)
    return given.objection_level


def v1_veto(found: Quorum) -> RiskVeto:
    """The v1 rule, the test's reference: every RISK answer judged alone."""
    blocking = [item for item in found.risks if level_of(item) is ObjectionLevel.BLOCKING]
    if len(blocking) != 1:
        return RiskVeto(tuple(item.request_id for item in blocking), None)
    family = FAMILY_OF[blocking[0].provider]
    relieving = {ObjectionLevel.NONE, ObjectionLevel.MINOR}
    relief = [
        item
        for item in found.risks
        if FAMILY_OF[item.provider] is not family and level_of(item) in relieving
    ]
    return RiskVeto((blocking[0].request_id,), relief[0].request_id if relief else None)


def is_vetoed(result: DiscussionOutcome) -> bool:
    return (result.kind, result.action, result.source) == (
        OutcomeKind.DECIDED,
        DecisionAction.NO_TRADE,
        DecisionSource.SYSTEM,
    )


def is_moderators(result: DiscussionOutcome) -> bool:
    return (result.kind, result.action, result.source) == (
        OutcomeKind.DECIDED,
        DecisionAction.ENTER_LONG,
        DecisionSource.FINAL,
    )


# --- the mutants ----------------------------------------------------------------------------------


class MutantNotAppliedError(LookupError):
    """A mutation anchor is missing or repeated: never an AssertionError, so a broken mutant
    cannot pass for a control that bites."""


def _install(monkeypatch: pytest.MonkeyPatch, name: str, old: str, new: str) -> None:
    """Put the REAL source of ``brain_ensemble.name`` with ``old`` replaced by ``new`` in place."""
    path = Path(ens.__file__)
    text = path.read_bytes().decode("utf-8")
    nodes = [
        node
        for node in ast.parse(text).body
        if isinstance(node, ast.FunctionDef) and node.name == name
    ]
    if len(nodes) != 1 or nodes[0].decorator_list:
        raise MutantNotAppliedError(name)
    source = ast.get_source_segment(text, nodes[0])
    if source is None or source.count(old) != 1 or old == new:
        raise MutantNotAppliedError(old)
    namespace: dict[str, object] = dict(vars(ens))
    exec(compile(source.replace(old, new), str(path), "exec"), namespace)  # noqa: S102 - mutant
    monkeypatch.setattr(ens, name, namespace[name])


def _bites(scenario: Callable[[], None]) -> None:
    """Run a scenario on the installed mutant: one of its own assertions must fail."""
    try:
        scenario()
    except AssertionError:
        return
    pytest.fail("the scenario passed on the mutant: this control does not bite")


Mutant = tuple[str, str, str]
U1_MILDEST: Final[Mutant] = ("voting_units", "level = max(", "level = min(")
U2_PER_ANSWER: Final[Mutant] = (
    "risk_veto",
    "if FAMILY_OF[item.provider] in relieving]",
    "if _advice(item).objection_level in _RELIEVING]",
)
U3_PER_BLOCKING_ANSWER: Final[Mutant] = (
    "risk_veto",
    "if len(blockers) != 1:",
    "if len(blocking) != 1:",
)
U4_PER_CALL: Final[Mutant] = (
    "voting_units",
    "(_ROLE_ORDER.index(item.role), FAMILY_OF[item.provider].value), []",
    "(_ROLE_ORDER.index(item.role), item.provider.value + item.account_id), []",
)
U5_LAST_RELIEF: Final[Mutant] = ("risk_veto", "relief[0].request_id", "relief[-1].request_id")
M38_ABSTAIN_COUNTED: Final[Mutant] = (
    "_counts",
    "return not (isinstance(given, AdvisorV1) and given.stance is Stance.ABSTAIN)",
    "return True",
)
M40_QUORUM_REMOVED: Final[Mutant] = (
    "decide_quorum",
    "if not finals or not risks or not sides:",
    "if not finals:",
)
M42_VETO_IGNORED: Final[Mutant] = ("discussion_outcome", "if veto.vetoed:", "if False:")
M43_LOCAL_COUNTED: Final[Mutant] = (
    "_counts",
    " or (_is_local(answer.provider) and answer.role not in LOCAL_ROLES)",
    "",
)
M45_OLD_PACK_COUNTED: Final[Mutant] = (
    "_counts",
    "answer.pack_ref != pack_ref or given.pack_hash != pack_ref",
    "given.pack_hash != pack_ref",
)


# --- the scenarios (the plan's acceptance bullets) ------------------------------------------------


def scenario_one_child_of_a_mixed_family_gives_no_relief() -> None:
    """The measured gap: v1 let the MINOR child of a family relieve the one BLOCKING although
    the same family also objected MATERIAL."""
    block = risk(P.CODEX_CLI, "BLOCKING")
    for worst in ("MATERIAL", "BLOCKING"):
        mixed = [risk(P.AGY_CLI, "MINOR"), risk(P.AGY_CLI, worst, 1)]
        for answers in (discussion(block, *mixed), discussion(*reversed(mixed), block)):
            result = outcome(answers)
            assert is_vetoed(result), worst
            assert result.veto is not None
            assert result.veto.relieved_by is None
            assert result.direction is None
    # The v1 rule did relieve the MATERIAL case through the MINOR child (the gap, as it was).
    material = quorum(discussion(block, risk(P.AGY_CLI, "MINOR"), risk(P.AGY_CLI, "MATERIAL", 1)))
    assert v1_veto(material).relieved_by == risk(P.AGY_CLI, "MINOR").request_id
    assert ens.risk_veto(material) == RiskVeto((block.request_id,), None)
    # A family whose children are ALL NONE or MINOR still relieves: the first of them by call
    # (the child here: its synthetic account id sorts before the builder's).
    mild = [risk(P.AGY_CLI, "MINOR"), risk(P.AGY_CLI, "NONE", 1)]
    assert mild[1].account_id < mild[0].account_id
    relieved = outcome(discussion(block, *mild))
    assert is_moderators(relieved)
    assert relieved.veto == RiskVeto((block.request_id,), mild[1].request_id)


def scenario_a_hundred_children_do_not_outvote_a_blocking() -> None:
    block = risk(P.CODEX_CLI, "BLOCKING")
    # 100 children of the blocking family say NONE, on its own provider and on the family's other.
    own = [risk(P.CODEX_CLI, "NONE", number) for number in range(1, CHILDREN + 1)]
    other_provider = [risk(P.OPENAI_API, "NONE", number) for number in range(1, CHILDREN + 1)]
    for children in (own, other_provider, [*own, *other_provider]):
        result = outcome(discussion(block, *children))
        assert is_vetoed(result)
        assert result.veto == RiskVeto((block.request_id,), None)
        assert len(ens.voting_units(quorum(discussion(block, *children)).risks)) == 1
        # The children are kept as evidence: every one of them is a recorded vote.
        assert len(result.votes) == len(outcome(discussion(block)).votes) + len(children)
    # The BLOCKING is one child among 100 of the only RISK family: it still stands.
    crowd = [risk(P.AGY_CLI, "NONE", number) for number in range(1, CHILDREN)]
    lone = risk(P.AGY_CLI, "BLOCKING", CHILDREN)
    assert is_vetoed(outcome(discussion(*crowd, lone)))
    assert veto_of(discussion(lone, *crowd)) == RiskVeto((lone.request_id,), None)
    # 100 BULL children who want the trade change nothing either.
    bulls = [
        child(Role.BULL, P.GROK_CLI, number, advice("BULL")) for number in range(1, CHILDREN + 1)
    ]
    assert is_vetoed(outcome([*discussion(block), *bulls]))


_BASES: Final = (
    ("no objection", (("NONE", P.CODEX_CLI),)),
    ("one block", (("BLOCKING", P.CODEX_CLI),)),
    ("one block relieved", (("BLOCKING", P.CODEX_CLI), ("MINOR", P.AGY_CLI))),
    ("one block and a MATERIAL", (("BLOCKING", P.CODEX_CLI), ("MATERIAL", P.AGY_CLI))),
    (
        "two blocks and a NONE",
        (("BLOCKING", P.CODEX_CLI), ("BLOCKING", P.AGY_CLI), ("NONE", P.GROK_CLI)),
    ),
)


def _facts(answers: list[RoleAnswer]) -> tuple[object, ...]:
    """What a duplicate answer must not change: the decision, the veto and the unit counts."""
    result = outcome(answers)
    found = quorum(answers)
    veto = ens.risk_veto(found)
    risk_units = ens.voting_units(found.risks)
    side_units = ens.voting_units(found.sides)
    relief = [answer for answer in answers if answer.request_id == veto.relieved_by]
    return (
        result.kind,
        result.action,
        result.source,
        veto.vetoed,
        sorted({FAMILY_OF[answer.provider].value for answer in relief}),
        len(risk_units),
        len(side_units),
        [(unit.role, unit.family, unit.objection_level) for unit in risk_units],
        [(unit.role, unit.family) for unit in side_units],
    )


def scenario_duplicate_answers_change_neither_quorum_veto_nor_unit_count() -> None:
    for name, rows in _BASES:
        base = discussion(*(risk(provider, level) for level, provider in rows))
        families = {FAMILY_OF[provider] for _, provider in rows}
        base_quorum = quorum(base)
        assert len(ens.voting_units(base_quorum.risks)) == len(families) == len(rows), name
        assert len(ens.voting_units(base_quorum.sides)) == 2, name
        for copies in (1, 2, CHILDREN):
            duplicates = [
                child(answer.role, answer.provider, number, answer.answer)
                for answer in base
                if isinstance(answer.answer, AdvisorV1)
                for number in range(1, copies + 1)
            ]
            assert len(duplicates) == copies * (len(rows) + 2)
            crowded = [*base, *duplicates]
            assert _facts(crowded) == _facts(base), (name, copies)
            # Evidence is kept: every duplicate is a recorded vote and a member of its unit.
            assert len(outcome(crowded).votes) == len(outcome(base).votes) + len(duplicates)
            units = ens.voting_units(quorum(crowded).risks)
            assert [len(unit.members) for unit in units] == [copies + 1] * len(rows)
            # Removing the duplicates again gives the very bytes of the base.
            kept = [answer for answer in crowded if answer not in duplicates]
            assert outcome(kept).sha256() == outcome(base).sha256()


def _single_answer_cases() -> list[list[RoleAnswer]]:
    """Every discussion with at most one RISK answer per family, at every level (624 cases)."""
    cases = []
    for levels in itertools.product((None, *LEVELS), repeat=len(FAMILIES)):
        risks = [
            risk(provider, level)
            for provider, level in zip(FAMILIES, levels, strict=True)
            if level is not None
        ]
        if risks:
            cases.append(discussion(*risks))
    return cases


def scenario_one_answer_per_family_is_judged_as_v1() -> None:
    cases = _single_answer_cases()
    assert len(cases) == 5 ** len(FAMILIES) - 1
    relieved = 0
    for answers in cases:
        found = quorum(answers)
        expected = v1_veto(found)
        assert ens.risk_veto(found) == expected
        assert veto_of(list(reversed(answers))) == expected
        assert is_vetoed(outcome(answers)) == expected.vetoed
        assert len(ens.voting_units(found.risks)) == len(found.risks)
        assert [unit.members for unit in ens.voting_units(found.sides)] == [
            (item,) for item in found.sides
        ]
        relieved += expected.relieved_by is not None
    # The cases do reach a relief with two relieving families (where "first" and "last" differ).
    assert relieved > 0
    both = discussion(
        risk(P.CODEX_CLI, "BLOCKING"), risk(P.GROK_CLI, "MINOR"), risk(P.AGY_CLI, "NONE")
    )
    assert veto_of(both).relieved_by == risk(P.AGY_CLI, "NONE").request_id


def scenario_an_abstaining_child_relieves_nothing() -> None:
    """M38 with children: an ABSTAIN is absent, so it forms no unit and gives no relief."""
    block = risk(P.CODEX_CLI, "BLOCKING")
    abstain = role_answer(Role.RISK, P.AGY_CLI, advice("RISK", "ABSTAIN", "NONE"))
    answers = discussion(block, abstain)
    assert is_vetoed(outcome(answers))
    assert [unit.family for unit in ens.voting_units(quorum(answers).risks)] == [
        ProviderFamily.CHATGPT
    ]


def scenario_a_local_child_relieves_nothing() -> None:
    """M43 with children: the local model holds no RISK seat, so it forms no unit."""
    block = risk(P.CODEX_CLI, "BLOCKING")
    answers = discussion(block, risk(P.OLLAMA, "NONE"))
    assert is_vetoed(outcome(answers))
    assert [unit.family for unit in ens.voting_units(quorum(answers).risks)] == [
        ProviderFamily.CHATGPT
    ]


def scenario_a_child_of_an_older_pack_relieves_nothing() -> None:
    """M45 with children: an answer whose request named an older pack is never counted."""
    block = risk(P.CODEX_CLI, "BLOCKING")
    old = role_answer(Role.RISK, P.AGY_CLI, advice("RISK", "HOLD", "NONE"), pack_ref=OLD_PACK_REF)
    answers = discussion(block, old)
    assert is_vetoed(outcome(answers))
    assert [unit.family for unit in ens.voting_units(quorum(answers).risks)] == [
        ProviderFamily.CHATGPT
    ]


def scenario_children_never_replace_a_missing_seat() -> None:
    """M40 with children: FINAL + RISK + one BULL or BEAR, however many answers one role has."""
    risks = [risk(P.CODEX_CLI, "NONE", number) for number in range(1, CHILDREN + 1)]
    bulls = [
        child(Role.BULL, P.AGY_CLI, number, advice("BULL")) for number in range(1, CHILDREN + 1)
    ]
    final = role_answer(Role.FINAL, P.CLAUDE_CLI, ruling())
    for answers in ([*risks, final], [*bulls, final], [*risks, *bulls]):
        result = outcome(answers)
        assert result.kind is OutcomeKind.NO_DECISION
        assert result.reason is NoDecisionReason.AI_UNAVAILABLE
        assert ens.decide_quorum(answers, pack_ref=PACK_REF, symbol=SYMBOL) == NoDecision(
            NoDecisionReason.AI_UNAVAILABLE
        )
    whole = quorum([*risks, *bulls, final])
    assert (len(ens.voting_units(whole.risks)), len(ens.voting_units(whole.sides))) == (1, 1)
    assert is_moderators(outcome([*risks, *bulls, final]))


_CONTROLS: Final = (
    ("mixed family, U1", scenario_one_child_of_a_mixed_family_gives_no_relief, U1_MILDEST),
    ("mixed family, U2", scenario_one_child_of_a_mixed_family_gives_no_relief, U2_PER_ANSWER),
    ("100 children, U2", scenario_a_hundred_children_do_not_outvote_a_blocking, U2_PER_ANSWER),
    ("100 children, U4", scenario_a_hundred_children_do_not_outvote_a_blocking, U4_PER_CALL),
    (
        "100 children, M42",
        scenario_a_hundred_children_do_not_outvote_a_blocking,
        M42_VETO_IGNORED,
    ),
    (
        "duplicates, U3",
        scenario_duplicate_answers_change_neither_quorum_veto_nor_unit_count,
        U3_PER_BLOCKING_ANSWER,
    ),
    (
        "duplicates, U4",
        scenario_duplicate_answers_change_neither_quorum_veto_nor_unit_count,
        U4_PER_CALL,
    ),
    ("single answers, U5", scenario_one_answer_per_family_is_judged_as_v1, U5_LAST_RELIEF),
    ("single answers, M42", scenario_one_answer_per_family_is_judged_as_v1, M42_VETO_IGNORED),
    ("abstaining child, M38", scenario_an_abstaining_child_relieves_nothing, M38_ABSTAIN_COUNTED),
    ("local child, M43", scenario_a_local_child_relieves_nothing, M43_LOCAL_COUNTED),
    (
        "old-pack child, M45",
        scenario_a_child_of_an_older_pack_relieves_nothing,
        M45_OLD_PACK_COUNTED,
    ),
    ("missing seat, M40", scenario_children_never_replace_a_missing_seat, M40_QUORUM_REMOVED),
)


@pytest.mark.parametrize(
    ("scenario", "mutant"),
    [pytest.param(scenario, mutant, id=name) for name, scenario, mutant in _CONTROLS],
)
def test_the_control_passes_on_the_product_and_fails_on_its_mutant(
    scenario: Callable[[], None], mutant: Mutant, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario()
    _install(monkeypatch, *mutant)
    _bites(scenario)
    monkeypatch.undo()
    scenario()


def test_a_missing_or_repeated_anchor_is_never_a_mutant() -> None:
    with pytest.MonkeyPatch.context() as patch:
        for name, old in (
            ("risk_veto", "no such text"),
            ("risk_veto", "quorum"),
            ("no_such_function", "x"),
        ):
            with pytest.raises(MutantNotAppliedError):
                _install(patch, name, old, "y")
    with pytest.raises(pytest.fail.Exception, match="does not bite"):
        _bites(lambda: None)


# --- the fold itself ------------------------------------------------------------------------------


@pytest.mark.parametrize("first", LEVELS)
@pytest.mark.parametrize("second", LEVELS)
def test_a_unit_takes_the_most_severe_objection_of_its_members(first: str, second: str) -> None:
    members = [risk(P.AGY_CLI, first), risk(P.AGY_CLI, second, 1)]
    worst = max(first, second, key=LEVELS.index)
    for answers in (members, list(reversed(members))):
        (unit,) = ens.voting_units(answers)
        assert unit.objection_level is ObjectionLevel(worst)
        assert unit.relieving == (worst in {"NONE", "MINOR"})
        assert (unit.role, unit.family) == (Role.RISK, ProviderFamily.GEMINI)
        assert unit.members == tuple(sorted(members, key=lambda item: item.account_id))


def test_units_are_one_per_role_and_family_sorted_whatever_the_order() -> None:
    answers = [
        risk(P.GROK_CLI, "MINOR"),
        risk(P.CLAUDE_CLI, "NONE"),
        risk(P.ANTHROPIC_API, "MATERIAL"),
        role_answer(Role.BEAR, P.CLAUDE_CLI, advice("BEAR", "SHORT", "MINOR")),
        role_answer(Role.BULL, P.CLAUDE_CLI, advice("BULL")),
        child(Role.BULL, P.CLAUDE_CLI, 1, advice("BULL", "LONG", "MINOR")),
    ]
    expected = [
        (Role.BULL, ProviderFamily.CLAUDE, 2, ObjectionLevel.MINOR),
        (Role.BEAR, ProviderFamily.CLAUDE, 1, ObjectionLevel.MINOR),
        # Two providers of one family (claude_cli and anthropic_api) are one unit.
        (Role.RISK, ProviderFamily.CLAUDE, 2, ObjectionLevel.MATERIAL),
        (Role.RISK, ProviderFamily.GROK, 1, ObjectionLevel.MINOR),
    ]
    units = ens.voting_units(answers)
    assert [(u.role, u.family, len(u.members), u.objection_level) for u in units] == expected
    for order in itertools.permutations(answers):
        assert ens.voting_units(order) == units
    assert ens.voting_units([]) == ()


def test_the_fold_takes_counted_advisor_answers_only() -> None:
    final = role_answer(Role.FINAL, P.CLAUDE_CLI, ruling())
    missing = role_answer(Role.RISK, P.CODEX_CLI, None)
    for wrong in (final, missing, "risk"):
        with pytest.raises(TypeError):
            ens.voting_units([risk(P.AGY_CLI, "NONE"), wrong])  # type: ignore[list-item]
