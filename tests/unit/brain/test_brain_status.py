"""The five M§80 statuses and what each parsed CLI state points to (brain plan B1, B5-B7).

Every table here is typed in from master prompt M§80, GLOSSARY 2.5 and the brain plan, never
read back from ``trader_domain.brain_status``. The corpus test is the proposed Phase 7/8 exit
check ``m80_statuses_mapped``: every classified Claude and Gemini outcome of S01-S26 points to
exactly one status or keeps the shown one, and a text in no table is Error, never a guessed Rate
Limited or Authentication Required. A probe never shows Connected; a passing canary does.
"""

from typing import Final

import pytest

from tests.unit.brain.cli_fixtures import FIXTURES, Fixture, evaluate, load
from trader_domain.brain_canary import CanaryFault, parse_canary
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_records import ProviderBookState
from trader_domain.brain_status import (
    BOOK_DISPLAY,
    DISPLAY_WORDS,
    EFFECT_DISPLAY,
    ProviderDisplay,
    book_display,
    canary_display,
    outcome_display,
    probe_display,
)
from trader_domain.brain_wire import BrainReason, ProviderStatusReport, StateEffect

_D = ProviderDisplay
_R = BrainReason
_S = ProviderBookState
CONNECTED, AUTH, UNAVAILABLE, LIMITED, ERROR = (
    _D.CONNECTED,
    _D.AUTH_REQUIRED,
    _D.UNAVAILABLE,
    _D.RATE_LIMITED,
    _D.ERROR,
)
ACCOUNT: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"
TREE: Final = "a" * 64
OBSERVED_NS: Final = 1_792_000_000_000_000_000
NONCE: Final = "c4n4ry-7f3a9e"

# master prompt M§80, quoted: "Connected / Authentication Required / Unavailable / Rate Limited /
# Error"; GLOSSARY 2.5: "CONNECTED, AUTH_REQUIRED, UNAVAILABLE, RATE_LIMITED, ERROR".
M80_WORDS: Final = (
    ("CONNECTED", "Connected"),
    ("AUTH_REQUIRED", "Authentication Required"),
    ("UNAVAILABLE", "Unavailable"),
    ("RATE_LIMITED", "Rate Limited"),
    ("ERROR", "Error"),
)

# Brain plan B7, quoted: "OK = Connected; QUOTA = Rate Limited; SIGN_IN_NEEDED = Authentication
# Required; DISABLED, NOT_INSTALLED, UNAVAILABLE and CHECKING = Unavailable; ERROR = Error".
B7_TILES: Final = {
    _S.OK: CONNECTED,
    _S.QUOTA: LIMITED,
    _S.SIGN_IN_NEEDED: AUTH,
    _S.DISABLED: UNAVAILABLE,
    _S.NOT_INSTALLED: UNAVAILABLE,
    _S.UNAVAILABLE: UNAVAILABLE,
    _S.CHECKING: UNAVAILABLE,
    _S.ERROR: ERROR,
}
# The book states B7 names no tile for, by GLOSSARY 2.5 (WARN is CONNECTED with a flag, a login
# in progress is the AUTH_REQUIRED that asked for it, an unverified provider is UNAVAILABLE).
GLOSSARY_TILES: Final = {_S.OK_WARN: CONNECTED, _S.SIGNING_IN: AUTH, _S.NEW: UNAVAILABLE}

