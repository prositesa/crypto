"""Codex's half of the proposed Phase 7/8 exit check ``m80_statuses_mapped`` (brain plan B7, B13).

``test_brain_status.py`` maps the classified Claude and Gemini (agy) outcomes of S01-S26 to the
five M§80 statuses; this file maps ChatGPT (``codex_cli``) the same way and leaves that shared
file unchanged. Every call, watch or model fixture of ``tests/fixtures/brain/codex_cli`` is read
by ``cli_fixtures.load``, run through ``cli_fixtures.evaluate`` (the B5 code, as the runner of
task B6 runs it) and shown through ``brain_status.outcome_display``.

``CODEX_DISPLAY`` is typed in here, never read back from ``trader_domain.brain_status``. Each
cell's status follows from its reason in the ChatGPT column of the brain plan's S01-S26 matrix
(task B5), that reason's B1 state effect, and master prompt M§80 ("Connected / Authentication
Required / Unavailable / Rate Limited / Error") with GLOSSARY 2.5 and the B7 tile rule ("OK =
Connected; QUOTA = Rate Limited; SIGN_IN_NEEDED = Authentication Required; DISABLED ... =
Unavailable; ERROR = Error"): an answer is Connected, QUOTA Rate Limited, SIGN_IN_NEEDED
Authentication Required, DISABLE Unavailable, FAULT Error, and NONE keeps the shown status
(``None``). Codex has no watch cell (no live-stop prompt is captured). S11 (status) and S12
(version) are inputs of the L0/L1 probe (``test_provider_status_codex.py``), S25 is not
applicable, and K01 and K02 are the probe's controls: none of them is an outcome cell.

Codex S02 is CAPTURED with a schema-valid answer (``--output-schema`` constrained it), so the call
answered and shows Connected; whether that answer fits the prompt is core's grounding (B2), not a
provider status. No codex quota, throttle or overload text is captured (O2), so S13, S14, S15
and S17 are SYNTHETIC uncaptured texts classified CLI_ERROR: Error, never a guessed Rate Limited
(brain plan B5 evidence order; the display side of mutation M31).

Each control and one mutant that turns it RED (lesson 81); the last test executes every one:

* the cell census: S09 dropped from ``CODEX_DISPLAY`` (a cell with no typed status), or the S13
  fixture read as a status fixture (it leaves the outcome cells);
* every cell's status: S13 typed RATE_LIMITED in ``CODEX_DISPLAY``, or ``EFFECT_DISPLAY`` of
  ``trader_domain.brain_status`` pointing FAULT to RATE_LIMITED (every Error cell RED);
* the uncaptured quota, throttle and overload texts: the same FAULT mutant (S13, S14, S15 and
  S17 then show Rate Limited), or S13 typed RATE_LIMITED;
* the CLI_ERROR census: S13 typed RATE_LIMITED (its CLI_ERROR cell is then not Error);
* sign-in and disable: SIGN_IN_NEEDED pointed to Unavailable (S10 RED), DISABLE pointed to Error
  (S09 and S16 RED), and NONE pointed to Error (S06, S08, S19 and S21 RED).
"""

import dataclasses
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Final

import pytest

from tests.unit.brain.cli_fixtures import FIXTURES, Fixture, evaluate, load
from trader_domain import brain_status
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_status import ProviderDisplay, outcome_display
from trader_domain.brain_wire import BrainReason, StateEffect

_D = ProviderDisplay
CONNECTED, AUTH, UNAVAILABLE, LIMITED, ERROR = (
    _D.CONNECTED,
    _D.AUTH_REQUIRED,
    _D.UNAVAILABLE,
    _D.RATE_LIMITED,
    _D.ERROR,
)
CODEX: Final = ProviderId.CODEX_CLI
OUTCOME_KINDS: Final = frozenset({"call", "watch", "model"})

