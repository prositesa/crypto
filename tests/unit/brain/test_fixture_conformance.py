"""The CLI fixture corpus conforms to the brain plan (tasks B5 and B13): every cell, its
provenance, its outcome, and no secret.

The scenario matrix S01-S26 runs for every registered provider (Claude, Gemini, ChatGPT and Grok).
Every cell is a file
with its provenance (CAPTURED, DOC or SYNTHETIC) and its source; each provider has CAPTURED
S01, S02 and S10/S11 (the plan's rule; S12 may be SYNTHETIC with a reason). Each file runs through
the parsers and the classifier and must give the outcome it names, and its expected reason must be
the one ``MATRIX`` gives (typed in from the plan, never read back). No file may hold an e-mail
address, a uuid, a vendor object id, a cost figure of a capture or anything token-shaped (brain
plan B5: "Must NOT ship any unredacted transcript, any e-mail, or any token fragment").
"""

import hashlib
import json
import re
from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import pytest

from tests.unit.brain.cli_fixtures import (
    CONTROLS,
    FIXTURES,
    KINDS,
    MATRIX,
    NOT_APPLICABLE,
    PROVENANCES,
    PROVIDERS,
    REQUIRED_CAPTURED,
    SCENARIOS,
    Fixture,
    corpus,
    evaluate,
    expected_reason,
    fixture_paths,
    load,
    status_text,
)
from tests.unit.brain.owned_fault_fixture import observe_owned_fixture
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_cli import lockdown_fault
from trader_domain.brain_ids import cycle_id_of, request_id_of
from trader_domain.brain_specs import SPECS
from trader_domain.brain_wire import BrainCallResult, BrainReason, CallOutcome
from trader_harness.supervisor.attest_client import FaultReply
from trader_safebox.attestd.call_fault_execution import ExecutionHeldError

PATHS: Final = fixture_paths()
CAPTURE_DIRS: Final = {
    ProviderId.CLAUDE_CLI: "claude",
    ProviderId.AGY_CLI: "agy",
    ProviderId.CODEX_CLI: "codex",
    ProviderId.GROK_CLI: "grok",
}
ACCOUNT: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"
MODELS: Final = {
    ProviderId.CLAUDE_CLI: "sonnet",
    ProviderId.AGY_CLI: "gemini-3-pro",
    ProviderId.CODEX_CLI: "gpt-6-luna",
    ProviderId.GROK_CLI: "grok-4.7",
}
NS_PER_SECOND: Final = 1_000_000_000
LATENCY_MS: Final = 3150

# What a shipped fixture may never hold (brain plan B5 "Must NOT", section 3.5 redaction list).
FORBIDDEN_SHAPES: Final = {
    "e-mail": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "uuid": re.compile(
        r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
    ),
    "jwt": re.compile(r"eyJ[A-Za-z0-9_-]{5,}"),
    "prefixed token": re.compile(r"\b(?:sk-|gh[opsu]_|github_pat_|ya29\.|AIza|xai-)[A-Za-z0-9]"),
    "vendor object id": re.compile(r"\b(?:msg|req|toolu|srvtoolu)_[A-Za-z0-9]{12,}"),
    "long base64 run": re.compile(
        r"(?=[A-Za-z0-9_+/=-]*[0-9])(?=[A-Za-z0-9_+/=-]*[a-z])(?=[A-Za-z0-9_+/=-]*[A-Z])"
        r"[A-Za-z0-9_+/=-]{40,}"
    ),
    "signature value": re.compile(r'\\?"signature\\?"\s*:\s*\\?"(?!<redacted:signature>)'),
    "a captured cost figure": re.compile(r'(?:total_cost_usd|costUSD)\\?"\s*:\s*0\.\d'),
}


def _cells(fixtures: list[Fixture]) -> Counter[tuple[ProviderId, str]]:
    return Counter((fixture.provider, fixture.scenario) for fixture in fixtures)