# Every PROV.* reason: the status its B1 state effect points to; None keeps the shown status.
REASON_DISPLAY: Final[dict[BrainReason, ProviderDisplay | None]] = {
    _R.DISABLED: None,
    _R.TERMS_BLOCKED: UNAVAILABLE,
    _R.NOT_SIGNED_IN: AUTH,
    _R.SIGN_IN_IN_PROGRESS: None,
    _R.AUTH_METHOD_REFUSED: UNAVAILABLE,
    _R.ACCOUNT_BLOCKED: UNAVAILABLE,
    _R.QUOTA_EXHAUSTED: LIMITED,
    _R.PACING_DEFERRED: None,
    _R.SLOT_BUSY: None,
    _R.SERVER_THROTTLED: ERROR,
    _R.OVERLOADED: ERROR,
    _R.TIMEOUT: ERROR,
    _R.CANCELLED: None,
    _R.SPAWN_FAILED: ERROR,
    _R.VERSION_MISMATCH: UNAVAILABLE,
    _R.MODEL_REJECTED: UNAVAILABLE,
    _R.SANDBOX_UNAVAILABLE: UNAVAILABLE,
    _R.NETWORK_UNREACHABLE: ERROR,
    _R.RESOURCE_LIMIT: ERROR,
    _R.DEADLINE_TOO_SHORT: None,
    _R.CLI_ERROR: ERROR,
    _R.LOCKDOWN_VIOLATION: UNAVAILABLE,
    _R.OUTPUT_TOO_LARGE: None,
    _R.INVALID_OUTPUT: None,
    _R.AMBIGUOUS_OUTPUT: None,
    _R.UNGROUNDED_OUTPUT: None,
    _R.STALE_RESPONSE: None,
    _R.SECRET_IN_PROMPT: None,
    _R.PROMPT_TOO_LARGE: None,
    _R.LATE: None,
}

# The S01-S26 cells of the two providers that are a call, a live-stop watch or a model check.
CORPUS_DISPLAY: Final[dict[tuple[ProviderId, str], ProviderDisplay | None]] = {
    **{
        (ProviderId.CLAUDE_CLI, scenario): shown
        for scenario, shown in {
            "S01": CONNECTED,
            "S02": None,
            "S03": ERROR,
            "S04": ERROR,
            "S05": ERROR,
            "S06": None,
            "S07": ERROR,
            "S08": None,
            "S09": UNAVAILABLE,
            "S10": AUTH,
            "S12": UNAVAILABLE,
            "S13": LIMITED,
            "S14": LIMITED,
            "S15": ERROR,
            "S16": UNAVAILABLE,
            "S17": ERROR,
            "S18": ERROR,
            "S19": None,
            "S20": ERROR,
            "S21": None,
            "S22": ERROR,
            "S23": ERROR,
            "S24": ERROR,
            "S26": ERROR,
        }.items()
    },
    **{
        (ProviderId.AGY_CLI, scenario): shown
        for scenario, shown in {
            "S01": CONNECTED,
            "S02": None,
            "S03": ERROR,
            "S04": ERROR,
            "S05": ERROR,
            "S06": None,
            "S07": ERROR,
            "S08": None,
            "S09": CONNECTED,
            "S10": AUTH,
            "S11": AUTH,
            "S13": ERROR,
            "S14": ERROR,
            "S15": ERROR,
            "S16": UNAVAILABLE,
            "S17": ERROR,
            "S18": ERROR,
            "S19": None,
            "S20": ERROR,
            "S21": None,
            "S22": ERROR,
            "S23": ERROR,
            "S24": ERROR,
            "S26": ERROR,
        }.items()
    },
}
OUTCOME_KINDS: Final = frozenset({"call", "watch", "model"})


def _outcome_fixtures() -> list[Fixture]:
    found = [
        load(path)
        for provider in (ProviderId.CLAUDE_CLI, ProviderId.AGY_CLI)
        for path in sorted((FIXTURES / provider.value).glob("s*.json"))
    ]
    return [fixture for fixture in found if fixture.kind in OUTCOME_KINDS]


OUTCOME_FIXTURES: Final = _outcome_fixtures()


def _report(
    *,
    installed: bool = True,
    version_ok: bool | None = True,
    signed_in: bool | None = True,
    reason: BrainReason | None = None,
    auth_method: str | None = "claude.ai",
    cli_version: str | None = "2.1.292",
) -> ProviderStatusReport:
    return ProviderStatusReport(
        provider_id=ProviderId.CLAUDE_CLI,
        account_id=ACCOUNT,
        installed=installed,
        cli_version=cli_version if installed else None,
        tree_sha256=TREE if installed else None,
        version_ok=version_ok,
        signed_in=signed_in,
        auth_method=auth_method,
        reason=reason,
        observed_utc_ns=OBSERVED_NS,
    )


