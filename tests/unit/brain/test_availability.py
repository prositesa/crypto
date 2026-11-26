"""HO9-05 AAL table: the levels of a set of counted brain families and what each allows.

Every value is SYNTHETIC: the families and times are typed in here, and no provider is called.
``OperatingFacts.ai_available`` has one producer, the Phase 5 AI-health producer; this table only
maps counted families to a level (brain plan AMENDMENT SIMPLIFY-P9-20261126).

Each control runs ``trader_domain.brain_availability`` on concrete family sets and has at least
one NAMED MUTANT: the module's source with one exact text replaced, compiled as a module of its
own. The control holds on the real module and is RED on each of its mutants (lesson 81;
``KERNEL_MUTANTS``).

The scenarios: every level and what it allows; every external family counts and any two make
AI_FULL; the local model alone is AI_LOCAL_ONLY; entries exactly at AI_SINGLE and AI_FULL; an
inconsistent view or family set is a typed refusal; and the discussion engine (``debate.step``)
ending NO_DECISION AI_UNAVAILABLE under AI_NONE and AI_LOCAL_ONLY with seat states taken from the
same view.
"""

from __future__ import annotations

import ast
import itertools
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Any, Final

import pytest

from tests.unit.brain.discussion_builders import (
    CLIM,
    SUBJECT,
    W_CLIM,
    equal_weights,
    forecast,
    probs,
)
from tests.unit.brain.pack_builders import AS_OF_MS, CYCLE
from trader.agent.brain.debate import Ended, Episode, Marks, Pending, step
from trader_domain import brain_availability
from trader_domain.brain_catalog import (
    API_KEY_PROVIDERS,
    FAMILY_OF,
    ProviderFamily,
    ProviderId,
    Role,
)
from trader_domain.brain_ensemble import (
    DEFAULT_ROUTING,
    SECOND_MS,
    Candidate,
    DebateCounters,
    NoDecisionReason,
    OutcomeKind,
    SeatState,
    candidate_gate,
    pool,
)
from trader_domain.brain_pack import PackSession
from trader_domain.market_quality import VerdictStatus

if TYPE_CHECKING:
    from collections.abc import Callable

P = ProviderId
F = ProviderFamily
T0: Final = 1_728_000_000_000_000_000
"""A synthetic UTC time in nanoseconds."""
EXTERNAL_FAMILIES: Final = tuple(family for family in ProviderFamily if family is not F.LOCAL)
"""Every external family: any ``ProviderFamily`` other than LOCAL."""


def view(k: ModuleType, *families: ProviderFamily) -> Any:
    return k.AalView.of(frozenset(families), as_of_utc_ns=T0)


def refused(call: Callable[[], object]) -> str | None:
    """The code of the typed AAL refusal ``call`` raised (of any module's class), else None."""
    try:
        call()
    except ValueError as error:
        code = getattr(error, "code", None)
        if type(error).__name__ != "AvailabilityRefusedError" or not isinstance(code, str):
            raise
        return code
    return None


# --- the controls, each with its named mutants ----------------------------------------------------


def every_level_and_what_it_allows(k: ModuleType) -> bool:
    """GLOSSARY 2.4 row by row: the level, entries, management and the counted families."""
    expected = (
        ((), "AI_NONE", "GUARD_ONLY"),
        ((F.LOCAL,), "AI_LOCAL_ONLY", "REDUCE_ONLY"),
        ((F.CLAUDE,), "AI_SINGLE", "FULL"),
        ((F.CLAUDE, F.LOCAL), "AI_SINGLE", "FULL"),
        ((F.CLAUDE, F.CHATGPT), "AI_FULL", "FULL"),
    )
    checks: list[bool] = []
    for families, level, management in expected:
        got = view(k, *families)
        entries = level in {"AI_SINGLE", "AI_FULL"}
        checks.append(
            (got.level.value, got.management.value, got.entries_allowed)
            == (level, management, entries)
            and got.ready_families == frozenset(families)
            and got.as_of_utc_ns == T0
        )
    return all(checks)


