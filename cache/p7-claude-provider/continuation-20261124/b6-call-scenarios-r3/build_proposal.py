"""Static CACHE-only constructor. Never import the product or execute a product test."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache/p7-claude-provider/continuation-20261124/b6-call-scenarios-r3"
BASE = HERE.parent / "b6-composed-acceptance"
PIN = "d833af9424d2fcff733771436a54714d7bbe8019546030241daa7491006793e6"
SCENARIOS = (
    "S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09", "S10",
    "S12", "S13", "S14", "S15", "S17", "S23", "S24", "S26",
)
assert hashlib.sha256((BASE / "MANIFEST.json").read_bytes()).hexdigest() == PIN
manifest = json.loads((BASE / "MANIFEST.json").read_text(encoding="utf-8"))


def read(name: str) -> str:
    data = (BASE / "source" / name).read_bytes()
    row = next(row for row in manifest["source_paths"] if row["path"] == name)
    assert hashlib.sha256(data).hexdigest() == row["after_sha256"], name
    return data.decode("utf-8")


def write(name: str, source: str) -> None:
    ast.parse(source)
    path = HERE / "source" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8", newline="\n")


def once(source: str, before: str, after: str) -> str:
    assert source.count(before) == 1, before
    return source.replace(before, after)


fixtures = {}
for path in sorted((ROOT / "tests/fixtures/brain/claude_cli").glob("*.json")):
    row = json.loads(path.read_text(encoding="utf-8"))
    if row["scenario"] in SCENARIOS:
        assert row["input"]["kind"] == "call"
        assert row["input"]["stop"] is None
        fixtures[row["scenario"]] = (path.relative_to(ROOT).as_posix(), row)
assert tuple(fixtures) == SCENARIOS
corpus_paths = tuple(path for path, row in fixtures.values())

module = '''# Existing deploy tests use namespace imports without a test package initializer.
# ruff: noqa: INP001
"""Independent corpus expectations consumed by the one original composed B6 case.