def test_the_corpus_has_one_file_per_cell_and_nothing_else() -> None:
    fixtures = corpus()
    expected = {(provider, scenario) for provider in PROVIDERS for scenario in SCENARIOS}
    expected |= {(provider, control) for provider, ids in CONTROLS.items() for control in ids}
    cells = _cells(fixtures)
    assert set(cells) == expected
    assert [cell for cell, count in cells.items() if count > 1] == []
    assert len(PATHS) == len(expected) == 4 * 26 + 7


def test_the_matrix_has_s01_to_s26_for_every_provider() -> None:
    assert tuple(MATRIX) == SCENARIOS == tuple(f"S{n:02d}" for n in range(1, 27))
    assert all(title for title, *_ in MATRIX.values())


@pytest.mark.parametrize("path", PATHS, ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_a_file_sits_in_its_provider_folder_and_starts_with_its_scenario(path: Path) -> None:
    fixture = load(path)
    assert fixture.path.parent.name == fixture.provider.value
    assert fixture.path.name.startswith(f"{fixture.scenario.lower()}-")
    assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*\.json", fixture.path.name)


def test_every_cell_names_its_provenance_its_source_and_how_it_was_made() -> None:
    for fixture in corpus():
        assert fixture.provenance in PROVENANCES, fixture.path.name
        assert fixture.kind in KINDS, fixture.path.name
        assert len(fixture.title) >= 10, fixture.path.name
        assert len(fixture.source) >= 10, fixture.path.name
        assert len(fixture.derivation) >= 10, fixture.path.name
        if fixture.provenance == "CAPTURED":
            folder = CAPTURE_DIRS[fixture.provider]
            assert fixture.source.startswith(f".cache/brain-design/captures/{folder}/")
            assert re.search(
                r"\(sha256 [0-9a-f]{16}\.\.\., captured 2026-10-(?:15|24)\)", fixture.source
            )


@pytest.mark.parametrize("provider", PROVIDERS)
def test_every_provider_has_captured_s01_s02_and_s10_or_s11(provider: ProviderId) -> None:
    captured = {
        fixture.scenario
        for fixture in corpus()
        if fixture.provider is provider and fixture.provenance == "CAPTURED"
    }
    for alternatives in REQUIRED_CAPTURED:
        assert captured & set(alternatives), (provider, alternatives)


@pytest.mark.parametrize("provider", PROVIDERS)
def test_a_synthetic_version_mismatch_says_why_it_is_synthetic(provider: ProviderId) -> None:
    (fixture,) = [f for f in corpus() if f.provider is provider and f.scenario == "S12"]
    assert fixture.provenance in {"CAPTURED", "SYNTHETIC"}
    if fixture.provenance == "SYNTHETIC":
        assert "S12 may be SYNTHETIC" in f"{fixture.source} {fixture.derivation}"


def test_every_expected_reason_is_the_matrix_reason() -> None:
    for fixture in corpus():
        if fixture.scenario not in MATRIX:
            assert fixture.expect_reason is None, fixture.path.name  # a control: a clean pass
            continue
        expected = expected_reason(fixture.scenario, fixture.provider)
        if expected == NOT_APPLICABLE:
            assert fixture.kind == "not_applicable", fixture.path.name
            continue
        wanted = expected.value if isinstance(expected, BrainReason) else expected
        assert fixture.expect_reason == wanted, fixture.path.name


def test_only_the_cells_the_matrix_names_are_not_applicable_and_each_says_why() -> None:
    for fixture in corpus():
        is_na = fixture.kind == "not_applicable"
        named_na = (
            fixture.scenario in MATRIX
            and expected_reason(fixture.scenario, fixture.provider) == NOT_APPLICABLE
        )
        assert is_na == named_na, fixture.path.name
        assert (fixture.not_applicable is not None) == is_na, fixture.path.name
        if fixture.not_applicable is not None:
            assert len(fixture.not_applicable) >= 40


@pytest.mark.parametrize("path", PATHS, ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_every_fixture_gives_the_outcome_it_names(path: Path) -> None:
    fixture = load(path)
    if fixture.kind == "not_applicable":
        assert fixture.not_applicable
        return
    outcome = evaluate(fixture)
    assert outcome.reason == fixture.expect_reason
    assert outcome.detail_code == fixture.expect_detail
    assert outcome.quota_until_utc == fixture.expect_quota_until
    assert outcome.output_json == fixture.expect_output_json


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("codex_cli/k01-status-signed-in.json", None),
        ("codex_cli/s11-sign-in-needed-status.json", BrainReason.NOT_SIGNED_IN.value),
    ],
)
def test_a_codex_status_is_read_from_standard_error_as_the_runner_reads_it(
    name: str, reason: str | None
) -> None:
    """O2 case1 and case1b (CAPTURED): ``codex login status`` writes its state line on standard
    error and leaves standard output empty, and the runner parses standard error for
    ``StatusParser.CODEX_LOGIN_STATUS``. Mutants that turn this RED: ``evaluate`` reading
    standard output for Codex (CLI_ERROR on K01 and S11), or the line moved back to standard
    output in the fixture."""
    fixture = load(FIXTURES / name)
    assert (fixture.kind, fixture.provenance) == ("status", "CAPTURED")
    assert fixture.stdout == ""
    assert fixture.stderr.count("\n") == 1
    assert status_text(fixture) == fixture.stderr
    assert evaluate(fixture).reason == reason == fixture.expect_reason
    # The stream the runner does not read decides nothing: the same line on standard output is
    # no state line.
    moved = replace(fixture, stdout=fixture.stderr, stderr="")
    assert evaluate(moved).reason == BrainReason.CLI_ERROR.value