def every_external_family_counts(k: ModuleType) -> bool:
    """Each external family alone is AI_SINGLE, any two AI_FULL; every family has a provider."""
    checks: list[bool] = [{FAMILY_OF[provider] for provider in ProviderId} == set(ProviderFamily)]
    for family in EXTERNAL_FAMILIES:
        alone = view(k, family)
        checks.append(alone.level.value == "AI_SINGLE" and alone.ready_families == {family})
    for first, second in itertools.combinations(EXTERNAL_FAMILIES, 2):
        checks.append(view(k, first, second).level.value == "AI_FULL")
    checks.append(view(k, *ProviderFamily).level.value == "AI_FULL")
    return all(checks)


def the_local_model_alone_is_local_only(k: ModuleType) -> bool:
    local = view(k, F.LOCAL)
    with_claude = view(k, F.LOCAL, F.CLAUDE)
    return bool(
        local.level.value == "AI_LOCAL_ONLY"
        and local.entries_allowed is False
        and with_claude.level.value == "AI_SINGLE"
        and with_claude.ready_families == {F.LOCAL, F.CLAUDE}
    )


def entries_are_allowed_exactly_at_single_and_full(k: ModuleType) -> bool:
    families = {
        "AI_NONE": (),
        "AI_LOCAL_ONLY": (F.LOCAL,),
        "AI_SINGLE": (F.KIMI,),
        "AI_FULL": (F.GROK, F.COPILOT),
    }
    views = {name: view(k, *value) for name, value in families.items()}
    return bool(
        all(views[name].level.value == name for name in families)
        and {name: value.entries_allowed for name, value in views.items()}
        == {"AI_NONE": False, "AI_LOCAL_ONLY": False, "AI_SINGLE": True, "AI_FULL": True}
    )


def an_inconsistent_view_or_family_set_is_refused(k: ModuleType) -> bool:
    def built(level: str, entries: bool, management: str) -> Callable[[], object]:
        return lambda: k.AalView(
            level=k.AalLevel(level),
            ready_families=frozenset(),
            entries_allowed=entries,
            management=k.AalManagement(management),
            as_of_utc_ns=T0,
        )

    views = (
        refused(built("AI_FULL", entries=True, management="FULL")),
        refused(built("AI_NONE", entries=True, management="GUARD_ONLY")),
        refused(built("AI_NONE", entries=False, management="FULL")),
        refused(lambda: k.AalView.of(frozenset(), as_of_utc_ns=-1)),
        refused(lambda: k.AalView.of(frozenset(), as_of_utc_ns=float(T0))),
    )
    families = (
        refused(lambda: k.level_of({F.CLAUDE})),
        refused(lambda: k.level_of(frozenset({"claude"}))),
        refused(lambda: k.level_of(None)),
    )
    healthy = refused(built("AI_NONE", entries=False, management="GUARD_ONLY"))
    return (
        views == ("AAL_VIEW_REFUSED",) * 5
        and families == ("AAL_VIEW_REFUSED",) * 3
        and healthy is None
    )


# --- the cross-check with the discussion engine ---------------------------------------------------


def _episode() -> Episode:
    members = (P.CLAUDE_CLI, P.AGY_CLI)
    entries = [forecast(provider, probs(6, 2, 2)) for provider in members]
    pooled = pool(entries, equal_weights(*members), CLIM, W_CLIM, subject=SUBJECT)
    counters = DebateCounters(now_ms=AS_OF_MS, started_today=0)
    verdict = candidate_gate(pooled, VerdictStatus.PASS, PackSession.CONTINUOUS, counters)
    assert isinstance(verdict, Candidate)
    return Episode(CYCLE, verdict, pooled, None, AS_OF_MS + 900 * SECOND_MS)