# --- the vocabulary -------------------------------------------------------------------------------


def test_the_five_statuses_and_their_m80_words() -> None:
    assert [(status.value, DISPLAY_WORDS[status]) for status in ProviderDisplay] == list(M80_WORDS)
    assert set(DISPLAY_WORDS) == set(ProviderDisplay)


def test_the_tables_cannot_be_changed_in_place() -> None:
    with pytest.raises(TypeError):
        BOOK_DISPLAY[_S.QUOTA] = ERROR  # type: ignore[index]
    with pytest.raises(TypeError):
        EFFECT_DISPLAY[StateEffect.QUOTA] = ERROR  # type: ignore[index]


# --- the provider book's tile (B7) ----------------------------------------------------------------


def test_every_book_state_has_exactly_the_tile_of_b7_or_the_glossary() -> None:
    expected = {**B7_TILES, **GLOSSARY_TILES}
    assert set(expected) == set(ProviderBookState)
    assert not set(B7_TILES) & set(GLOSSARY_TILES)
    for state in ProviderBookState:
        assert book_display(state) is expected[state], state


def test_only_ok_and_ok_warn_are_connected() -> None:
    connected = {state for state in ProviderBookState if book_display(state) is CONNECTED}
    assert connected == {_S.OK, _S.OK_WARN}


# --- one classified outcome -----------------------------------------------------------------------


def test_an_answer_is_connected() -> None:
    assert outcome_display(None) is CONNECTED


def test_every_reason_points_to_the_status_of_its_state_effect() -> None:
    assert set(REASON_DISPLAY) == set(BrainReason)
    for reason, shown in REASON_DISPLAY.items():
        assert outcome_display(reason) is shown, reason


def test_the_state_effects_point_to_one_status_each_and_none_keeps_it() -> None:
    assert dict(EFFECT_DISPLAY) == {
        StateEffect.QUOTA: LIMITED,
        StateEffect.SIGN_IN_NEEDED: AUTH,
        StateEffect.DISABLE: UNAVAILABLE,
        StateEffect.FAULT: ERROR,
        StateEffect.NONE: None,
    }


def test_a_throttle_is_never_rate_limited_and_only_quota_is() -> None:
    """Mutation M31's display side: a server throttle or an overload is an Error, not a limit."""
    limited = {reason for reason in BrainReason if outcome_display(reason) is LIMITED}
    assert limited == {_R.QUOTA_EXHAUSTED}
    assert outcome_display(_R.SERVER_THROTTLED) is ERROR
    assert outcome_display(_R.OVERLOADED) is ERROR


@pytest.mark.parametrize(
    "fixture", OUTCOME_FIXTURES, ids=lambda fixture: f"{fixture.provider.value}/{fixture.path.stem}"
)
def test_every_classified_claude_and_agy_outcome_maps_to_its_status(fixture: Fixture) -> None:
    """Proposed exit check ``m80_statuses_mapped`` over the S01-S26 corpus."""
    reason = evaluate(fixture).reason
    shown = outcome_display(None if reason is None else BrainReason(reason))
    assert shown is CORPUS_DISPLAY[(fixture.provider, fixture.scenario)]


def test_the_corpus_table_covers_every_outcome_cell() -> None:
    cells = {(fixture.provider, fixture.scenario) for fixture in OUTCOME_FIXTURES}
    assert cells == set(CORPUS_DISPLAY)