def test_every_other_status_is_read_from_standard_output() -> None:
    """Claude's and Grok's status commands stay parsed from standard output: each status fixture
    with its standard output moved to standard error loses the state it names. Mutant that turns
    this RED: ``status_text`` giving standard error for every provider."""
    others = [
        fixture
        for fixture in corpus()
        if fixture.kind == "status" and fixture.provider is not ProviderId.CODEX_CLI
    ]
    assert {fixture.provider for fixture in others} == {
        ProviderId.CLAUDE_CLI,
        ProviderId.GROK_CLI,
    }
    for fixture in others:
        assert fixture.stdout, fixture.path.name
        assert status_text(fixture) == fixture.stdout, fixture.path.name
        assert fixture.expect_reason != BrainReason.CLI_ERROR.value, fixture.path.name
        assert evaluate(fixture).reason == fixture.expect_reason, fixture.path.name
        moved = replace(fixture, stdout="", stderr=fixture.stdout)
        assert evaluate(moved).reason == BrainReason.CLI_ERROR.value, fixture.path.name


def test_an_answer_comes_only_with_no_reason_and_never_from_free_text() -> None:
    for fixture in corpus():
        if fixture.kind != "call":
            continue
        outcome = evaluate(fixture)
        assert (outcome.output_json is not None) == (outcome.reason is None), fixture.path.name