EPISODE: Final = _episode()
NOW_MS: Final = AS_OF_MS + 400 * SECOND_MS
STILL: Final = Marks(Decimal(67000), Decimal(67000), Decimal("0.004"))


def seat_states(aal: Any) -> dict[ProviderId, SeatState]:
    """The routing states of the same view: a provider is READY when its family counts."""
    return {
        provider: SeatState(
            ready=provider not in API_KEY_PROVIDERS and FAMILY_OF[provider] in aal.ready_families
        )
        for provider in ProviderId
    }


def the_discussion_ends_ai_unavailable_exactly_when_no_entry_is_allowed(k: ModuleType) -> bool:
    """No decision is invented: under AI_NONE and AI_LOCAL_ONLY the engine calls no brain and ends
    NO_DECISION AI_UNAVAILABLE; under AI_FULL it seats BULL and BEAR."""
    checks: list[bool] = []
    cases = (
        ((), "AI_NONE"),
        ((F.LOCAL,), "AI_LOCAL_ONLY"),
        ((F.CLAUDE, F.CHATGPT), "AI_FULL"),
    )
    for families, level in cases:
        aal = view(k, *families)
        result = step(
            EPISODE,
            routing=DEFAULT_ROUTING,
            states=seat_states(aal),
            calls=(),
            answers=(),
            now_ms=NOW_MS,
            marks=STILL,
        )
        unavailable = (
            isinstance(result, Ended)
            and result.outcome.kind is OutcomeKind.NO_DECISION
            and result.outcome.reason is NoDecisionReason.AI_UNAVAILABLE
        )
        seated = isinstance(result, Pending) and {order.call.role for order in result.orders} == {
            Role.BULL,
            Role.BEAR,
        }
        checks.append(
            aal.level.value == level
            and aal.entries_allowed is (not unavailable)
            and seated is (not unavailable)
        )
    return all(checks)


# --- the mutants ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Mutant:
    """One exact source replacement and the control it must turn RED."""

    name: str
    control: Callable[[ModuleType], bool]
    old: str
    new: str


_EXTERNAL = "external = _families(families) - {ProviderFamily.LOCAL}"

KERNEL_MUTANTS: Final = (
    Mutant(
        "one external family is AI_FULL",
        every_level_and_what_it_allows,
        "FULL_FAMILIES: Final = 2",
        "FULL_FAMILIES: Final = 1",
    ),
    Mutant(
        "local-only management is FULL",
        every_level_and_what_it_allows,
        "AalLevel.AI_LOCAL_ONLY: AalManagement.REDUCE_ONLY,",
        "AalLevel.AI_LOCAL_ONLY: AalManagement.FULL,",
    ),
    Mutant(
        "only the M5 example families (Claude, ChatGPT, Gemini) are external",
        every_external_family_counts,
        _EXTERNAL,
        "external = _families(families) & "
        "{ProviderFamily.CLAUDE, ProviderFamily.CHATGPT, ProviderFamily.GEMINI}",
    ),
    Mutant(
        "the local family counts as external",
        the_local_model_alone_is_local_only,
        _EXTERNAL,
        "external = _families(families)",
    ),
    Mutant(
        "the local family counts as external, seen by the discussion engine",
        the_discussion_ends_ai_unavailable_exactly_when_no_entry_is_allowed,
        _EXTERNAL,
        "external = _families(families)",
    ),
    Mutant(
        "AI_LOCAL_ONLY allows entries",
        entries_are_allowed_exactly_at_single_and_full,
        "frozenset({AalLevel.AI_FULL, AalLevel.AI_SINGLE})",
        "frozenset({AalLevel.AI_FULL, AalLevel.AI_SINGLE, AalLevel.AI_LOCAL_ONLY})",
    ),
    Mutant(
        "a view whose level is not its families' level is accepted",
        an_inconsistent_view_or_family_set_is_refused,
        "    if view.level is not level_of(view.ready_families):\n"
        "        raise AvailabilityRefusedError(code)\n",
        "    level_of(view.ready_families)\n",
    ),
    Mutant(
        "a view whose entries are not its level's is accepted",
        an_inconsistent_view_or_family_set_is_refused,
        "    if view.entries_allowed is not (view.level in ENTRY_LEVELS):\n"
        "        raise AvailabilityRefusedError(code)\n",
        "",
    ),
    Mutant(
        "a family set that is not a frozenset is accepted",
        an_inconsistent_view_or_family_set_is_refused,
        "if type(value) is not frozenset or any(",
        "if any(",
    ),
)
KERNEL_CONTROLS: Final = (
    every_level_and_what_it_allows,
    every_external_family_counts,
    the_local_model_alone_is_local_only,
    entries_are_allowed_exactly_at_single_and_full,
    an_inconsistent_view_or_family_set_is_refused,
    the_discussion_ends_ai_unavailable_exactly_when_no_entry_is_allowed,
)
KERNEL_SOURCE: Final = Path(brain_availability.__file__).read_text(encoding="utf-8")