Only ordinary process calls are admitted here. No fixture stop is replayed as a
runner-owned event, and no refusal is promoted into a fabricated CLI result.
"""

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Final

from tests.unit.brain.cli_fixtures import Fixture, expected_reason, load
from tests.unit.brain.fakecli import fixture_path

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_wire import BrainCallResult, BrainReason, CallOutcome
from trader_harness.supervisor.runner import AdmissionRefusal

REGULAR_CALL_SCENARIOS: Final = @SCENARIOS@
OPEN_SCENARIOS: Final = ("S11", "S16", "S18", "S19", "S20", "S21", "S22", "S25")
_NS_PER_MS: Final = 1_000_000
_NS_PER_MICROSECOND: Final = 1000
_EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)


def regular_fixture(scenario: str) -> Fixture:
    """Read the genuine corpus and its independently declared Claude matrix column."""
    assert scenario in REGULAR_CALL_SCENARIOS
    fixture = load(fixture_path(ProviderId.CLAUDE_CLI, scenario))
    reason = expected_reason(scenario, ProviderId.CLAUDE_CLI)
    assert reason is None or isinstance(reason, BrainReason)
    assert fixture.expect_reason == (None if reason is None else reason.value)
    assert fixture.provider is ProviderId.CLAUDE_CLI
    assert fixture.kind == "call" and fixture.stop is None
    assert (fixture.exit_code is None) != (fixture.signal is None)
    return fixture


def _quota_at_read(fixture: Fixture, reads: dict[str, int]) -> int | None:
    """The saved real reads bracket classification; the capture's clock is never used.

    S13's literal reset is historical during current acceptance. Its expired
    reset must be discarded by the real classifier. Crossing the reset during
    the call is uncertain and fails this fixed fixture instead of guessing.
    """
    if fixture.expect_quota_until is None:
        return None
    reset = datetime.strptime(fixture.expect_quota_until, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    reset_ns = ((reset - _EPOCH) // timedelta(microseconds=1)) * _NS_PER_MICROSECOND
    before, after = reads["before_run_utc_ns"], reads["after_run_utc_ns"]
    assert not before < reset_ns <= after, "fixture reset crossed the actual classification read"
    return None if reset_ns <= before else reset_ns


def assert_regular_result(
    scenario: str, result: BrainCallResult | AdmissionRefusal, reads: dict[str, int]
) -> None:
    """Compare the actual original runner return to corpus/matrix, never evaluate()."""
    fixture = regular_fixture(scenario)
    assert set(reads) == {"before_run_utc_ns", "after_run_utc_ns", "deadline_utc_ns"}
    assert 0 < reads["before_run_utc_ns"] <= reads["after_run_utc_ns"] <= reads["deadline_utc_ns"]
    assert result.reason == fixture.expect_reason
    if isinstance(result, AdmissionRefusal):
        # The version-correlation contract has a distinct return type. Preserve
        # that genuine refusal; no output/exit/outcome fields can be invented.
        assert scenario == "S12"
        assert result.reason is BrainReason.VERSION_MISMATCH
        assert result.detail_code == "response_version"
        return
    assert result.outcome is (CallOutcome.OK if fixture.expect_reason is None else CallOutcome.ABSTAIN)
    assert result.detail_code == fixture.expect_detail
    assert result.output_json == fixture.expect_output_json
    assert result.output_sha256 == (
        None
        if fixture.expect_output_json is None
        else hashlib.sha256(fixture.expect_output_json.encode("utf-8")).hexdigest()
    )
    assert result.lockdown_ok is (scenario != "S09")
    assert result.quota_until_utc_ns == _quota_at_read(fixture, reads)
    assert (
        reads["before_run_utc_ns"] <= result.started_utc_ns
        <= result.received_utc_ns <= reads["after_run_utc_ns"]
    )
    assert result.latency_ms == (result.received_utc_ns - result.started_utc_ns) // _NS_PER_MS
    if scenario != "S09":
        # S09's live watch can terminate the process before its fixture exit.
        # All other ordinary cells must have the corpus's real exit or signal.
        assert result.exit_code == fixture.exit_code
        assert result.signal == fixture.signal


def regular_result_summary(
    result: BrainCallResult | AdmissionRefusal, reads: dict[str, int]
) -> dict[str, object]:
    """Project measured fields only, retaining the actual result/refusal distinction."""
    summary: dict[str, object] = {
        "result_type": type(result).__name__,
        "reason": None if result.reason is None else result.reason.value,
        "detail_code": result.detail_code,
        "clock": dict(reads),
    }
    if isinstance(result, BrainCallResult):
        summary.update(
            outcome=result.outcome.value,
            exit_code=result.exit_code,
            signal=result.signal,
            lockdown_ok=result.lockdown_ok,
            output_sha256=result.output_sha256,
            quota_until_utc_ns=result.quota_until_utc_ns,
            started_utc_ns=result.started_utc_ns,
            received_utc_ns=result.received_utc_ns,
            latency_ms=result.latency_ms,
        )
    return summary
'''.replace("@SCENARIOS@", repr(SCENARIOS))
write("tests/unit/deploy/brain_call_scenarios.py", module)

name = "tests/unit/deploy/test_brain_spawn_helper.py"
source = read(name)
source = once(source, "from tests.unit.brain.cli_fixtures import load\n", "")
source = once(source, "from tests.unit.brain.fakecli import fixture_path, read_observation, write_fake", "from tests.unit.brain.fakecli import read_observation, write_fake")
source = once(source, "from tests.unit.brain.test_wire import call_request\n", '''from tests.unit.brain.test_wire import call_request
from tests.unit.deploy.brain_call_scenarios import (
    REGULAR_CALL_SCENARIOS,
    assert_regular_result,
    regular_fixture,
    regular_result_summary,
)
''')
source = once(source, "from trader_domain.brain_wire import BrainCallRequest, BrainCallResult, BrainReason, CallOutcome", "from trader_domain.brain_wire import BrainCallRequest, BrainCallResult")
source = once(source, '"""Exact first two call cells; no arbitrary execution or mutable request knobs."""', '"""One declared ordinary call; no arbitrary execution or mutable request knobs."""')
assert source.count('assert scenario in {"S01", "S09"}') == 2
source = source.replace('assert scenario in {"S01", "S09"}', 'assert scenario in REGULAR_CALL_SCENARIOS')
source = once(source, "    account = request.account_id\n    expected_home", "    regular_fixture(scenario)\n    account = request.account_id\n    expected_home")
source = once(source, "async def runner_worker(case: CorpusCase) -> BrainCallResult | AdmissionRefusal:", "async def runner_worker(\n    case: CorpusCase, *, clock_reads: dict[str, int]\n) -> BrainCallResult | AdmissionRefusal:")
before = '''    result = await runner.run(case.request, run_dir=Path("/run/brain/composed-b6"))
    expected = load(fixture_path(ProviderId.CLAUDE_CLI, case.scenario))
    assert isinstance(result, BrainCallResult)
    if case.scenario == "S01":
        assert result.outcome is CallOutcome.OK
        assert result.output_json == expected.expect_output_json
        assert result.exit_code == expected.exit_code == 0
        assert result.reason is None
        assert result.lockdown_ok
    else:
        assert result.outcome is CallOutcome.ABSTAIN
        assert result.reason is BrainReason.LOCKDOWN_VIOLATION
        assert result.output_json is None
        assert not result.lockdown_ok
'''
source = once(source, before, '''    clock_reads["deadline_utc_ns"] = case.request.deadline_utc_ns
    clock_reads["before_run_utc_ns"] = clock.now_utc_ns()
    result = await runner.run(case.request, run_dir=Path("/run/brain/composed-b6"))
    clock_reads["after_run_utc_ns"] = clock.now_utc_ns()
    assert_regular_result(case.scenario, result, clock_reads)
''')
source = once(source, '''            value = asyncio.run(runner_worker(case))
            assert isinstance(value, BrainCallResult)
            result = {
                "outcome": value.outcome.value,
                "reason": None if value.reason is None else value.reason.value,
                "detail_code": value.detail_code,
            }
''', '''            clock_reads: dict[str, int] = {}
            value = asyncio.run(runner_worker(case, clock_reads=clock_reads))
            result = regular_result_summary(value, clock_reads)
''')
source = once(source, "        helper_connection(case, connection, fixture=fixture)\n", "        image_exit = helper_connection(case, connection, fixture=fixture)\n")
source = once(source, '''            "runner": runner_data,
            "observation": observation,''', '''            "runner": runner_data,
            "image_exit": {
                "reason": image_exit.reason,
                "wait_status": image_exit.wait_status,
                "peak_rss_bytes": image_exit.peak_rss_bytes,
                "cleanup": image_exit.cleanup,
                "protocol_version": image_exit.protocol_version,
            },
            "observation": observation,''')
source = once(source, '''    assert result.protocol_version == 1
    assert not any(fixture.runs.iterdir())
    seen = read_observation(case.observation)''', '''    assert result.protocol_version == 1
    expected = regular_fixture(case.scenario)
    assert result.reason in ({"EXITED", "CANCELLED"} if case.scenario == "S09" else {"EXITED"})
    if case.scenario != "S09":
        ended = os.waitstatus_to_exitcode(result.wait_status)
        assert ended == (expected.exit_code if expected.signal is None else -expected.signal)
    assert not any(fixture.runs.iterdir())
    seen = read_observation(case.observation)''')
write(name, source)

name = "scripts/linux_si9_root_control.py"
source = read(name)
source = once(source, 'B6_FORMAT = "linux-gate.root-control.brain-b6-composed.v1"', 'B6_FORMAT = "linux-gate.root-control.brain-b6-composed.v2"\nB6_SCENARIOS = ' + repr(SCENARIOS))
source = once(source, 'B6_FIXTURE_SHA256 = "f10ce059c0fac2a538f7188eca37c3f7e68f028e1d7da3488cf390bbe3e02c9f"', 'B6_FIXTURE_SHA256 = "@FIXTURE_PIN@"')
source = once(source, '''        "tests/fixtures/brain/claude_cli/s01-schema-valid.json",
        "tests/fixtures/brain/claude_cli/s09-tool-enabled.json",''', '\n'.join('        ' + repr(p) + ',' for p in (*corpus_paths, "tests/unit/deploy/brain_call_scenarios.py")))
source = once(source, '"""First S01/S09 lower-chain fixture only; no provider/SF1/account acceptance."""', '"""Eighteen ordinary calls on one original owner; no whole-B6/SF1/account acceptance."""')
source = once(source, 'for scenario in ("S01", "S09"):', 'for scenario in B6_SCENARIOS:')
source = once(source, '"scenarios": ["S01", "S09"],', '"scenarios": list(B6_SCENARIOS),')
write(name, source)

name = "scripts/linux_gate.py"
source = read(name)
source = once(source, '''        "tests/fixtures/brain/claude_cli/s01-schema-valid.json",
        "tests/fixtures/brain/claude_cli/s09-tool-enabled.json",''', '\n'.join('        ' + repr(p) + ',' for p in (*corpus_paths, "tests/unit/deploy/brain_call_scenarios.py")))
expectations = {s: (r["expect"]["reason"], r["expect"]["detail_code"], r["input"]["exit_code"], r["input"]["signal"]) for s, (p, r) in fixtures.items()}
source = once(source, '_BRAIN_COMPOSED_CASE_COUNT: Final = 2', '_BRAIN_COMPOSED_EXPECTATIONS: Final = ' + repr(expectations) + '\n_BRAIN_COMPOSED_SCENARIOS: Final = tuple(_BRAIN_COMPOSED_EXPECTATIONS)\n_BRAIN_COMPOSED_CASE_COUNT: Final = len(_BRAIN_COMPOSED_SCENARIOS)\n_BRAIN_COMPOSED_CAPTURED_RESET_NS: Final = 1792098000000000000\n_BRAIN_COMPOSED_ANSWER_SHA256: Final = "' + hashlib.sha256(fixtures["S01"][1]["expect"]["output_json"].encode("utf-8")).hexdigest() + '"')
insert = '''def _brain_composed_readings_refused(value: object) -> bool:
    return (
        type(value) is not dict
        or set(value) != {"before_run_utc_ns", "after_run_utc_ns", "deadline_utc_ns"}
        or any(type(item) is not int or item <= 0 for item in value.values())
        or not value["before_run_utc_ns"] <= value["after_run_utc_ns"] <= value["deadline_utc_ns"]
    )


def _brain_composed_runner_refused(value: object, scenario: str) -> bool:  # noqa: C901, PLR0911 -- Finite external DATA, including real admission vs CLI returns.
    if type(value) is not dict or _brain_composed_readings_refused(value.get("clock")):
        return True
    common = {"result_type", "reason", "detail_code", "clock"}
    if value.get("result_type") == "AdmissionRefusal":
        return (
            set(value) != common
            or scenario != "S12"
            or value.get("reason") != "PROV.VERSION_MISMATCH"
            or value.get("detail_code") != "response_version"
        )
    reason, detail, exit_code, number = _BRAIN_COMPOSED_EXPECTATIONS[scenario]
    if (
        set(value) != common | {
            "outcome", "exit_code", "signal", "lockdown_ok", "output_sha256",
            "quota_until_utc_ns", "started_utc_ns", "received_utc_ns", "latency_ms",
        }
        or value.get("result_type") != "BrainCallResult"
        or value.get("outcome") != ("OK" if reason is None else "ABSTAIN")
        or value.get("reason") != reason
        or value.get("detail_code") != detail
        or value.get("lockdown_ok") is not (scenario != "S09")
        or value.get("output_sha256") != (_BRAIN_COMPOSED_ANSWER_SHA256 if scenario == "S01" else None)
    ):
        return True
    reads = value["clock"]
    quota = None
    if scenario == "S13":
        reset = _BRAIN_COMPOSED_CAPTURED_RESET_NS
        if reads["before_run_utc_ns"] < reset <= reads["after_run_utc_ns"]:
            return True
        quota = None if reset <= reads["before_run_utc_ns"] else reset
    if value["quota_until_utc_ns"] != quota or (
        value["quota_until_utc_ns"] is not None and type(value["quota_until_utc_ns"]) is not int
    ):
        return True
    if (
        any(type(value[name]) is not int for name in ("started_utc_ns", "received_utc_ns", "latency_ms"))
        or not reads["before_run_utc_ns"] <= value["started_utc_ns"]
        <= value["received_utc_ns"] <= reads["after_run_utc_ns"]
        or value["latency_ms"] != (value["received_utc_ns"] - value["started_utc_ns"]) // 1_000_000
    ):
        return True
    if scenario != "S09":
        return (
            value["exit_code"] != exit_code or value["signal"] != number
            or (exit_code is not None and type(value["exit_code"]) is not int)
            or (number is not None and type(value["signal"]) is not int)
        )
    return not (
        (type(value["exit_code"]) is int and 0 <= value["exit_code"] <= 255 and value["signal"] is None)
        or (value["exit_code"] is None and type(value["signal"]) is int and 1 <= value["signal"] <= 64)
    )


def _brain_composed_image_exit_refused(value: object, runner: dict[str, Any], scenario: str) -> bool:
    if (
        type(value) is not dict
        or set(value) != {"reason", "wait_status", "peak_rss_bytes", "cleanup", "protocol_version"}
        or value["cleanup"] != "COMPLETE"
        or type(value["protocol_version"]) is not int or value["protocol_version"] != 1
        or type(value["peak_rss_bytes"]) is not int or value["peak_rss_bytes"] < 0
        or type(value["wait_status"]) is not int or value["wait_status"] < 0
        or value["reason"] not in ({"EXITED", "CANCELLED"} if scenario == "S09" else {"EXITED"})
    ):
        return True
    try:
        ended = os.waitstatus_to_exitcode(value["wait_status"])
    except ValueError:
        return True
    if runner["result_type"] == "AdmissionRefusal":
        return scenario != "S12" or ended != 0
    expected = runner["exit_code"] if runner["signal"] is None else -runner["signal"]
    return ended != expected


'''
source = once(source, 'def brain_composed_native_findings(', insert + 'def brain_composed_native_findings(')
source = once(source, '"""Two original fake-corpus cases only; never whole B6 or phase acceptance."""', '"""Eighteen original ordinary calls only; never whole B6 or phase acceptance."""')
source = once(source, 'for case, scenario in zip(cases, ("S01", "S09"), strict=True):', 'last_read = 0\n    for case, scenario in zip(cases, _BRAIN_COMPOSED_SCENARIOS, strict=True):')
source = once(source, '''        if type(case) is not dict or set(case) != {"scenario", "runner", "observation", "workers"}:
            return failure
        expected_result = (
            {"outcome": "OK", "reason": None, "detail_code": None}
            if scenario == "S01"
            else {
                "outcome": "ABSTAIN",
                "reason": "PROV.LOCKDOWN_VIOLATION",
                "detail_code": "init_tool:Bash",
            }
        )
        if case["scenario"] != scenario or case["runner"] != expected_result:
            return failure
''', '''        if type(case) is not dict or set(case) != {"scenario", "runner", "image_exit", "observation", "workers"}:
            return failure
        if case["scenario"] != scenario or _brain_composed_runner_refused(case["runner"], scenario):
            return failure
        reads = case["runner"]["clock"]
        if reads["before_run_utc_ns"] < last_read:
            return failure
        last_read = reads["after_run_utc_ns"]
        if _brain_composed_image_exit_refused(case["image_exit"], case["runner"], scenario):
            return failure
''')
source = once(source, '"format": "linux-gate.root-control.brain-b6-composed.v1",', '"format": "linux-gate.root-control.brain-b6-composed.v2",')
source = once(source, '"scenarios": ["S01", "S09"],', '"scenarios": list(_BRAIN_COMPOSED_SCENARIOS),')
write(name, source)

# Keep the original receipt negative consumer; extend its DATA grammar, not a runtime surrogate.
name = "tests/unit/scaffold/test_linux_gate_brain_composed.py"
source = read(name)
declaration = 'SCENARIOS = ' + repr(SCENARIOS) + '\nEXPECTED = ' + repr(expectations) + '\n'
source = once(source, 'CASE = "brain-b6-composed"\n', 'CASE = "brain-b6-composed"\n' + declaration)
source = once(source, 'for index, scenario in enumerate(("S01", "S09")):', 'for index, scenario in enumerate(SCENARIOS):')
source = once(source, '        pid = 700 + index * 10\n', '''        pid = 700 + index * 10
        reason, detail, exit_code, number = EXPECTED[scenario]
        started = 1_800_000_000_000_000_000 + index * 1_000_000_000
''')
source = once(source, '''                    "outcome": "OK" if index == 0 else "ABSTAIN",
                    "reason": None if index == 0 else "PROV.LOCKDOWN_VIOLATION",
                    "detail_code": None if index == 0 else "init_tool:Bash",
                },''', '''                    "result_type": "BrainCallResult",
                    "outcome": "OK" if reason is None else "ABSTAIN",
                    "reason": reason,
                    "detail_code": detail,
                    "exit_code": exit_code,
                    "signal": number,
                    "lockdown_ok": scenario != "S09",
                    "output_sha256": "''' + hashlib.sha256(fixtures["S01"][1]["expect"]["output_json"].encode("utf-8")).hexdigest() + '''" if scenario == "S01" else None,
                    "quota_until_utc_ns": None,
                    "started_utc_ns": started + 1_000_000,
                    "received_utc_ns": started + 2_000_000,
                    "latency_ms": 1,
                    "clock": {
                        "before_run_utc_ns": started,
                        "after_run_utc_ns": started + 3_000_000,
                        "deadline_utc_ns": started + 30_000_000_000,
                    },
                },
                "image_exit": {
                    "reason": "EXITED",
                    "wait_status": exit_code * 256 if number is None else number,
                    "peak_rss_bytes": 4096,
                    "cleanup": "COMPLETE",
                    "protocol_version": 1,
                },''')
source = once(source, '"format": "linux-gate.root-control.brain-b6-composed.v1",', '"format": "linux-gate.root-control.brain-b6-composed.v2",')
source = once(source, '"scenarios": ["S01", "S09"],', '"scenarios": list(SCENARIOS),')
source = once(source, 'test_receipt_grammar_accepts_only_the_two_bounded_original_cases', 'test_receipt_grammar_accepts_only_the_eighteen_ordinary_original_cases')
source += '''

def test_version_correlation_refusal_keeps_its_actual_type_and_no_cli_fields() -> None:
    result, inputs = _grammar_data()
    row = result["root_control"]["cases"][SCENARIOS.index("S12")]["runner"]
    clock = row["clock"]
    row.clear()
    row.update(
        result_type="AdmissionRefusal", reason="PROV.VERSION_MISMATCH",
        detail_code="response_version", clock=clock,
    )
    assert gate.brain_composed_native_findings(result, inputs, RUN) == []
    row["outcome"] = "ABSTAIN"
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize(
    ("scenario", "field", "changed"),
    [
        ("S23", "signal", 15),
        ("S05", "exit_code", 0),
        ("S13", "quota_until_utc_ns", 1792098000000000000),
        ("S12", "result_type", "AdmissionRefusal"),
        ("S10", "detail_code", "execution_failed"),
    ],
)
def test_ordinary_reason_process_or_expired_reset_cannot_be_replaced(
    scenario: str, field: str, changed: object
) -> None:
    result, inputs = _grammar_data()
    result["root_control"]["cases"][SCENARIOS.index(scenario)]["runner"][field] = changed
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_signal_exit_requires_the_actual_matching_image_wait_status() -> None:
    result, inputs = _grammar_data()
    result["root_control"]["cases"][SCENARIOS.index("S23")]["image_exit"]["wait_status"] = 0
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_old_two_cell_receipt_does_not_claim_the_additional_sixteen_calls() -> None:
    result, inputs = _grammar_data()
    report = result["root_control"]
    report["scenarios"] = ["S01", "S09"]
    report["cases"] = [report["cases"][SCENARIOS.index(s)] for s in ("S01", "S09")]
    assert gate.brain_composed_native_findings(result, inputs, RUN)
'''
write(name, source)

print(json.dumps({"written": sorted(str(p.relative_to(HERE)) for p in (HERE / "source").rglob("*.py")), "runtime": "UNRUN"}))
