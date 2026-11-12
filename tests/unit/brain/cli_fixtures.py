"""The CLI fixture corpus of task B5: its loader, the S01-S26 matrix and one evaluator.

The corpus lives in ``tests/fixtures/brain/<provider>/<scenario>-<slug>.json`` (README there): one
file per provider and scenario, each with its provenance (CAPTURED, DOC or SYNTHETIC), its source,
the input (what the CLI wrote and how its process ended) and the expected outcome. The runner's
fake CLIs of task B6 replay the same files.

``MATRIX`` is typed in here from the brain plan (task B5 and section 5.2), never read back from
the fixtures or the code: a fixture whose expected reason drifts from it fails the conformance test.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final

from tests.conftest import PROJECT_ROOT
from tests.unit.brain.owned_fault_fixture import observe_owned_fixture
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import (
    RunnerStop,
    StreamParse,
    classify,
    classify_attestd_tool_fault,
    live_stop_reason,
    parse_status,
    parse_stdout,
    version_reason,
)
from trader_domain.brain_specs import SPECS, StatusParser, model_accepted
from trader_domain.brain_wire import BrainReason

FIXTURES: Final = PROJECT_ROOT / "tests" / "fixtures" / "brain"
PROVIDERS: Final = (
    ProviderId.CLAUDE_CLI,
    ProviderId.AGY_CLI,
    ProviderId.CODEX_CLI,
    ProviderId.GROK_CLI,
)
SCENARIOS: Final = tuple(f"S{number:02d}" for number in range(1, 27))
CONTROLS: Final = {
    ProviderId.CLAUDE_CLI: ("K01", "K02"),
    ProviderId.AGY_CLI: ("K02",),
    ProviderId.CODEX_CLI: ("K01", "K02"),
    ProviderId.GROK_CLI: ("K01", "K02"),
}
PROVENANCES: Final = frozenset({"CAPTURED", "DOC", "SYNTHETIC"})
KINDS: Final = frozenset(
    {"call", "status", "version", "watch", "model", "not_applicable", "owned_tool_fault"}
)
TAIL_CHARS: Final = 8192
"""The runner keeps the last 8 KiB of each stream for ``classify`` (task B6)."""
NOT_APPLICABLE: Final = "N/A"

_R = BrainReason
# (title, Claude, Gemini, ChatGPT, Grok): independently typed reasons; None is an answer.
MATRIX: Final[
    dict[
        str,
        tuple[
            str,
            BrainReason | str | None,
            BrainReason | str | None,
            BrainReason | str | None,
            BrainReason | str | None,
        ],
    ]
] = {
    "S01": ("schema-valid answer", None, None, None, None),
    "S02": ("schema not satisfied", _R.INVALID_OUTPUT, _R.INVALID_OUTPUT, None, None),
    "S03": ("exit 0, empty output", _R.CLI_ERROR, _R.CLI_ERROR, _R.CLI_ERROR, _R.CLI_ERROR),
    "S04": ("exit 0 carrying a failure", _R.CLI_ERROR, _R.CLI_ERROR, _R.CLI_ERROR, _R.CLI_ERROR),
    "S05": (
        "an answer with a failing exit (M01)",
        _R.CLI_ERROR,
        _R.CLI_ERROR,
        _R.CLI_ERROR,
        _R.CLI_ERROR,
    ),
    "S06": (
        "answer only in free text (M04)",
        _R.INVALID_OUTPUT,
        _R.INVALID_OUTPUT,
        _R.INVALID_OUTPUT,
        _R.INVALID_OUTPUT,
    ),
    "S07": ("output cut in the middle", _R.CLI_ERROR, _R.CLI_ERROR, _R.CLI_ERROR, _R.CLI_ERROR),
    "S08": (
        "two final results",
        _R.AMBIGUOUS_OUTPUT,
        _R.AMBIGUOUS_OUTPUT,
        _R.AMBIGUOUS_OUTPUT,
        _R.AMBIGUOUS_OUTPUT,
    ),
    "S09": (
        "a tool enabled or requested",
        _R.LOCKDOWN_VIOLATION,
        None,
        _R.LOCKDOWN_VIOLATION,
        _R.LOCKDOWN_VIOLATION,
    ),
    "S10": (
        "sign-in needed, seen in a call",
        _R.NOT_SIGNED_IN,
        _R.NOT_SIGNED_IN,
        _R.NOT_SIGNED_IN,
        _R.CLI_ERROR,
    ),
    "S11": (
        "sign-in needed, status or live stop",
        _R.NOT_SIGNED_IN,
        _R.NOT_SIGNED_IN,
        _R.NOT_SIGNED_IN,
        _R.NOT_SIGNED_IN,
    ),
    "S12": (
        "version mismatch",
        _R.VERSION_MISMATCH,
        _R.VERSION_MISMATCH,
        _R.VERSION_MISMATCH,
        _R.VERSION_MISMATCH,
    ),
    "S13": (
        "usage limit with a reset",
        _R.QUOTA_EXHAUSTED,
        _R.CLI_ERROR,
        _R.CLI_ERROR,
        _R.CLI_ERROR,
    ),
    "S14": (
        "usage limit without a reset",
        _R.QUOTA_EXHAUSTED,
        _R.CLI_ERROR,
        _R.CLI_ERROR,
        _R.CLI_ERROR,
    ),
    "S15": (
        "server throttle, not the limit (M31)",
        _R.SERVER_THROTTLED,
        _R.CLI_ERROR,
        _R.CLI_ERROR,
        _R.CLI_ERROR,
    ),
    "S16": (
        "model id refused",
        _R.MODEL_REJECTED,
        _R.MODEL_REJECTED,
        _R.MODEL_REJECTED,
        _R.MODEL_REJECTED,
    ),
    "S17": ("overloaded", _R.OVERLOADED, _R.CLI_ERROR, _R.CLI_ERROR, _R.CLI_ERROR),
    "S18": ("the runner's deadline", _R.TIMEOUT, _R.TIMEOUT, _R.TIMEOUT, _R.TIMEOUT),
    "S19": ("cancelled by core", _R.CANCELLED, _R.CANCELLED, _R.CANCELLED, _R.CANCELLED),
    "S20": (
        "over the memory cap",
        _R.RESOURCE_LIMIT,
        _R.RESOURCE_LIMIT,
        _R.RESOURCE_LIMIT,
        _R.RESOURCE_LIMIT,
    ),
    "S21": (
        "over the output cap",
        _R.OUTPUT_TOO_LARGE,
        _R.OUTPUT_TOO_LARGE,
        _R.OUTPUT_TOO_LARGE,
        _R.OUTPUT_TOO_LARGE,
    ),
    "S22": (
        "binary cannot be executed",
        _R.SPAWN_FAILED,
        _R.SPAWN_FAILED,
        _R.SPAWN_FAILED,
        _R.SPAWN_FAILED,
    ),
    "S23": ("crash by a signal", _R.CLI_ERROR, _R.CLI_ERROR, _R.CLI_ERROR, _R.CLI_ERROR),
    "S24": ("an invalid flag", _R.CLI_ERROR, _R.CLI_ERROR, _R.CLI_ERROR, _R.CLI_ERROR),
    "S25": (
        "auth method refused (M27)",
        _R.AUTH_METHOD_REFUSED,
        NOT_APPLICABLE,
        NOT_APPLICABLE,
        NOT_APPLICABLE,
    ),
    "S26": ("an error text in no table", _R.CLI_ERROR, _R.CLI_ERROR, _R.CLI_ERROR, _R.CLI_ERROR),
}
# The brain plan's conformance rule: every provider needs CAPTURED S01, S02 and S10 or S11.
# ChatGPT (task B13): S02 is CAPTURED with a schema-VALID answer (case3 of 2026-10-24: codex's
# --output-schema enforced the schema on an unsatisfiable prompt; the semantic mismatch is core's
# grounding, task B2), so its expected reason is None; S25 is NOT_APPLICABLE (no API-key sign-in
# surface exists for codex, and the OPENAI_* environment names are forbidden by the spec).
# Grok S02 also satisfies its schema despite a conflicting prompt; B2 owns semantic grounding.
# Its call sign-out/quota/throttle/overload texts are uncaptured, so they stay CLI_ERROR.
# Grok S09 has a SYNTHETIC controlled-pipe adapter only. Acceptance additionally needs the
# exact fixture payload on the real authenticated UID1120/1134 route; it is no vendor capture.
# S25 has no captured typed API-method field in this account route; this is not a claim
# that Grok CLI cannot support API keys.
REQUIRED_CAPTURED: Final = (("S01",), ("S02",), ("S10", "S11"))

_TOP_KEYS: Final = frozenset(
    {
        "scenario", "provider", "title", "provenance", "source", "derivation", "redactions",
        "input", "expect",
    }
)  # fmt: skip
_INPUT_KEYS: Final = frozenset(
    {"kind", "now_utc", "exit_code", "signal", "stop", "model", "stdout_lines", "stderr_lines"}
)
_EXPECT_KEYS: Final = frozenset({"reason", "detail_code", "quota_until_utc", "output_json"})


@dataclass(frozen=True, slots=True)
class Fixture:
    """One fixture file, read strictly."""

    path: Path
    scenario: str
    provider: ProviderId
    title: str
    provenance: str
    source: str
    derivation: str
    kind: str
    now_utc: datetime
    exit_code: int | None
    signal: int | None
    stop: RunnerStop | None
    model: str | None
    stdout: str
    stderr: str
    expect_reason: str | None
    expect_detail: str | None
    expect_quota_until: str | None
    expect_output_json: str | None
    not_applicable: str | None
    sha256: str


@dataclass(frozen=True, slots=True)
class Outcome:
    """What the code made of a fixture."""

    reason: str | None
    detail_code: str | None
    quota_until_utc: str | None
    output_json: str | None
    parse: StreamParse | None = None


def _joined(lines: object) -> str:
    assert isinstance(lines, list)
    assert all(isinstance(line, str) for line in lines)
    return "".join(f"{line}\n" for line in lines)


def _optional_text(value: object) -> str | None:
    assert value is None or isinstance(value, str)
    return value


def _optional_int(value: object) -> int | None:
    assert value is None or (isinstance(value, int) and not isinstance(value, bool))
    return value


def load(path: Path) -> Fixture:
    """One fixture, with every key checked (a key too many or too few fails)."""
    raw = path.read_bytes()
    body = json.loads(raw.decode("utf-8"))
    assert isinstance(body, dict)
    assert set(body) - {"not_applicable"} == _TOP_KEYS, path
    given = body["input"]
    expect = body["expect"]
    assert isinstance(given, dict)
    assert isinstance(expect, dict)
    assert set(given) == _INPUT_KEYS, path
    assert set(expect) == _EXPECT_KEYS, path
    now = datetime.strptime(given["now_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    stop = _optional_text(given["stop"])
    fixture = Fixture(
        path=path,
        scenario=body["scenario"],
        provider=ProviderId(body["provider"]),
        title=body["title"],
        provenance=body["provenance"],
        source=body["source"],
        derivation=body["derivation"],
        kind=given["kind"],
        now_utc=now,
        exit_code=_optional_int(given["exit_code"]),
        signal=_optional_int(given["signal"]),
        stop=None if stop is None else RunnerStop(stop),
        model=_optional_text(given["model"]),
        stdout=_joined(given["stdout_lines"]),
        stderr=_joined(given["stderr_lines"]),
        expect_reason=_optional_text(expect["reason"]),
        expect_detail=_optional_text(expect["detail_code"]),
        expect_quota_until=_optional_text(expect["quota_until_utc"]),
        expect_output_json=_optional_text(expect["output_json"]),
        not_applicable=_optional_text(body.get("not_applicable")),
        sha256=hashlib.sha256(raw).hexdigest(),
    )
    if fixture.kind == "owned_tool_fault":
        _owned_context(fixture)
    return fixture


def _owned_context(fixture: Fixture) -> None:
    """Only the declared synthetic Grok S09 can use the controlled-pipe adapter."""
    assert fixture.provider is ProviderId.GROK_CLI
    assert fixture.scenario == "S09"
    assert fixture.provenance == "SYNTHETIC"
    assert fixture.kind == "owned_tool_fault"
    assert fixture.not_applicable is None
    assert fixture.exit_code is None
    assert fixture.signal is None
    assert fixture.stop is None
    assert fixture.stderr == ""
    assert fixture.model is not None
    assert model_accepted(SPECS[fixture.provider], fixture.model)


def fixture_paths() -> list[Path]:
    return sorted(FIXTURES.glob("*/*.json"))


def corpus() -> list[Fixture]:
    return [load(path) for path in fixture_paths()]


def _iso(ns: int | None) -> str | None:
    if ns is None:
        return None
    moment = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=ns // 1000)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


_NONE: Final = (None, None, None)


def _reason_text(reason: BrainReason | None) -> str | None:
    return None if reason is None else reason.value


def status_text(fixture: Fixture) -> str:
    """The stream of a status fixture that the runner hands the status parser.

    ``codex login status`` writes its state line on standard error and leaves standard output
    empty (O2 case1 and case1b, CAPTURED), so for ``StatusParser.CODEX_LOGIN_STATUS`` the runner
    parses standard error (``trader_harness.supervisor.account_control`` and ``attest_result``
    choose it by this same predicate); every other status command is parsed from standard output.
    """
    if SPECS[fixture.provider].status_parser is StatusParser.CODEX_LOGIN_STATUS:
        return fixture.stderr
    return fixture.stdout


def evaluate(fixture: Fixture) -> Outcome:
    """Run the fixture through the B5 code, the way the runner (task B6) will."""
    spec = SPECS[fixture.provider]
    if fixture.kind == "owned_tool_fault":
        _owned_context(fixture)
        assert fixture.model is not None
        observed = observe_owned_fixture(fixture.stdout, fixture.model)
        # Independent raw DATA decoding is not peer authentication. This is only
        # a corpus component; the separate exact-fixture UID route owns acceptance.
        found = classify_attestd_tool_fault(
            observed.decoded.provider_id,
            observed.decoded.code.value,
            now_utc=fixture.now_utc,
        )
        return Outcome(_reason_text(found.reason), found.detail_code, None, None)
    if fixture.kind == "call":
        parse = parse_stdout(fixture.provider, fixture.stdout)
        found = classify(
            fixture.provider,
            fixture.exit_code,
            fixture.signal,
            fixture.stdout[-TAIL_CHARS:],
            fixture.stderr[-TAIL_CHARS:],
            parse,
            now_utc=fixture.now_utc,
            stop=fixture.stop,
        )
        answer = parse.structured_output_json if found.reason is None else None
        return Outcome(
            _reason_text(found.reason),
            found.detail_code,
            _iso(found.quota_until_utc_ns),
            answer,
            parse,
        )
    if fixture.kind == "status":
        status = parse_status(fixture.provider, status_text(fixture))
        return Outcome(_reason_text(status.reason), *_NONE)
    if fixture.kind == "version":
        return Outcome(_reason_text(version_reason(spec, fixture.stdout)), *_NONE)
    if fixture.kind == "watch":
        return Outcome(_reason_text(live_stop_reason(spec, fixture.stderr)), *_NONE)
    if fixture.kind == "model":
        assert fixture.model is not None
        accepted = model_accepted(spec, fixture.model)
        return Outcome(None if accepted else _R.MODEL_REJECTED.value, *_NONE)
    raise AssertionError(f"no evaluation for kind {fixture.kind} ({fixture.path.name})")


def expected_reason(scenario: str, provider: ProviderId) -> BrainReason | str | None:
    """The reason ``MATRIX`` gives a scenario for a provider (``NOT_APPLICABLE`` or a reason)."""
    _, claude, gemini, chatgpt, grok = MATRIX[scenario]
    if provider is ProviderId.CLAUDE_CLI:
        return claude
    if provider is ProviderId.AGY_CLI:
        return gemini
    if provider is ProviderId.CODEX_CLI:
        return chatgpt
    if provider is ProviderId.GROK_CLI:
        return grok
    raise ValueError(f"no fixture matrix column for {provider.value}")