def _wire_result(fixture: Fixture) -> BrainCallResult:
    """The ``call.result`` the runner (task B6) would send for a call fixture."""
    outcome = evaluate(fixture)
    parse = outcome.parse
    assert parse is not None
    started = int(fixture.now_utc.timestamp()) * NS_PER_SECOND
    reason = None if outcome.reason is None else BrainReason(outcome.reason)
    answer = outcome.output_json
    cycle = cycle_id_of(started // 1_000_000)
    quota = None
    if outcome.quota_until_utc is not None:
        moment = datetime.strptime(outcome.quota_until_utc, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=UTC
        )
        quota = int(moment.timestamp()) * NS_PER_SECOND
    return BrainCallResult(
        request_id=request_id_of(cycle, Role.FORECASTER, fixture.provider, 0),
        outcome=CallOutcome.OK if reason is None else CallOutcome.ABSTAIN,
        reason=reason,
        detail_code=outcome.detail_code,
        provider_id=fixture.provider,
        account_id=ACCOUNT,
        model=MODELS[fixture.provider],
        model_reported=parse.model_reported,
        cli_version=SPECS[fixture.provider].version_pin,
        output_json=answer,
        output_sha256=None
        if answer is None
        else hashlib.sha256(answer.encode("utf-8")).hexdigest(),
        started_utc_ns=started,
        received_utc_ns=started + LATENCY_MS * 1_000_000,
        latency_ms=LATENCY_MS,
        usage=parse.usage,
        exit_code=fixture.exit_code,
        signal=fixture.signal,
        stderr_sha256=hashlib.sha256(fixture.stderr.encode("utf-8")).hexdigest(),
        quota_until_utc_ns=quota,
        lockdown_ok=lockdown_fault(SPECS[fixture.provider], parse) is None,
    )


@pytest.mark.parametrize("path", PATHS, ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_every_call_fixture_makes_a_valid_wire_result(path: Path) -> None:
    """The B5 outcome fits the B1 ``call.result`` invariants: OK carries the answer and its digest,
    ABSTAIN a reason and no answer, QUOTA alone a reset, a clean lockdown unless the reason is
    LOCKDOWN_VIOLATION."""
    fixture = load(path)
    if fixture.kind != "call":
        return
    result = _wire_result(fixture)
    assert (result.outcome is CallOutcome.OK) == (fixture.expect_reason is None)


def test_the_captured_streams_parse_without_a_fault() -> None:
    for fixture in corpus():
        if fixture.kind == "call" and fixture.provenance == "CAPTURED" and fixture.stdout:
            outcome = evaluate(fixture)
            assert outcome.parse is not None
            assert outcome.parse.fault is None, fixture.path.name


@pytest.mark.parametrize("name", sorted(FORBIDDEN_SHAPES))
def test_no_fixture_holds_an_email_a_token_an_id_or_a_cost(name: str) -> None:
    pattern = FORBIDDEN_SHAPES[name]
    files = [*PATHS, FIXTURES / "README.md"]
    hits = [
        (path.name, match[0][:24])
        for path in files
        for match in pattern.finditer(path.read_text(encoding="utf-8"))
    ]
    assert hits == []


def test_the_shape_checks_can_fail() -> None:
    """Each forbidden shape is found in a sample of what it forbids (the scan is not vacuous)."""
    samples = {
        "e-mail": "user@example.com",
        "uuid": "123e4567-e89b-12d3-a456-426614174000",
        "jwt": "eyJhbGciOiJIUzI1",
        "prefixed token": "sk-ant-oat01-abc",
        "vendor object id": "msg_011Cg4Y6L2qs2YTw3xGEG6hG",
        "long base64 run": "QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVphYmNkZWZnaGlqa2xt",
        "signature value": '"signature":"EqQBCkgIBxABGAIq',
        "a captured cost figure": '"total_cost_usd":0.005358',
    }
    assert set(samples) == set(FORBIDDEN_SHAPES)
    for name, sample in samples.items():
        assert FORBIDDEN_SHAPES[name].search(sample), name


def test_the_readme_names_the_cache_source_and_the_rules() -> None:
    text = (FIXTURES / "README.md").read_text(encoding="utf-8")
    for needed in (
        ".cache/brain-design/captures/claude/",
        ".cache/brain-design/captures/agy/",
        ".cache/brain-design/captures/codex/",
        ".cache/brain-design/captures/grok/",
        "CAPTURED",
        "SYNTHETIC",
        "redact",
        "tests never read `.cache`",
    ):
        assert needed in text, needed


def _owned_s09_path() -> Path:
    return FIXTURES / "grok_cli/s09-documented-tool-event.json"


def test_owned_s09_declares_synthetic_component_and_no_cli_result() -> None:
    fixture = load(_owned_s09_path())
    assert fixture.provider is ProviderId.GROK_CLI
    assert fixture.scenario == "S09"
    assert fixture.provenance == "SYNTHETIC"
    assert fixture.kind == "owned_tool_fault"
    assert fixture.exit_code is None
    assert fixture.signal is None
    assert fixture.stop is None
    assert fixture.expect_reason == "PROV.LOCKDOWN_VIOLATION"
    assert fixture.expect_detail == "tool_use:attestd_tool_event"
    assert fixture.expect_output_json is None
    assert fixture.expect_quota_until is None
    assert "UID1120/1134" in fixture.derivation
    assert "no vendor capture" in fixture.source


def test_owned_s09_observes_real_pipe_then_decodes_only_negative_data() -> None:
    fixture = load(_owned_s09_path())
    assert fixture.model is not None
    observed = observe_owned_fixture(fixture.stdout, fixture.model)
    assert observed.factory_opens == 1
    assert observed.control_eofs == 1
    assert observed.owner_finished
    assert type(observed.decoded) is FaultReply
    assert not hasattr(observed.decoded, "consume_for")
    assert observed.decoded.provider_id is ProviderId.GROK_CLI
    assert observed.decoded.model == fixture.model
    assert observed.decoded.code.value == "TOOL_EVENT"
    assert json.loads(observed.payload)["type"] == "call.fault"
    assert b"late clean" not in observed.payload
    assert b"fixture user" not in observed.payload


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("scenario", "S08"),
        ("provider", "codex_cli"),
        ("provenance", "CAPTURED"),
        ("input.exit_code", 0),
        ("input.signal", 9),
        ("input.stop", "cancelled"),
        ("input.model", "not-a-grok-model"),
        ("input.stderr_lines", ["controlled untrusted text"]),
    ],
)
def test_owned_kind_cannot_be_donated_to_another_cell_or_process_result(
    tmp_path: Path,
    field: str,
    value: object,
) -> None:
    raw = json.loads(_owned_s09_path().read_text(encoding="utf-8"))
    parent, separator, child = field.partition(".")
    if separator:
        raw[parent][child] = value
    else:
        raw[parent] = value
    path = tmp_path / "invalid-owned-cell.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises((AssertionError, ValueError)):
        load(path)