# Every codex outcome cell and the status it points to; None keeps the shown status. The comment
# names the cell's reason in the matrix's ChatGPT column and that reason's B1 state effect.
CODEX_DISPLAY: Final[Mapping[str, ProviderDisplay | None]] = MappingProxyType(
    {
        "S01": CONNECTED,  # an answer (CAPTURED case2-exec-success)
        "S02": CONNECTED,  # a schema-valid answer (CAPTURED case3-exec-schema-unsatisfiable)
        "S03": ERROR,  # CLI_ERROR, FAULT
        "S04": ERROR,  # CLI_ERROR, FAULT
        "S05": ERROR,  # CLI_ERROR, FAULT (an answer with a failing exit, M01)
        "S06": None,  # INVALID_OUTPUT, NONE
        "S07": ERROR,  # CLI_ERROR, FAULT
        "S08": None,  # AMBIGUOUS_OUTPUT, NONE
        "S09": UNAVAILABLE,  # LOCKDOWN_VIOLATION, DISABLE
        "S10": AUTH,  # NOT_SIGNED_IN, SIGN_IN_NEEDED (CAPTURED dead-token call)
        "S13": ERROR,  # CLI_ERROR, FAULT: uncaptured quota text with a reset
        "S14": ERROR,  # CLI_ERROR, FAULT: uncaptured quota text without a reset
        "S15": ERROR,  # CLI_ERROR, FAULT: uncaptured throttle text
        "S16": UNAVAILABLE,  # MODEL_REJECTED, DISABLE
        "S17": ERROR,  # CLI_ERROR, FAULT: uncaptured overload text
        "S18": ERROR,  # TIMEOUT, FAULT
        "S19": None,  # CANCELLED, NONE
        "S20": ERROR,  # RESOURCE_LIMIT, FAULT
        "S21": None,  # OUTPUT_TOO_LARGE, NONE
        "S22": ERROR,  # SPAWN_FAILED, FAULT
        "S23": ERROR,  # CLI_ERROR, FAULT (a crash by a signal)
        "S24": ERROR,  # CLI_ERROR, FAULT (CAPTURED invalid flag)
        "S26": ERROR,  # CLI_ERROR, FAULT (a text in no table)
    }
)
# The codex fixtures that are no outcome cell, and their kinds.
OTHER_KINDS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "K01": "status",
        "K02": "version",
        "S11": "status",
        "S12": "version",
        "S25": "not_applicable",
    }
)
# The cells the ChatGPT column gives CLI_ERROR, typed from the matrix.
CLI_ERROR_CELLS: Final = frozenset(
    {"S03", "S04", "S05", "S07", "S13", "S14", "S15", "S17", "S23", "S24", "S26"}
)
UNCAPTURED_LIMITS: Final = ("S13", "S14", "S15", "S17")
# The outcome cells per B1 state effect, typed for the executed mutants below.
FAULT_CELLS: Final = CLI_ERROR_CELLS | {"S18", "S20", "S22"}
DISABLE_CELLS: Final = frozenset({"S09", "S16"})
NONE_CELLS: Final = frozenset({"S06", "S08", "S19", "S21"})


def _codex_fixtures() -> tuple[Fixture, ...]:
    return tuple(load(path) for path in sorted((FIXTURES / CODEX.value).glob("*.json")))


CODEX_FIXTURES: Final = _codex_fixtures()
OUTCOME_FIXTURES: Final = tuple(
    fixture for fixture in CODEX_FIXTURES if fixture.kind in OUTCOME_KINDS
)


def _shown(fixture: Fixture) -> ProviderDisplay | None:
    """The status the classified outcome of one fixture points to (the subject)."""
    reason = evaluate(fixture).reason
    return outcome_display(None if reason is None else BrainReason(reason))


def _outcome_cells(fixtures: Sequence[Fixture]) -> set[str]:
    return {fixture.scenario for fixture in fixtures if fixture.kind in OUTCOME_KINDS}


def _other_kinds(fixtures: Sequence[Fixture]) -> dict[str, str]:
    return {
        fixture.scenario: fixture.kind for fixture in fixtures if fixture.kind not in OUTCOME_KINDS
    }


def _wrong_cells(
    table: Mapping[str, ProviderDisplay | None], fixtures: Sequence[Fixture]
) -> set[str]:
    """The outcome cells whose shown status is not the typed one, or that have none typed."""
    return {
        fixture.scenario
        for fixture in fixtures
        if fixture.kind in OUTCOME_KINDS
        and (fixture.scenario not in table or _shown(fixture) is not table[fixture.scenario])
    }


def _rate_limited(fixtures: Sequence[Fixture]) -> set[str]:
    return {
        fixture.scenario
        for fixture in fixtures
        if fixture.kind in OUTCOME_KINDS and _shown(fixture) is LIMITED
    }


def _cli_errors(fixtures: Sequence[Fixture]) -> set[str]:
    return {
        fixture.scenario
        for fixture in fixtures
        if fixture.kind in OUTCOME_KINDS and evaluate(fixture).reason == BrainReason.CLI_ERROR.value
    }


# --- the census -----------------------------------------------------------------------------------


def test_the_table_covers_exactly_the_evaluated_codex_cells() -> None:
    assert {fixture.provider for fixture in CODEX_FIXTURES} == {CODEX}
    assert len({fixture.scenario for fixture in CODEX_FIXTURES}) == len(CODEX_FIXTURES)
    assert _outcome_cells(CODEX_FIXTURES) == set(CODEX_DISPLAY)
    assert {fixture.scenario for fixture in OUTCOME_FIXTURES} == set(CODEX_DISPLAY)
    assert _other_kinds(CODEX_FIXTURES) == dict(OTHER_KINDS)