def mutated(source: str, mutant: Mutant, name: str) -> ModuleType:
    """``source`` with the mutant's one replacement, as a module of its own."""
    assert source.count(mutant.old) == 1, mutant.name
    module = ModuleType(name)
    code = compile(source.replace(mutant.old, mutant.new), f"{name}.py", "exec")
    sys.modules[name] = module  # dataclasses resolve annotations through it
    try:
        exec(code, module.__dict__)  # noqa: S102 - the project's own source with one text changed.
    finally:
        del sys.modules[name]
    return module


def survives(control: Callable[[ModuleType], bool], module: ModuleType) -> bool:
    """True when ``control`` still holds; a mutant that crashes the control turns it RED too."""
    try:
        return control(module) is True
    except Exception:  # noqa: BLE001 - any failure of the control on a mutant is RED.
        return False


@pytest.mark.parametrize("mutant", KERNEL_MUTANTS, ids=[mutant.name for mutant in KERNEL_MUTANTS])
def test_each_kernel_control_holds_and_its_named_mutant_turns_it_red(mutant: Mutant) -> None:
    assert mutant.control(brain_availability) is True
    assert not survives(mutant.control, mutated(KERNEL_SOURCE, mutant, "aal_kernel_mutant"))


def test_every_control_has_a_mutant_and_every_mutant_a_name_of_its_own() -> None:
    assert {mutant.control for mutant in KERNEL_MUTANTS} == set(KERNEL_CONTROLS)
    names = [mutant.name for mutant in KERNEL_MUTANTS]
    assert len(set(names)) == len(names)


def test_an_unchanged_recompiled_kernel_holds_every_control() -> None:
    same = Mutant("none", every_level_and_what_it_allows, _EXTERNAL, _EXTERNAL)
    module = mutated(KERNEL_SOURCE, same, "aal_kernel_same")
    assert [control(module) for control in KERNEL_CONTROLS] == [True] * len(KERNEL_CONTROLS)


# --- the module's edges ---------------------------------------------------------------------------


def imported(source: str) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            names.add(node.module)
        elif isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
    return names


def test_the_table_reads_no_journal_clock_or_setting_and_produces_no_ai_available() -> None:
    loaded = imported(KERNEL_SOURCE)
    stdlib = {"collections.abc", "dataclasses", "enum", "types", "typing"}
    assert all(name in stdlib or name.startswith("trader_domain.") for name in loaded), loaded
    assert "trader_domain.clock" not in loaded
    assert "now_utc_ns" not in KERNEL_SOURCE
    # One ai_available source (AMENDMENT SIMPLIFY-P9-20261126): the AI-health producer.
    assert not hasattr(brain_availability, "ai_available")
    assert not hasattr(brain_availability, "aal_view")