def test_an_unknown_text_is_an_error_never_a_guessed_limit_or_sign_in() -> None:
    """Brain plan B5: unknown is CLI_ERROR; agy's quota texts are uncaptured, so S13-S15 show
    Error, while Claude's DOC texts show Rate Limited (S13, S14) and its throttle Error (S15)."""
    for fixture in OUTCOME_FIXTURES:
        if evaluate(fixture).reason == _R.CLI_ERROR.value:
            assert CORPUS_DISPLAY[(fixture.provider, fixture.scenario)] is ERROR
    for scenario in ("S13", "S14", "S15"):
        assert CORPUS_DISPLAY[(ProviderId.AGY_CLI, scenario)] is ERROR


# --- the runner's probe -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("report", "shown"),
    [
        (_report(), UNAVAILABLE),
        (_report(signed_in=None, auth_method=None), UNAVAILABLE),
        (_report(signed_in=False, auth_method=None), AUTH),
        (_report(signed_in=False, auth_method=None, reason=_R.NOT_SIGNED_IN), AUTH),
        (_report(reason=_R.AUTH_METHOD_REFUSED, auth_method="api_key"), UNAVAILABLE),
        (_report(version_ok=False, reason=_R.VERSION_MISMATCH, cli_version="2.1.300"), UNAVAILABLE),
        (_report(version_ok=False, cli_version="2.1.300"), UNAVAILABLE),
        # A missing or refused CLI is Unavailable before any signed-out state is looked at.
        (
            _report(version_ok=False, signed_in=False, auth_method=None, cli_version="2.1.300"),
            UNAVAILABLE,
        ),
        (_report(installed=False, version_ok=None, signed_in=False, auth_method=None), UNAVAILABLE),
        (_report(signed_in=None, auth_method=None, reason=_R.CLI_ERROR), ERROR),
        (_report(reason=_R.QUOTA_EXHAUSTED), LIMITED),
        (_report(reason=_R.SLOT_BUSY), UNAVAILABLE),
        (
            _report(
                installed=False, version_ok=None, signed_in=None, auth_method=None, reason=None
            ),
            UNAVAILABLE,
        ),
        (
            _report(
                installed=False,
                version_ok=None,
                signed_in=None,
                auth_method=None,
                reason=_R.CLI_ERROR,
            ),
            ERROR,
        ),
    ],
)
def test_what_a_probe_points_to(report: ProviderStatusReport, shown: ProviderDisplay) -> None:
    assert probe_display(report) is shown


@pytest.mark.parametrize("reason", [None, *BrainReason])
def test_a_probe_alone_never_shows_connected(reason: BrainReason | None) -> None:
    """Brain plan B6: the status probe, then the canary; CHECKING is Unavailable until then."""
    for signed_in in (True, False, None):
        report = _report(signed_in=signed_in, reason=reason)
        assert probe_display(report) is not CONNECTED


# --- the canary -----------------------------------------------------------------------------------


def test_a_canary_that_answered_and_passed_is_connected() -> None:
    fault = parse_canary(f'{{"ok":true,"echo":"{NONCE}"}}', NONCE)
    assert canary_display(None, fault) is CONNECTED


@pytest.mark.parametrize("fault", list(CanaryFault))
def test_a_canary_answer_that_is_not_the_canary_keeps_the_status(fault: CanaryFault) -> None:
    assert canary_display(None, fault) is None


def test_a_wrong_canary_answer_is_never_connected() -> None:
    for text in (
        f'{{"ok":1,"echo":"{NONCE}"}}',
        f'{{"ok":true,"echo":"{NONCE}","x":1}}',
        '{"ok":true,"echo":"another"}',
    ):
        assert canary_display(None, parse_canary(text, NONCE)) is None


@pytest.mark.parametrize("reason", list(BrainReason))
def test_a_canary_that_abstained_points_to_its_outcome_status(reason: BrainReason) -> None:
    assert canary_display(reason, None) is REASON_DISPLAY[reason]


def test_an_abstention_has_no_canary_answer_to_fault() -> None:
    with pytest.raises(ValueError, match="no canary answer"):
        canary_display(_R.TIMEOUT, CanaryFault.FIELDS)