# --- one classified outcome per cell --------------------------------------------------------------


@pytest.mark.parametrize("fixture", OUTCOME_FIXTURES, ids=lambda fixture: fixture.path.stem)
def test_every_classified_codex_outcome_shows_its_typed_status(fixture: Fixture) -> None:
    """Proposed exit check ``m80_statuses_mapped``, the ChatGPT column of S01-S26."""
    assert _shown(fixture) is CODEX_DISPLAY[fixture.scenario]


def test_every_codex_cli_error_is_an_error_never_a_guess() -> None:
    """Brain plan B5: a text in no anchored table is CLI_ERROR, and CLI_ERROR is a FAULT."""
    assert _cli_errors(CODEX_FIXTURES) == CLI_ERROR_CELLS
    for scenario in sorted(CLI_ERROR_CELLS):
        assert CODEX_DISPLAY[scenario] is ERROR, scenario


def test_uncaptured_quota_throttle_and_overload_texts_show_error_never_rate_limited() -> None:
    """S13-S15 and S17 carry no captured codex text (O2): Error, never a guessed Rate Limited."""
    by_scenario = {fixture.scenario: fixture for fixture in OUTCOME_FIXTURES}
    for scenario in UNCAPTURED_LIMITS:
        fixture = by_scenario[scenario]
        assert fixture.provenance == "SYNTHETIC", scenario
        assert evaluate(fixture).reason == BrainReason.CLI_ERROR.value, scenario
        assert _shown(fixture) is ERROR, scenario
        assert CODEX_DISPLAY[scenario] is ERROR, scenario
    assert _rate_limited(CODEX_FIXTURES) == set()
    assert LIMITED not in CODEX_DISPLAY.values()


# --- the named mutants (lesson 81) ----------------------------------------------------------------


def test_each_control_turns_red_under_its_named_mutant(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each mutant runs the real subject on the real corpus; the healthy state is checked first."""
    assert _wrong_cells(CODEX_DISPLAY, CODEX_FIXTURES) == set()
    assert _rate_limited(CODEX_FIXTURES) == set()

    # Table mutants: S13 typed RATE_LIMITED; S09 dropped.
    s13_limited = {**CODEX_DISPLAY, "S13": LIMITED}
    assert _wrong_cells(s13_limited, CODEX_FIXTURES) == {"S13"}
    assert [cell for cell in sorted(CLI_ERROR_CELLS) if s13_limited[cell] is not ERROR] == ["S13"]
    assert LIMITED in s13_limited.values()
    without_s09 = {cell: shown for cell, shown in CODEX_DISPLAY.items() if cell != "S09"}
    assert _outcome_cells(CODEX_FIXTURES) - set(without_s09) == {"S09"}
    assert _wrong_cells(without_s09, CODEX_FIXTURES) == {"S09"}

    # Corpus mutant: the S13 fixture read as a status fixture leaves the outcome cells.
    s13_status = [
        dataclasses.replace(fixture, kind="status") if fixture.scenario == "S13" else fixture
        for fixture in CODEX_FIXTURES
    ]
    assert set(CODEX_DISPLAY) - _outcome_cells(s13_status) == {"S13"}
    assert set(_other_kinds(s13_status)) - set(OTHER_KINDS) == {"S13"}

    # Product mutants: outcome_display reads EFFECT_DISPLAY of brain_status at call time.
    original = brain_status.EFFECT_DISPLAY
    healthy = dict(original)
    mutants = (
        (StateEffect.FAULT, LIMITED, FAULT_CELLS),
        (StateEffect.SIGN_IN_NEEDED, UNAVAILABLE, frozenset({"S10"})),
        (StateEffect.DISABLE, ERROR, DISABLE_CELLS),
        (StateEffect.NONE, ERROR, NONE_CELLS),
    )
    for effect, shown, red in mutants:
        monkeypatch.setattr(
            brain_status, "EFFECT_DISPLAY", MappingProxyType({**healthy, effect: shown})
        )
        assert _wrong_cells(CODEX_DISPLAY, CODEX_FIXTURES) == red, effect
        if effect is StateEffect.FAULT:
            assert _rate_limited(CODEX_FIXTURES) == FAULT_CELLS
            assert set(UNCAPTURED_LIMITS) <= _rate_limited(CODEX_FIXTURES)
    monkeypatch.undo()
    assert brain_status.EFFECT_DISPLAY is original
    assert _wrong_cells(CODEX_DISPLAY, CODEX_FIXTURES) == set()