@pytest.mark.parametrize(
    "stdout",
    [
        '{"type":"result","answer":"clean"}\n',
        '{"metadata":{"type":"tool_call"}}\n',
        '{"text":"quoted tool_call"}\n',
        '{"type":"tool_ready"}\n',
        '{"type":\n',
    ],
    ids=["clean", "nested", "quoted", "unrelated", "invalid"],
)
def test_controlled_non_events_cannot_become_a_tool_fault(stdout: str) -> None:
    with pytest.raises(ExecutionHeldError, match="no completed bound tool observation"):
        observe_owned_fixture(stdout, "grok-4.7")


@pytest.mark.parametrize(
    ("reason", "detail", "quota", "answer"),
    [
        pytest.param(
            None,
            "donated:metadata",
            "2026-10-24T16:00:00Z",
            '{"not":"an observed answer"}',
            id="donated-answer-and-quota",
        ),
        pytest.param(
            "PROV.CLI_ERROR",
            "donated:failure",
            None,
            None,
            id="wrong-cli-failure",
        ),
    ],
)
def test_owned_s09_expected_metadata_cannot_choose_the_observed_outcome(
    reason: str | None,
    detail: str | None,
    quota: str | None,
    answer: str | None,
) -> None:
    original = load(_owned_s09_path())
    changed = replace(
        original,
        expect_reason=reason,
        expect_detail=detail,
        expect_quota_until=quota,
        expect_output_json=answer,
    )
    # Only expected metadata was changed; every input/context byte stays fixed.
    assert (
        replace(
            changed,
            expect_reason=original.expect_reason,
            expect_detail=original.expect_detail,
            expect_quota_until=original.expect_quota_until,
            expect_output_json=original.expect_output_json,
        )
        == original
    )
    actual = evaluate(changed)
    assert actual.reason == "PROV.LOCKDOWN_VIOLATION"
    assert actual.detail_code == "tool_use:attestd_tool_event"
    assert actual.quota_until_utc is None
    assert actual.output_json is None
    assert actual.parse is None
