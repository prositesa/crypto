"""The Linux gate (scripts/linux_gate.py, task L1 of the Linux port, plan section 1).

The gate itself runs Docker on the laptop; these tests check what can be checked without Docker:
the docker argument lists, the snapshot and its prune set, the step list, the two legs, the
strict verdict (every failure/error or unapproved skip is RED), failure fingerprints, the reports
a leg must write, the pytest recorder plugin (in a nested pytest) and the exit codes. The original
L1..L5 ledger-only policy tests retire with that feature at L7; report, diagnostic, resource and
infrastructure oracles remain, with explicit strict negative controls.
"""

import ast
import itertools
import json
import os
import re
import subprocess
import sys
import tarfile
from collections import Counter
from collections.abc import Iterator, Mapping
from contextlib import AbstractContextManager
from dataclasses import replace
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import Any

import pytest
from scripts import linux_gate as gate
from scripts.linux_gate import (
    ARM64_SPOT_TESTS,
    BASE_DIGESTS,
    EXIT_GREEN,
    EXIT_INFRA,
    EXIT_RED,
    EXIT_USAGE,
    GATE_STEPS,
    LEG_A_PASSED_FLOOR,
    LEG_A_TESTS,
    LEG_ENVIRONMENTS,
    PASSED_FLOOR,
    PRUNED_DIRECTORIES,
    TOOL_COMMANDS,
    ContainerSpec,
    Mount,
    MypyError,
    Observed,
    PytestRecorder,
    UsageError,
    child_environment,
    combined_fingerprint,
    compare,
    create_args,
    expected_steps,
    failure_lines,
    find_result,
    fingerprint_of,
    git_head,
    image_key,
    image_tag,
    leg_command,
    leg_spec,
    new_run_directory,
    observe,
    observed_results,
    parse_mypy,
    single_findings,
    skip_reason,
    snapshot,
    tools_spec,
    validate_label,
)

from tests.conftest import PROJECT_ROOT
from tests.unit.scaffold.test_hypothesis import run_bounded
from tests.unit.scaffold.test_layout import GENERATED_DIRECTORIES

NESTED_TIMEOUT_S = 300
# The one approved skip of the Docker gate (si-design PLAN 4.4; readme-answers 2026-10-29 "Tests on
# the router itself, never emulated", 2026-10-31 "SafeBox gate latency target p99 raised to 5 ms").
ROUTER_ONLY = gate.ROUTER_ONLY_REASON
LATENCY_FILE = "tests/safebox/gate/test_si5c_system.py"
LATENCY = f"{LATENCY_FILE}::test_the_gate_adds_at_most_5_ms_p99_and_6_ms_p999"
FP_A = "a" * 64
FP_B = "b" * 64
HEX64 = re.compile(r"[0-9a-f]{64}")


# --- the snapshot -------------------------------------------------------------------------------
def test_the_prune_set_is_the_generated_directories_plus_the_tool_caches() -> None:
    assert frozenset({".mypy_cache", ".ruff_cache"}) | GENERATED_DIRECTORIES == PRUNED_DIRECTORIES


def _tree(root: Path) -> None:
    (root / "pkg" / "__pycache__").mkdir(parents=True)
    (root / "pkg" / "__pycache__" / "mod.cpython-314.pyc").write_bytes(b"x")
    (root / "pkg" / "mod.py").write_text("x = 1\n", encoding="utf-8")
    (root / ".cache" / "deep").mkdir(parents=True)
    (root / ".cache" / "deep" / "big.bin").write_bytes(b"y")
    (root / ".git").mkdir()
    (root / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (root / "top.txt").write_text("t\n", encoding="utf-8")
    (root / "pkg" / "mod.py").chmod(0o777)
    os.utime(root / "pkg" / "mod.py", ns=(1_000_000_000, 1_234_567_890_000_000_000))


def test_the_snapshot_prunes_at_directory_level_and_normalises_modes(tmp_path: Path) -> None:
    source, target = tmp_path / "src", tmp_path / "work"
    source.mkdir()
    target.mkdir()
    _tree(source)
    counts = snapshot(source, target)
    copied = sorted(p.relative_to(target).as_posix() for p in target.rglob("*"))
    assert copied == ["pkg", "pkg/mod.py", "top.txt"]
    assert counts["files"] == len(["pkg/mod.py", "top.txt"])
    assert (target / "pkg" / "mod.py").stat().st_mode & 0o777 == 0o644
    assert (target / "pkg").stat().st_mode & 0o777 == 0o755
    assert (target / "pkg" / "mod.py").stat().st_mtime_ns == 1_234_567_890_000_000_000
    assert (target / "pkg" / "mod.py").read_text(encoding="utf-8") == "x = 1\n"


def test_the_snapshot_copies_regular_files_only(tmp_path: Path) -> None:
    source, target = tmp_path / "src", tmp_path / "work"
    source.mkdir()
    target.mkdir()
    (source / "real.txt").write_text("r\n", encoding="utf-8")
    try:
        (source / "link.txt").symlink_to(source / "real.txt")
    except OSError:
        pytest.skip("this file system cannot hold a symbolic link")
    counts = snapshot(source, target)
    assert counts == {"files": 1, "directories": 1, "skipped": 1}
    assert not (target / "link.txt").exists()


def test_the_scratch_volume_lies_outside_the_snapshot() -> None:
    """test_layout.py walks the tree for stray and secret-looking files: the pytest basetemp (with
    its planted .pem, .env and bootstrap.toml files) must never lie inside /work."""
    assert not PurePosixPath(gate.SCRATCH).is_relative_to(gate.WORK)


# --- docker argument lists ------------------------------------------------------------------
def _pairs(args: list[str]) -> set[tuple[str, str]]:
    return set(itertools.pairwise(args))


def test_a_container_is_removed_initialised_never_pulled_offline_uid_1000_and_bounded() -> None:
    spec = ContainerSpec(image="img:1", command=("python", "-V"))
    args = create_args(spec, "slot-0")
    assert args[:2] == ["docker", "create"]
    assert {"--rm", "--init", "--pull=never"} <= set(args)
    assert {
        ("--name", "slot-0"),
        ("--platform", "linux/amd64"),
        ("--network", "none"),
        ("--user", "1000:1000"),
        ("--memory", "4g"),
        ("--workdir", "/work"),
    } <= _pairs(args)
    assert args[-3:] == ["img:1", "python", "-V"]


def test_only_a_container_that_asks_for_it_gets_a_network() -> None:
    args = create_args(ContainerSpec(image="i", command=("x",), network=True), "n")
    assert ("--network", "bridge") in _pairs(args)


def test_mounts_bind_the_tree_read_only_and_name_volumes_exactly() -> None:
    assert Mount(target="/src", source="C:/tree", kind="bind", readonly=True).option() == (
        "type=bind,source=C:/tree,target=/src,readonly"
    )
    assert Mount(target="/scratch").option() == "type=volume,target=/scratch"
    assert Mount(target="/c", source="vol").option() == "type=volume,source=vol,target=/c"


def test_the_tools_container_uses_the_shared_cache_volume() -> None:
    spec = tools_spec("img:1", "L1")
    options = {mount.option() for mount in spec.mounts}
    assert f"type=bind,source={PROJECT_ROOT},target=/src,readonly" in options
    assert "type=volume,source=trader-linux-cache,target=/work/.cache" in options
    assert spec.network is False
    assert spec.command[:4] == ("/opt/venv/bin/python", "-I", "/src/scripts/linux_gate.py", "inner")
    parsed = gate._parser().parse_args(list(tools_spec("i", "L1", ["mypy"]).command[3:]))
    assert (parsed.mode, parsed.only, gate._rest(parsed.rest)) == ("tools", ["mypy"], [])


@pytest.mark.parametrize("leg", ["A", "B"])
def test_a_leg_gets_an_ext4_basetemp_volume_and_its_own_hypothesis_volume(leg: str) -> None:
    spec = leg_spec("img:1", "L1", leg, ["-k", "x"])
    options = {mount.option() for mount in spec.mounts}
    assert "type=volume,target=/scratch" in options
    assert f"type=volume,source=trader-linux-hyp-{leg},target=/work/.cache/hypothesis" in options
    assert spec.user == "0:0"
    assert spec.command[:5] == (
        "/opt/venv/bin/python",
        "-I",
        "/src/scripts/linux_uid_peer_fixture.py",
        "--lifetime=21630",  # PYTEST_TIMEOUT_S 21600 + FIXTURE_GRACE_S 30
        "--",
    )
    original = spec.command[5:]
    assert original[:4] == (
        "/opt/venv/bin/python",
        "-I",
        "/src/scripts/linux_gate.py",
        "inner",
    )
    parsed = gate._parser().parse_args(list(original[3:]))
    assert (parsed.command, parsed.mode, parsed.leg) == ("inner", "pytest", leg)
    assert gate._rest(parsed.rest) == ["-k", "x"]
    assert (gate.LABEL_KEY + ".step", f"pytest-{leg}") in spec.labels


def test_the_pytest_command_records_every_outcome_and_runs_every_module() -> None:
    command = leg_command("/scratch/report.json", ["tests/unit"])
    assert command[:3] == ["/opt/venv/bin/python", "-m", "pytest"]
    assert ("-p", "scripts.linux_gate") in _pairs(command)
    assert ("--linux-gate-report", "/scratch/report.json") in _pairs(command)
    assert "--basetemp=/scratch/basetemp" in command
    assert "--continue-on-collection-errors" in command
    assert [arg for arg in command if arg.startswith("--tb")] == ["--tb=short"]
    assert command[-1] == "tests/unit"


def test_a_failed_assertion_prints_its_whole_difference_for_the_fingerprint() -> None:
    """RV-L1-01: the boundary test's findings list must not be cut to "N more items"."""
    assert ("-o", "verbosity_assertions=2") in _pairs(leg_command("/r.json", []))


def test_the_image_key_covers_the_dockerfile_both_locks_and_the_base_digest() -> None:
    base = image_key(b"docker", [b"runtime", b"dev"], BASE_DIGESTS["amd64"])
    assert len(base) == 12
    assert image_key(b"docker!", [b"runtime", b"dev"], BASE_DIGESTS["amd64"]) != base
    assert image_key(b"docker", [b"runtime!", b"dev"], BASE_DIGESTS["amd64"]) != base
    assert image_key(b"docker", [b"runtime", b"dev!"], BASE_DIGESTS["amd64"]) != base
    assert image_key(b"docker", [b"runtime", b"dev"], BASE_DIGESTS["arm64"]) != base
    assert image_tag("amd64", base) == f"trader-linux-test:{base}"
    with pytest.raises(UsageError, match="never runs an emulated arm64 container"):
        image_tag("arm64", base)


def test_the_build_passes_the_pinned_base_and_the_compile_mode(tmp_path: Path) -> None:
    args = gate.build_args("amd64", "t:1", "k", tmp_path)
    assert ("--platform", "linux/amd64") in _pairs(args)
    assert ("--build-arg", f"BASE=python:3.14-slim-trixie@{BASE_DIGESTS['amd64']}") in _pairs(args)
    assert ("--build-arg", "PIP_COMPILE=--compile") in _pairs(args)
    assert args[-1] == str(tmp_path)


def test_the_runner_dockerfile_installs_both_locks_with_hashes_and_checks_them() -> None:
    text = (PROJECT_ROOT / "scripts" / "linux-runner.Dockerfile").read_text(encoding="utf-8")
    code = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
    assert "FROM ${BASE}" in code
    assert any("useradd --uid 1000" in line for line in code)
    assert any("install -y --no-install-recommends git" in line for line in code)
    installs = [line for line in code if "pip install" in line]
    assert len(installs) == len(gate.IMAGE_LOCKS)
    assert all("--no-deps --require-hashes" in line for line in installs)
    assert sum("pip check" in line for line in code) == len(gate.IMAGE_LOCKS)
    assert any("-r /opt/locks/requirements.lock" in line for line in code)
    assert any("-r /opt/locks/requirements-dev.lock" in line for line in code)


def test_the_pinned_base_digests_are_the_targets_of_the_lock_manifest() -> None:
    """FROM pins and actual resolver runtime targets have different identities.

    The approved x86 R3 resolved in the derived runner b04; the native report
    identifies the installed router configuration. Neither is a registry FROM.
    """
    manifest = json.loads((PROJECT_ROOT / "deps" / "lock-manifest.json").read_text("utf-8"))
    assert BASE_DIGESTS == {
        "amd64": "sha256:cfe2e24a75302a15934d37c2d86412893c0aa934dc3a97cbb439d04c01890ca9",
        "arm64": "sha256:7f47c8ffd4e70e88f7326b68e7df95109597ef66023a1052b7d1ec18390d2604",
    }
    assert manifest["targets"] == {
        "x86_64": {
            "image": "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba",
            "python": "3.14.8",
            "pip": "26.2.1",
            "glibc": "2.41",
        },
        "aarch64": {
            "image": (
                "routeros-config-sha256:"
                "f4a9c3f03d727dd705729aacfafead02af33b4f8fa852d17be0f933a43974d47"
            ),
            "python": "3.14.8",
            "pip": "26.2.1",
            "glibc": "2.41",
        },
    }


def test_the_arm64_spot_tests_exist() -> None:
    assert ARM64_SPOT_TESTS
    for name in ARM64_SPOT_TESTS:
        assert (PROJECT_ROOT / name).is_file(), name


# --- steps and legs -------------------------------------------------------------------------
def test_the_step_list_is_the_plan_s_list() -> None:
    assert GATE_STEPS == (
        "snapshot", "install", "ruff-check", "ruff-format", "mypy", "lint-imports",
        "lock-verify", "pytest-A", "pytest-B",
    )  # fmt: skip
    assert TOOL_COMMANDS["ruff-check"] == ("ruff", "check", ".")
    assert TOOL_COMMANDS["ruff-format"] == ("ruff", "format", "--check", ".")
    assert TOOL_COMMANDS["mypy"] == ("mypy", "--strict")
    assert TOOL_COMMANDS["lint-imports"] == (
        "lint-imports", "--cache-dir", ".cache/import-linter-linux",
    )  # fmt: skip
    assert TOOL_COMMANDS["lock-verify"][-2:] == ("scripts/lock.py", "verify")


def test_every_container_reports_its_setup_and_only_mypy_and_pytest_may_fail_softly() -> None:
    steps = dict(expected_steps())
    for container in ("tools", "pytest-A", "pytest-B"):
        assert steps[f"{container}:snapshot"] == {0}
        assert steps[f"{container}:install"] == {0}
    for name in ("ruff-check", "ruff-format", "lint-imports", "lock-verify"):
        assert steps[name] == {0}
    assert steps["mypy"] == {0, 1}
    assert steps["pytest-A"] == steps["pytest-B"] == {0, 1}


def test_leg_a_is_strict_ascii_and_leg_b_is_the_router_environment() -> None:
    assert LEG_ENVIRONMENTS["A"] == {"PYTHONUTF8": "0", "LC_ALL": "C"}
    assert LEG_ENVIRONMENTS["B"] == {"PYTHONUTF8": "1", "LANG": "C.UTF-8", "TZ": "UTC"}
    environment = child_environment(LEG_ENVIRONMENTS["A"])
    assert set(environment) == {"PATH", "HOME", "PYTHONUTF8", "LC_ALL"}
    assert environment["PATH"].startswith("/opt/venv/bin:")


# --- labels, results, mypy output ---------------------------------------------------------------


@pytest.mark.parametrize("label", ["", "a b", "../x", "x/y", "-x", "a" * 65])
def test_a_label_that_cannot_name_a_directory_is_refused(label: str) -> None:
    with pytest.raises(UsageError):
        validate_label(label)


def test_the_result_line_is_the_last_marked_line() -> None:
    output = 'noise\nLINUX-GATE-RESULT {"a": 1}\nmore\nLINUX-GATE-RESULT {"a": 2}\ntail\n'
    assert find_result(output) == {"a": 2}
    assert find_result("no marker\n") is None


def test_mypy_errors_are_parsed_and_notes_are_not() -> None:
    output = (
        "src/a.py:3: error: Cannot find implementation or library stub for module named "
        '"win32cred"  [import-not-found]\n'
        "src/a.py:3: note: See https://mypy.readthedocs.io\n"
        "src/b.py:9:5: error: Statement is unreachable  [unreachable]\n"
        "Found 2 errors in 2 files (checked 9 source files)\n"
    )
    assert parse_mypy(output) == [
        MypyError("src/a.py", 3, "import-not-found",
                  'Cannot find implementation or library stub for module named "win32cred"'),
        MypyError("src/b.py", 9, "unreachable", "Statement is unreachable"),
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("longrepr", "reason"),
    [
        (("tests/x.py", 3, "Skipped: needs Windows APIs"), "needs Windows APIs"),
        (("tests/x.py", 3, "planted"), "planted"),
        ("Skipped: whole module", "whole module"),
    ],
)
def test_the_skip_reason_is_normalised(longrepr: object, reason: str) -> None:
    assert skip_reason(longrepr) == reason


# --- failure fingerprints (RV-L1-01) ------------------------------------------------------------
BOUNDARY_FAILURE = """\
    def test_every_import_respects_the_process_boundaries() -> None:
>       assert [finding.render() for finding in findings] == []
E       AssertionError: assert ['src/trader/admin/vault/windows.py:54 [IMP-3] pywintypes'] == []
E         Full diff:
E         - []
E         + ['src/trader/admin/vault/windows.py:54 [IMP-3] pywintypes']

tests/architecture/test_process_boundaries.py:95: AssertionError
"""


def test_a_fingerprint_covers_the_error_lines_only_with_numbers_and_places_normalised() -> None:
    lines = failure_lines(BOUNDARY_FAILURE)
    assert lines == [
        (
            "E       AssertionError: assert ['src/trader/admin/vault/windows.py:N [IMP-3] "
            "pywintypes'] == []"
        ),
        "E         Full diff:",
        "E         - []",
        "E         + ['src/trader/admin/vault/windows.py:N [IMP-3] pywintypes']",
    ]
    moved = BOUNDARY_FAILURE.replace("windows.py:54", "windows.py:61").replace(":95:", ":97:")
    assert fingerprint_of(failure_lines(moved)) == fingerprint_of(lines)
    assert HEX64.fullmatch(fingerprint_of(lines))


def test_a_new_finding_inside_a_listed_test_changes_the_fingerprint() -> None:
    """The hole of RV-L1-01: a new IMP-3 finding inside the listed whole-tree test."""
    grown = BOUNDARY_FAILURE.replace(
        "+ ['src/trader/admin/vault/windows.py:54 [IMP-3] pywintypes']",
        "+ ['src/trader/admin/vault/windows.py:54 [IMP-3] pywintypes',\n"
        "E         +  'src/trader/config/vocab.py:19 [IMP-3] hypothesis']",
    )
    assert fingerprint_of(failure_lines(grown)) != fingerprint_of(failure_lines(BOUNDARY_FAILURE))


@pytest.mark.parametrize(
    ("raw", "normalised"),
    [
        ("E   at 0x7f3a2b1c0d10>", "E   at 0x?>"),
        ("E   No file /scratch/basetemp/test_x0/core.db", "E   No file <tmp>"),
        ("E   '/tmp/tmpab12cd/x' != 1", "E   '<tmp>' != 1"),
        ('E   File "/work/m.py", line 30, in f', 'E   File "/work/m.py", line N, in f'),
        ("E   holder record: pid=4242 acquired", "E   holder record: pid=N acquired"),
    ],
)  # fmt: skip
def test_run_dependent_parts_of_a_line_are_replaced(raw: str, normalised: str) -> None:
    assert failure_lines(raw) == [normalised]


def test_a_failure_without_error_lines_is_fingerprinted_by_its_text() -> None:
    assert failure_lines("[XPASS(strict)] planted\n\n") == ["[XPASS(strict)] planted"]


def test_several_phases_of_one_node_give_one_order_free_fingerprint() -> None:
    assert combined_fingerprint([FP_A]) == FP_A
    assert combined_fingerprint([FP_A, FP_B]) == combined_fingerprint([FP_B, FP_A])
    assert combined_fingerprint([FP_A, FP_B]) not in {FP_A, FP_B}


# --- the strict verdict -------------------------------------------------------------------------
PASSING_REPORT: dict[str, Any] = {"exit_status": 0, "outcomes": {"passed": PASSED_FLOOR},
                                  "failures": [], "skips": {}}  # fmt: skip


def _green_observed() -> Observed:
    exits = {step: 0 for step, _ in expected_steps()}
    return Observed(
        step_exits=exits,
        skips={"A": Counter(), "B": Counter()},
        reports={"A": dict(PASSING_REPORT), "B": dict(PASSING_REPORT)},
    )


def test_a_clean_run_is_strict_green_and_only_the_router_only_skip_is_allowed() -> None:
    assert compare(_green_observed()) == ([], [])
    assert dict(gate.ALLOWED_NONWINDOWS_SKIPS) == {ROUTER_ONLY: frozenset({LATENCY})}


def test_the_kind_and_the_leg_are_part_of_the_key() -> None:
    observed = _green_observed()
    observed.failures = {
        ("tests/t.py::test_a", "error", "A"),
        ("tests/t.py::test_a", "failed", "B"),
    }
    findings, _ = compare(observed)
    assert findings == [
        "new pytest error in leg A: tests/t.py::test_a",
        "new pytest failed in leg B: tests/t.py::test_a",
    ]


def test_every_mypy_error_is_red_without_prefix_or_count_exceptions() -> None:
    observed = _green_observed()
    observed.mypy_errors = [
        MypyError("src/v.py", 1, "unreachable", "Statement is unreachable"),
        MypyError("src/v.py", 7, "unreachable", "Statement is unreachable"),
        MypyError("src/w.py", 3, "unreachable", "Statement is unreachable"),
    ]
    findings, notes = compare(observed)
    assert findings == [
        "new mypy error src/v.py:1 [unreachable] Statement is unreachable",
        "new mypy error src/v.py:7 [unreachable] Statement is unreachable",
        "new mypy error src/w.py:3 [unreachable] Statement is unreachable",
    ]
    assert notes == []


@pytest.mark.parametrize(
    ("step", "code"),
    [
        ("tools:snapshot", 1),
        ("pytest-B:install", 1),
        ("ruff-check", 1),
        ("ruff-format", 1),
        ("lint-imports", 1),
        ("lock-verify", 1),
        ("mypy", 2),
        ("pytest-A", 2),
        ("pytest-B", 4),
    ],
)
def test_a_failed_step_is_red(step: str, code: int) -> None:
    observed = _green_observed()
    observed.step_exits[step] = code
    if step.startswith("pytest-"):  # its report agrees with the process
        observed.reports[step.removeprefix("pytest-")] = {**PASSING_REPORT, "exit_status": code}
    findings, _ = compare(observed)
    assert findings == [f"step {step} failed with exit {code}"]


def test_a_step_that_did_not_report_is_red() -> None:
    observed = _green_observed()
    del observed.step_exits["lint-imports"]
    assert compare(observed)[0] == ["step lint-imports did not run"]


def test_a_leg_that_wrote_no_report_is_red() -> None:
    """RV-L1-03: exit0 without its real report never proves that a leg ran."""
    setup = {"snapshot": {"exit": 0}, "install": {"exit": 0}}
    results: dict[str, dict[str, Any]] = {
        "tools": {"steps": {**setup, **{name: {"exit": 0} for name in TOOL_COMMANDS}}}
    }
    for leg in ("A", "B"):
        step = {"exit": 0, "tail": "no report was written", "report": None}
        results[f"pytest-{leg}"] = {"steps": {**setup, f"pytest-{leg}": step}}
    findings, _ = compare(observe(results))
    assert findings == [
        "step pytest-A wrote no pytest report (exit 0): its tests were not judged",
        "step pytest-B wrote no pytest report (exit 0): its tests were not judged",
    ]


def test_a_report_whose_exit_status_is_not_the_process_s_is_red() -> None:
    """The report was written, then the run was cut short (``os._exit`` after the session)."""
    observed = _green_observed()
    observed.reports["B"] = {**PASSING_REPORT, "exit_status": 1}
    assert compare(observed)[0] == [
        "step pytest-B: the pytest report says exit status 1, the process ended with 0"
    ]


def test_a_leg_that_passed_fewer_tests_than_the_floor_is_red() -> None:
    """Leg B runs the whole suite (``PASSED_FLOOR``); leg A only ``LEG_A_TESTS``, with its own
    floor (LEGENDARY-HOME-ROUTER-20261120). A leg B narrowed to leg A's size is RED."""
    assert dict(gate.LEG_FLOORS) == {"A": LEG_A_PASSED_FLOOR, "B": PASSED_FLOOR}
    assert 0 < LEG_A_PASSED_FLOOR < PASSED_FLOOR
    observed = _green_observed()
    for passed in (PASSED_FLOOR - 1, LEG_A_PASSED_FLOOR):
        observed.reports["B"] = {**PASSING_REPORT, "outcomes": {"passed": passed}}
        assert compare(observed)[0] == [
            (
                f"step pytest-B passed {passed} tests, fewer than {PASSED_FLOOR}: the suite "
                "did not run through"
            )
        ]
    observed.reports["B"] = {"exit_status": 0}
    assert compare(observed)[0] == [
        f"step pytest-B passed 0 tests, fewer than {PASSED_FLOOR}: the suite did not run through"
    ]
    observed = _green_observed()
    observed.reports["A"] = {**PASSING_REPORT, "outcomes": {"passed": LEG_A_PASSED_FLOOR}}
    assert compare(observed) == ([], [])  # leg A's subset meets its own floor exactly
    floor = LEG_A_PASSED_FLOOR
    observed.reports["A"] = {**PASSING_REPORT, "outcomes": {"passed": floor - 1}}
    assert compare(observed)[0] == [
        f"step pytest-A passed {floor - 1} tests, fewer than {floor}: the suite did not run through"
    ]
    observed.reports["A"] = {"exit_status": 0}
    assert compare(observed)[0] == [
        f"step pytest-A passed 0 tests, fewer than {floor}: the suite did not run through"
    ]


def _spot_steps(report: object, exit_code: int = 0) -> dict[str, dict[str, Any]]:
    return {"pip-check": {"exit": 0}, "pytest-spot": {"exit": exit_code, "report": report}}


def test_the_arm64_spot_check_needs_a_report_and_refuses_any_skip() -> None:
    """RV-L1-03: L2's arm64 run was GREEN with 8 of its spot tests skipped."""
    passing = {"exit_status": 0, "outcomes": {"passed": 553}, "failures": [], "skips": {}}
    assert single_findings(_spot_steps(passing)) == []
    assert single_findings(_spot_steps(None)) == [
        "step pytest-spot wrote no pytest report (exit 0): its tests were not judged"
    ]
    skipped = {**passing, "skips": {"Windows-only": 8}}
    assert single_findings(_spot_steps(skipped)) == [
        "step pytest-spot skipped tests {'Windows-only': 8}: every spot test must run on arm64"
    ]
    none_passed = {**passing, "outcomes": {}}
    assert single_findings(_spot_steps(none_passed)) == [
        "step pytest-spot passed 0 tests, fewer than 1: the suite did not run through"
    ]
    broken = {**passing, "exit_status": 1, "failures": [{"id": "t.py::x", "kind": "failed"}]}
    assert single_findings(_spot_steps(broken, 1)) == [
        "step pytest-spot failed with exit 1",
        "failed: t.py::x",
    ]


def test_the_result_line_starts_on_a_line_of_its_own(capsys: pytest.CaptureFixture[str]) -> None:
    """RV-L1-03: a child that ended mid-line used to glue the result to its progress dots, and
    the gate reported INFRA instead of judging the run."""
    run = gate._InnerRun.__new__(gate._InnerRun)
    vars(run).update(watch=SimpleNamespace(started_utc="2026-10-15T00:00:00+00:00"), steps={})
    sys.stdout.write("....")  # progress dots, no line break: the child ended mid-line
    assert run.finish() == EXIT_GREEN
    result = find_result(capsys.readouterr().out)
    assert result is not None
    assert (result["started_utc"], result["steps"]) == ("2026-10-15T00:00:00+00:00", {})
    assert find_result('....LINUX-GATE-RESULT {"a": 1}\n') is None


def _results(
    *, failure: tuple[str, str] | None = None, fingerprint: str = FP_A
) -> dict[str, dict[str, Any]]:
    setup = {"snapshot": {"exit": 0}, "install": {"exit": 0}}
    tools = {name: {"exit": 0, "tail": ""} for name in TOOL_COMMANDS}
    error = {"file": "src/v.py", "line": 4, "code": "import-not-found", "message": "No module"}
    tools["mypy"] = {"exit": 1, "errors": [error]}
    legs: dict[str, dict[str, Any]] = {}
    for leg in ("A", "B"):
        failures = (
            [{"id": failure[0], "kind": failure[1], "fingerprint": fingerprint, "lines": ["E x"]}]
            if failure and leg == "A"
            else []
        )
        code = 1 if failures else 0
        report = {"exit_status": code, "failures": failures, "skips": {"needs Windows": 2},
                  "outcomes": {"passed": PASSED_FLOOR}}  # fmt: skip
        step = {"exit": code, "report": report}
        legs[f"pytest-{leg}"] = {"steps": {**setup, f"pytest-{leg}": step}}
    return {"tools": {"steps": {**setup, **tools}}, **legs}


def test_the_results_of_three_containers_fold_into_one_observation() -> None:
    observed = observe(_results(failure=("tests/t.py::test_a", "failed")))
    key = ("tests/t.py::test_a", "failed", "A")
    assert observed.failures == {key}
    assert observed.fingerprints == {key: FP_A}
    assert observed.failure_lines == {key: ["E x"]}
    assert observed.reported_legs() == ["A", "B"]
    assert observed.skips == {
        "A": Counter({"needs Windows": 2}),
        "B": Counter({"needs Windows": 2}),
    }
    assert observed.mypy_errors == [MypyError("src/v.py", 4, "import-not-found", "No module")]
    assert {step for step, _ in expected_steps()} <= set(observed.step_exits)


def test_a_node_that_fails_in_two_phases_folds_into_one_fingerprint() -> None:
    results = _results()
    report = results["pytest-B"]["steps"]["pytest-B"]["report"]
    report["failures"] = [
        {"id": "t.py::x", "kind": "error", "fingerprint": FP_A, "lines": ["E setup"]},
        {"id": "t.py::x", "kind": "error", "fingerprint": FP_B, "lines": ["E teardown"]},
    ]
    observed = observe(results)
    key = ("t.py::x", "error", "B")
    assert observed.fingerprints == {key: combined_fingerprint([FP_B, FP_A])}
    assert observed.failure_lines == {key: ["E setup", "E teardown"]}


def test_actual_observations_keep_failure_fingerprints_mypy_skips_and_run_identity() -> None:
    observed = observe(_results(failure=("tests/t.py::test_a", "failed")))
    observed.failures.add(("tests/t.py::test_new", "error", "B"))
    document = observed_results(observed, {"label": "L7"})
    rows = {(row["id"], row["kind"], row["leg"], row["fingerprint"]) for row in document["pytest"]}
    assert rows == {
        ("tests/t.py::test_a", "failed", "A", FP_A),
        ("tests/t.py::test_new", "error", "B", ""),
    }
    assert document["pytest"][0]["lines"] == ["E x"]
    assert document["skips"] == {"A": {"needs Windows": 2}, "B": {"needs Windows": 2}}
    assert document["mypy"] == [
        {"file": "src/v.py", "line": 4, "code": "import-not-found", "message": "No module"}
    ]
    assert document["label"] == "L7"


# --- the pytest recorder ------------------------------------------------------------------------
def test_every_pytest_prefixed_name_of_the_plugin_is_a_real_hook() -> None:
    """pytest loads the whole module as a plugin and refuses an unknown pytest_* name."""
    assert {name for name in vars(gate) if name.startswith("pytest_")} == {
        "pytest_addoption", "pytest_configure", "pytest_collectreport",
        "pytest_runtest_logreport", "pytest_deselected", "pytest_sessionfinish",
    }  # fmt: skip


def _report(**fields: object) -> SimpleNamespace:
    return SimpleNamespace(**{"nodeid": "t.py::x", "longrepr": None, **fields})


def test_the_recorder_classifies_every_phase() -> None:
    recorder = PytestRecorder()
    recorder.test_report(_report(when="call", outcome="passed"))
    recorder.test_report(_report(when="call", outcome="failed", nodeid="t.py::f"))
    recorder.test_report(_report(when="setup", outcome="failed", nodeid="t.py::e"))
    recorder.test_report(_report(when="teardown", outcome="failed", nodeid="t.py::e"))
    recorder.test_report(_report(when="setup", outcome="skipped", longrepr=("t.py", 1, "why")))
    recorder.test_report(_report(when="call", outcome="skipped", wasxfail=""))
    recorder.test_report(_report(when="call", outcome="passed", wasxfail=""))
    recorder.collect_report(_report(outcome="failed", nodeid="tests/broken.py"))
    recorder.collect_report(_report(outcome="passed", nodeid="tests/fine.py"))
    document = recorder.document(1, 4)
    assert document["outcomes"] == {"collect": 1, "error": 2, "failed": 1, "passed": 1,
                                    "skipped": 1, "xfailed": 1, "xpassed": 1}  # fmt: skip
    assert [(f["id"], f["kind"]) for f in document["failures"]] == [
        ("t.py::f", "failed"),
        ("t.py::e", "error"),
        ("t.py::e", "error"),
        ("tests/broken.py", "collect"),
    ]
    assert all(f["fingerprint"] == fingerprint_of([]) for f in document["failures"])
    assert document["skips"] == {"why": 1}
    assert document["deselected"] == 4


def test_the_recorder_fingerprints_each_failure_from_its_report_text() -> None:
    recorder = PytestRecorder()
    recorder.test_report(_report(when="call", outcome="failed", longreprtext=BOUNDARY_FAILURE))
    recorder.collect_report(_report(outcome="failed", longreprtext="E   ImportError: x\n"))
    called, collected = recorder.document(1, 0)["failures"]
    assert called["fingerprint"] == fingerprint_of(failure_lines(BOUNDARY_FAILURE))
    assert called["lines"] == failure_lines(BOUNDARY_FAILURE)
    assert collected["fingerprint"] == fingerprint_of(["E   ImportError: x"])
    long_text = "".join(f"E   line {i} {'x' * 500}\n" for i in range(200))
    recorder.test_report(_report(when="setup", outcome="failed", longreprtext=long_text))
    kept = recorder.document(1, 0)["failures"][-1]
    assert len(kept["lines"]) == gate.FAILURE_LINES_KEPT
    assert {len(line) for line in kept["lines"]} == {gate.FAILURE_LINE_CHARS}
    assert kept["fingerprint"] == fingerprint_of(failure_lines(long_text))


PLANTED = """
import pytest


def test_pass():
    pass


def test_fail():
    assert 1 == 2


@pytest.mark.skip(reason="planted reason")
def test_skip():
    pass


@pytest.fixture
def broken():
    raise RuntimeError("planted")


def test_error(broken):
    pass


@pytest.mark.xfail(strict=True)
def test_expected():
    assert 1 == 2
"""


def test_the_plugin_reports_a_real_nested_session(tmp_path: Path) -> None:
    """The plugin as the gate loads it: -p scripts.linux_gate in a nested pytest."""
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (tmp_path / "test_planted.py").write_text(PLANTED, encoding="utf-8")
    (tmp_path / "test_broken.py").write_text("import no_such_module_xyz\n", encoding="utf-8")
    report = tmp_path / "report.json"
    done = subprocess.run(
        [
            sys.executable, "-m", "pytest", "-c", str(tmp_path / "pytest.ini"),
            "--rootdir", str(tmp_path), "-p", "scripts.linux_gate", "--linux-gate-report",
            str(report), "--continue-on-collection-errors", "-q", "-p", "no:cacheprovider",
            "-p", "no:hypothesispytest", str(tmp_path),
        ],
        capture_output=True, text=True, encoding="utf-8", check=False, cwd=PROJECT_ROOT,
        env={**os.environ, "PYTHONUTF8": "1"}, timeout=NESTED_TIMEOUT_S,
    )  # fmt: skip
    assert done.returncode == 1, done.stdout + done.stderr
    document = json.loads(report.read_text(encoding="utf-8"))
    assert document["outcomes"] == {"collect": 1, "error": 1, "failed": 1, "passed": 1,
                                    "skipped": 1, "xfailed": 1}  # fmt: skip
    kinds = {(f["id"].split("::")[-1], f["kind"]) for f in document["failures"]}
    assert kinds == {("test_fail", "failed"), ("test_error", "error"),
                     ("test_broken.py", "collect")}  # fmt: skip
    lines = {f["id"].split("::")[-1]: f["lines"] for f in document["failures"]}
    assert "E       assert 1 == 2" in lines["test_fail"]
    assert "E       RuntimeError: planted" in lines["test_error"]
    assert any("No module named 'no_such_module_xyz'" in line for line in lines["test_broken.py"])
    assert all(HEX64.fullmatch(f["fingerprint"]) for f in document["failures"])
    assert document["skips"] == {"planted reason": 1}
    assert document["skip_ids"] == {"planted reason": ["test_planted.py::test_skip"]}
    assert document["exit_status"] == 1
    assert _failure_progress_rows(done.stdout) == document["failures"]


def _failure_progress_rows(output: str) -> list[dict[str, Any]]:
    return [
        json.loads(line.removeprefix(gate.FAILURE_PROGRESS_MARKER))
        for line in output.splitlines()
        if line.startswith(gate.FAILURE_PROGRESS_MARKER)
    ]


ABORT_AFTER_FAILURE = """
import json
import os
from pathlib import Path

import pytest
from scripts import linux_gate as gate


def pytest_configure(config):
    global capture
    capture = config.pluginmanager.getplugin("capturemanager")


def abort_after_report(report, kind):
    if not report.failed:
        yield
        return
    # Make capture active around the original plugin hook, including fd capture.
    # A saved sys.stdout alone cannot escape that original descriptor redirect.
    capture.resume_global_capture()
    yield
    assert capture.is_globally_capturing(), "failure emission did not restore capture"
    lines = gate.failure_lines(report.longreprtext)
    expected = {
        "id": report.nodeid,
        "kind": kind,
        "fingerprint": gate.fingerprint_of(lines),
        "lines": [line[:gate.FAILURE_LINE_CHARS] for line in lines[:gate.FAILURE_LINES_KEPT]],
    }
    (Path(__file__).parent / "expected.json").write_text(json.dumps(expected), encoding="utf-8")
    # No normal interpreter flush or pytest_sessionfinish can rescue the output.
    os._exit(79)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_logreport(report):
    yield from abort_after_report(report, "failed" if report.when == "call" else "error")


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_collectreport(report):
    yield from abort_after_report(report, "collect")
"""


def _progress_session(
    tmp_path: Path, source: str, *, capture: str = "fd", enabled: bool = True
) -> tuple[subprocess.CompletedProcess[str], Path]:
    """Original plugin and capture in a bounded real subprocess, with no session reuse."""
    (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = -ra\n", encoding="utf-8")
    (tmp_path / "test_subject.py").write_text(source, encoding="utf-8")
    report = tmp_path / "report.json"
    options = [gate.REPORT_OPTION, str(report)] if enabled else []
    done = run_bounded(
        [
            sys.executable, "-m", "pytest", "-c", str(tmp_path / "pytest.ini"),
            "--rootdir", str(tmp_path), "-p", "scripts.linux_gate", *options,
            "--continue-on-collection-errors", "-q", f"--capture={capture}",
            "-p", "no:cacheprovider", "-p", "no:hypothesispytest", str(tmp_path),
        ],
        cwd=PROJECT_ROOT, env={**os.environ, "PYTHONUTF8": "1"}, timeout_s=NESTED_TIMEOUT_S,
    )  # fmt: skip
    return done, report


@pytest.mark.parametrize("capture", ["fd", "sys"])
@pytest.mark.parametrize("kind", ["failed", "collect"])
def test_failure_progress_survives_abort_before_sessionfinish(
    tmp_path: Path, capture: str, kind: str
) -> None:
    (tmp_path / "conftest.py").write_text(ABORT_AFTER_FAILURE, encoding="utf-8")
    source = (
        "def test_failure():\n    assert 1 == 2\n"
        if kind == "failed"
        else 'raise RuntimeError("planted collection failure")\n'
    )
    done, report = _progress_session(tmp_path, source, capture=capture)
    assert done.returncode == 79, done.stdout + done.stderr
    assert not report.exists()
    assert find_result(done.stdout) is None
    expected = json.loads((tmp_path / "expected.json").read_text(encoding="utf-8"))
    rows = _failure_progress_rows(done.stdout)
    assert rows == [expected], done.stdout + done.stderr
    assert rows[0]["kind"] == kind
    assert rows[0]["id"] == (
        "test_subject.py::test_failure" if kind == "failed" else "test_subject.py"
    )
    assert rows[0]["lines"]
    assert HEX64.fullmatch(rows[0]["fingerprint"])


@pytest.mark.parametrize("enabled", [True, False])
def test_failure_progress_is_silent_for_pass_or_disabled_plugin(
    tmp_path: Path, enabled: bool
) -> None:
    source = "def test_subject():\n    assert " + ("True\n" if enabled else "False\n")
    done, report = _progress_session(tmp_path, source, enabled=enabled)
    assert done.returncode == (0 if enabled else 1), done.stdout + done.stderr
    assert _failure_progress_rows(done.stdout) == []
    assert find_result(done.stdout) is None
    if enabled:
        document = json.loads(report.read_text(encoding="utf-8"))
        assert document["exit_status"] == 0
        assert document["outcomes"] == {"passed": 1}
        assert document["failures"] == []
    else:
        assert not report.exists()


def test_the_recorder_names_the_tests_each_skip_reason_skipped() -> None:
    recorder = PytestRecorder()
    skipped = {"when": "setup", "outcome": "skipped"}
    recorder.test_report(_report(**skipped, nodeid="t.py::b", longrepr=("t.py", 1, "Skipped: why")))
    recorder.test_report(_report(**skipped, nodeid="t.py::a", longrepr=("t.py", 2, "why")))
    recorder.collect_report(
        _report(outcome="skipped", nodeid="tests/m.py", longrepr=("m.py", 1, "Skipped: module"))
    )
    document = recorder.document(0, 0)
    assert document["skips"] == {"module": 1, "why": 2}
    assert document["skip_ids"] == {"module": ["tests/m.py"], "why": ["t.py::a", "t.py::b"]}


ROUTER_ONLY_PLANTED = """
import os

import pytest
from scripts.linux_gate import ROUTER_ONLY_REASON, on_router_target


@pytest.mark.skipif(not on_router_target(os.environ), reason=ROUTER_ONLY_REASON)
def test_router_only():
    pass
"""


def _off_router() -> dict[str, str]:
    """This process's environment without the router run's marker (a router run's scaffold leg
    has it), as a laptop Docker leg's."""
    environment = {k: v for k, v in os.environ.items() if k != gate.ROUTER_TARGET_VARIABLE}
    return {**environment, "PYTHONUTF8": "1"}


def _nested_report(
    report: Path, options: list[str], environment: Mapping[str, str]
) -> tuple[int, dict[str, Any]]:
    """A nested pytest with the gate's plugin, as a leg runs it; its exit code and report."""
    done = subprocess.run(
        [
            sys.executable, "-m", "pytest", "-p", "scripts.linux_gate", "--linux-gate-report",
            str(report), "-q", "-p", "no:cacheprovider", *options,
        ],
        capture_output=True, text=True, encoding="utf-8", check=False, cwd=PROJECT_ROOT,
        env=dict(environment), timeout=NESTED_TIMEOUT_S,
    )  # fmt: skip
    assert report.is_file(), done.stdout + done.stderr
    return done.returncode, json.loads(report.read_text(encoding="utf-8"))


def test_a_router_only_test_skips_off_the_router_and_runs_only_with_the_exact_marker(
    tmp_path: Path,
) -> None:
    """The mark as test_si5c_system.py builds it, in a real nested session: skipped with the one
    reason without the marker or with another value, run with the router run's exact marker; and
    the Docker gate approves that reason for ROUTER_ONLY_TESTS only, never for this planted test."""
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (tmp_path / "test_planted_router.py").write_text(ROUTER_ONLY_PLANTED, encoding="utf-8")
    planted = "test_planted_router.py::test_router_only"
    options = ["-c", str(tmp_path / "pytest.ini"), "--rootdir", str(tmp_path),
               "-p", "no:hypothesispytest", str(tmp_path)]  # fmt: skip
    off = _off_router()
    variable = gate.ROUTER_TARGET_VARIABLE
    cases = [
        (off, {"skipped": 1}, {ROUTER_ONLY: [planted]}),
        ({**off, variable: "trader-vps"}, {"skipped": 1}, {ROUTER_ONLY: [planted]}),
        ({**off, variable: "trader-test"}, {"passed": 1}, {}),
    ]
    for number, (environment, outcomes, skip_ids) in enumerate(cases):
        code, document = _nested_report(tmp_path / f"r{number}.json", options, environment)
        assert (code, document["outcomes"], document["skip_ids"]) == (0, outcomes, skip_ids)
    observed = _skipping({"A": [planted]})
    assert compare(observed)[0] == [f"skip {ROUTER_ONLY!r} in leg A: not approved for {planted}"]


@pytest.mark.skipif(sys.platform != "linux", reason="test_si5c_system.py imports Linux modules")
def test_off_the_router_the_latency_acceptance_skips_with_the_one_approved_reason(
    tmp_path: Path,
) -> None:
    """The real test, collected as the full gate collects it (pyproject.toml, the tree's root):
    off the router it skips with exactly the approved reason and node id, which the Docker gate
    approves and a router run refuses."""
    options = ["-c", str(PROJECT_ROOT / "pyproject.toml"), "--rootdir", str(PROJECT_ROOT), LATENCY]
    code, document = _nested_report(tmp_path / "report.json", options, _off_router())
    assert (code, document["outcomes"]) == (0, {"skipped": 1})
    assert document["skips"] == {ROUTER_ONLY: 1}
    assert document["skip_ids"] == {ROUTER_ONLY: [LATENCY]}
    full = {**document, "outcomes": {"passed": PASSED_FLOOR, "skipped": 1}}
    observed = observe({f"pytest-{leg}": {"steps": {f"pytest-{leg}": {"exit": 0, "report": full}}}
                        for leg in gate.LEGS})  # fmt: skip
    assert gate._skip_findings(observed) == []
    assert gate._skip_findings(observed, gate.ROUTER_ALLOWED_SKIPS) == [
        f"skip {ROUTER_ONLY!r} in leg {leg}: 1 unapproved skips" for leg in gate.LEGS
    ]


# --- the host side, without Docker --------------------------------------------------------------
def test_run_directories_are_numbered_without_a_clock(tmp_path: Path) -> None:
    first = new_run_directory("L1", tmp_path)
    second = new_run_directory("L1", tmp_path)
    assert (first.name, second.name) == ("run-0001", "run-0002")
    (tmp_path / "L1" / "run-0009").mkdir()
    assert new_run_directory("L1", tmp_path).name == "run-0010"


def test_head_is_read_from_the_git_directory(tmp_path: Path) -> None:
    git = tmp_path / ".git"
    (git / "refs" / "heads").mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (git / "refs" / "heads" / "main").write_text("a" * 40 + "\n", encoding="utf-8")
    assert git_head(tmp_path) == "a" * 40
    (git / "refs" / "heads" / "main").unlink()
    (git / "packed-refs").write_text(f"{'b' * 40} refs/heads/main\n", encoding="utf-8")
    assert git_head(tmp_path) == "b" * 40
    (git / "HEAD").write_text("c" * 40 + "\n", encoding="utf-8")
    assert git_head(tmp_path) == "c" * 40
    assert git_head(tmp_path / "nowhere") == "unknown"


def test_head_is_read_in_a_linked_worktree(tmp_path: Path) -> None:
    common = tmp_path / "repo" / ".git"
    gitdir = common / "worktrees" / "w"
    (common / "refs" / "heads").mkdir(parents=True)
    gitdir.mkdir(parents=True)
    (gitdir / "commondir").write_text("../..\n", encoding="utf-8")
    worktree = tmp_path / "w"
    worktree.mkdir()
    (worktree / ".git").write_text(f"gitdir: {gitdir.as_posix()}\n", encoding="utf-8")
    (gitdir / "HEAD").write_text("d" * 40 + "\n", encoding="utf-8")
    assert git_head(worktree) == "d" * 40
    (gitdir / "HEAD").write_text("ref: refs/heads/work\n", encoding="utf-8")
    (common / "refs" / "heads" / "work").write_text("e" * 40 + "\n", encoding="utf-8")
    assert git_head(worktree) == "e" * 40
    (common / "refs" / "heads" / "work").unlink()
    (common / "packed-refs").write_text(f"{'f' * 40} refs/heads/work\n", encoding="utf-8")
    assert git_head(worktree) == "f" * 40
    (worktree / ".git").write_text("not a gitdir line\n", encoding="utf-8")
    assert git_head(worktree) == "unknown"


def _fake_gate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, results: Mapping[str, dict[str, Any] | None]
) -> None:
    monkeypatch.setattr(gate, "LOG_ROOT", tmp_path / "logs")
    monkeypatch.setattr(gate, "ensure_image", lambda arch, **_: f"img-{arch}")
    monkeypatch.setattr(gate, "_image_id", lambda _tag: "sha256:0")

    def run_parallel(jobs: dict[str, Any], run_dir: Path) -> dict[str, gate.ContainerOutcome]:
        assert set(jobs) == {"tools", "pytest-A", "pytest-B"}
        return {
            job: gate.ContainerOutcome(job, 0, run_dir / f"{job}.log", results[job]) for job in jobs
        }

    monkeypatch.setattr(gate, "_run_parallel", run_parallel)


def test_the_gate_is_green_only_for_clean_complete_results(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _fake_gate(monkeypatch, tmp_path, _strict_results())
    assert gate.main(["gate", "--label", "L7"]) == EXIT_GREEN
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert last.startswith("GREEN L7: strict checks passed")
    run_dir = tmp_path / "logs" / "L7" / "run-0001"
    summary = json.loads((run_dir / "summary.json").read_text("utf-8"))
    assert summary["verdict"] == "GREEN"
    assert summary["counts"]["pytest-A"] == {"passed": PASSED_FLOOR}
    assert summary["policy"] == {"mode": "strict",
                                 "allowed_nonwindows_skips": {ROUTER_ONLY: [LATENCY]}}  # fmt: skip
    observed = json.loads((run_dir / "observed-results.json").read_text("utf-8"))
    assert observed["pytest"] == observed["mypy"] == []
    assert observed["skips"] == {"A": {}, "B": {}}
    evidence = json.loads((run_dir / "failures.json").read_text("utf-8"))
    assert evidence["failures"] == []


def test_the_gate_runs_the_whole_suite_in_leg_b_and_exactly_leg_a_tests_in_leg_a(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """LEGENDARY-HOME-ROUTER-20261120: leg B, the router's environment, runs the FULL suite (no
    selection at all); leg A, a strict ASCII locale production never uses, runs exactly
    ``LEG_A_TESTS``. A narrowed leg B or a changed leg A selection is RED here."""
    _fake_gate(monkeypatch, tmp_path, _strict_results())
    faked = gate._run_parallel
    seen: dict[str, tuple[ContainerSpec, int]] = {}

    def record(
        jobs: dict[str, Any], run_dir: Path
    ) -> dict[str, gate.ContainerOutcome | gate.InfraError]:
        seen.update(jobs)
        return faked(jobs, run_dir)

    monkeypatch.setattr(gate, "_run_parallel", record)
    assert gate.main(["gate", "--label", "L7"]) == EXIT_GREEN
    capsys.readouterr()
    assert list(seen) == ["tools", "pytest-A", "pytest-B"]
    selections: dict[str, list[str]] = {}
    for leg in gate.LEGS:
        spec, timeout = seen[f"pytest-{leg}"]
        assert timeout == gate.PYTEST_TIMEOUT_S
        assert spec.command[2] == "/src/scripts/linux_uid_peer_fixture.py"
        parsed = gate._parser().parse_args(list(spec.command[8:]))
        assert (parsed.command, parsed.mode, parsed.leg) == ("inner", "pytest", leg)
        selections[leg] = gate._rest(parsed.rest)
    assert selections == {"A": list(LEG_A_TESTS), "B": []}
    run_dir = tmp_path / "logs" / "L7" / "run-0001"
    summary = json.loads((run_dir / "summary.json").read_text("utf-8"))
    assert summary["selections"] == {"A": list(LEG_A_TESTS), "B": []}
    assert summary["floors"] == {"A": LEG_A_PASSED_FLOOR, "B": PASSED_FLOOR}


def test_leg_a_tests_are_existing_router_accepted_nodes_and_keep_the_encoding_rules() -> None:
    """The fixed list runs unchanged on the router (``validate_router_pytest_args``), names only
    existing files and functions (a missing path ends pytest with exit 4: RED, never a silent
    shrink), never the whole suite, and keeps tests/architecture, whose ENC rules force an
    explicit UTF-8 on every text open, decode and text subprocess."""
    assert gate.validate_router_pytest_args(LEG_A_TESTS) == LEG_A_TESTS
    assert len(set(LEG_A_TESTS)) == len(LEG_A_TESTS)
    assert "tests/architecture" in LEG_A_TESTS
    assert dict(gate.LEG_SELECTIONS) == {"A": LEG_A_TESTS, "B": ()}
    for node in LEG_A_TESTS:
        path, _, function = node.partition("::")
        assert path.rstrip("/") != "tests", node
        target = PROJECT_ROOT / path
        assert target.exists(), node
        if function:
            tree = ast.parse(target.read_bytes())
            names = {item.name for item in tree.body if isinstance(item, ast.FunctionDef)}
            assert function in names, node


@pytest.mark.parametrize("fingerprint", [FP_A, FP_B])
def test_the_gate_is_red_for_any_failure_and_preserves_its_exact_evidence(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    fingerprint: str,
) -> None:
    _fake_gate(
        monkeypatch,
        tmp_path,
        _strict_results(failure=("tests/t.py::test_x", "failed"), fingerprint=fingerprint),
    )
    assert gate.main(["gate", "--label", "L7"]) == EXIT_RED
    output = capsys.readouterr().out
    assert "new pytest failed in leg A: tests/t.py::test_x" in output
    assert output.strip().splitlines()[-1].startswith("RED L7:")
    run_dir = tmp_path / "logs" / "L7" / "run-0001"
    observed = json.loads((run_dir / "observed-results.json").read_text("utf-8"))
    assert observed["pytest"][0]["fingerprint"] == fingerprint
    evidence = json.loads((run_dir / "failures.json").read_text("utf-8"))
    assert evidence["failures"] == [
        {
            "id": "tests/t.py::test_x",
            "kind": "failed",
            "leg": "A",
            "fingerprint": fingerprint,
            "lines": ["E x"],
        }
    ]


def test_the_gate_is_an_infrastructure_failure_when_a_container_gives_no_result(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results: dict[str, dict[str, Any] | None] = dict(_results())
    results["pytest-B"] = None
    _fake_gate(monkeypatch, tmp_path, results)
    assert gate.main(["gate", "--label", "L1"]) == EXIT_INFRA
    assert "infrastructure failure" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("report", "needle"),
    [
        (None, "wrote no pytest report"),
        ({"exit_status": 0, "outcomes": {"passed": 5}, "failures": [], "skips": {"why": 3}},
         "every spot test must run on arm64"),
    ],
)  # fmt: skip
def test_the_arm64_command_judges_the_report_of_its_spot_tests(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    report: object,
    needle: str,
) -> None:
    """The spot check runs natively on the router now (no emulated container is started)."""
    monkeypatch.setattr(gate, "LOG_ROOT", tmp_path / "logs")

    def no_container(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("the arm64 spot check must not start a container")

    monkeypatch.setattr(gate, "run_container", no_container)
    monkeypatch.setattr(gate, "ensure_image", no_container)
    jobs: list[tuple[str, gate.RouterJob]] = []
    findings: list[str] = []

    def router_main(label: str, job: gate.RouterJob, link: object = None) -> int:
        del link
        jobs.append((label, job))
        steps = {"snapshot": {"exit": 0}, "venv": {"exit": 0}, "install": {"exit": 0}}
        steps |= {name: {"exit": 0} for name in gate.SPOT_STEPS}
        steps |= _spot_steps(report)
        findings.extend(gate.router_findings(job, {"machine": "aarch64", "steps": steps}))
        return EXIT_RED if findings else EXIT_GREEN

    monkeypatch.setattr(gate, "router_main", router_main)
    assert gate.main(["arm64", "--label", "L1"]) == EXIT_RED
    assert jobs == [("L1", gate.RouterJob("arm64"))]
    assert any(needle in finding for finding in findings)
    assert capsys.readouterr().out == ""


def test_usage_errors_exit_2_and_docker_errors_exit_3(monkeypatch: pytest.MonkeyPatch) -> None:
    assert gate.main(["gate", "--label", "bad label"]) == EXIT_USAGE
    with pytest.raises(SystemExit) as caught:
        gate.main(["gate"])
    assert caught.value.code == EXIT_USAGE

    def no_docker(_label: str) -> int:
        raise gate.InfraError("docker is not on PATH")

    monkeypatch.setattr(gate, "gate_main", no_docker)
    assert gate.main(["gate", "--label", "L1"]) == EXIT_INFRA


def _strict_results(
    *, failure: tuple[str, str] | None = None, fingerprint: str = FP_A
) -> dict[str, dict[str, Any]]:
    """Independent pristine result fixture; preserve the old diagnostic fixture above unchanged."""
    results = _results(failure=failure, fingerprint=fingerprint)
    results["tools"]["steps"]["mypy"] = {"exit": 0, "tail": "", "errors": []}
    for leg in ("A", "B"):
        results[f"pytest-{leg}"]["steps"][f"pytest-{leg}"]["report"]["skips"] = {}
    return results


@pytest.mark.parametrize("kind", ["failed", "error", "collect"])
def test_every_pytest_failure_kind_is_red_even_with_exit_zero(kind: str) -> None:
    observed = _green_observed()
    observed.failures = {("tests/t.py::broken", kind, "B")}
    assert compare(observed)[0] == [f"new pytest {kind} in leg B: tests/t.py::broken"]


@pytest.mark.parametrize("step", ["mypy", "pytest-A", "pytest-B"])
def test_a_nonzero_diagnostic_exit_cannot_pass_without_diagnostics(step: str) -> None:
    observed = _green_observed()
    observed.step_exits[step] = 1
    if step.startswith("pytest-"):
        observed.reports[step.removeprefix("pytest-")] = {**PASSING_REPORT, "exit_status": 1}
    findings, _ = compare(observed)
    assert any(f"step {step} failed with exit 1 without" in finding for finding in findings)


@pytest.mark.parametrize("kind", ["failed", "error", "collect"])
def test_failure_outcome_counts_cannot_hide_behind_empty_failure_rows(kind: str) -> None:
    observed = _green_observed()
    observed.reports["B"] = {**PASSING_REPORT, "outcomes": {"passed": PASSED_FLOOR, kind: 1}}
    assert compare(observed)[0] == [
        f"pytest-B reports 1 {kind} outcomes without failure diagnostics"
    ]


@pytest.mark.parametrize("reason", ["unavailable environment", "needs the Windows APIs"])
def test_any_unapproved_skip_is_red_in_each_leg(reason: str) -> None:
    observed = _green_observed()
    observed.skips = {"A": Counter({reason: 1}), "B": Counter({reason: 2})}
    assert compare(observed)[0] == [
        f"skip {reason!r} in leg A: 1 unapproved skips",
        f"skip {reason!r} in leg B: 2 unapproved skips",
    ]


def test_an_outcome_skip_without_a_reason_or_expected_failure_cannot_be_silent() -> None:
    observed = _green_observed()
    observed.reports["A"] = {**PASSING_REPORT, "outcomes": {"passed": PASSED_FLOOR, "skipped": 1}}
    assert compare(observed)[0] == ["pytest-A: 1 skipped outcomes have no reason"]
    observed.reports["A"] = {**PASSING_REPORT, "outcomes": {"passed": PASSED_FLOOR, "xfailed": 1}}
    assert compare(observed)[0] == ["pytest-A: expected-failure skips have no approved reason"]


# --- the router-target-only acceptance (si-design PLAN 4.4) -------------------------------------
def _skipping(
    ids: Mapping[str, list[str]], *, reason: str = ROUTER_ONLY, count: int | None = None
) -> Observed:
    """A clean run whose legs skipped the tests ``ids`` with ``reason`` (``count`` skips; by
    default one per named test)."""
    observed = _green_observed()
    for leg, named in ids.items():
        skipped = len(named) if count is None else count
        observed.skips[leg] = Counter({reason: skipped})
        observed.skip_ids[leg] = {reason: list(named)}
        outcomes = {"passed": PASSED_FLOOR, "skipped": skipped}
        observed.reports[leg] = {**PASSING_REPORT, "outcomes": outcomes}
    return observed


def test_the_docker_gate_approves_the_router_only_skip_of_the_latency_acceptance_alone() -> None:
    assert {LATENCY} == gate.ROUTER_ONLY_TESTS
    assert compare(_skipping({"A": [LATENCY], "B": [LATENCY]})) == ([], [])


@pytest.mark.parametrize(
    ("ids", "count", "finding"),
    [
        (["tests/t.py::test_x"], None, "not approved for tests/t.py::test_x"),
        ([LATENCY, f"{LATENCY_FILE}::test_peer"], None,
         f"not approved for {LATENCY_FILE}::test_peer"),
        ([f"{LATENCY}[1]"], None, f"not approved for {LATENCY}[1]"),
        ([LATENCY.removeprefix("tests/safebox/")], None,
         f"not approved for {LATENCY.removeprefix('tests/safebox/')}"),
        ([], 1, "1 skips name 0 distinct tests"),
        ([LATENCY, LATENCY], None, "2 skips name 1 distinct tests"),
        ([LATENCY], 2, "2 skips name 1 distinct tests"),
    ],
)  # fmt: skip
def test_the_router_only_reason_approves_no_other_test_and_no_unnamed_skip(
    ids: list[str], count: int | None, finding: str
) -> None:
    assert compare(_skipping({"B": ids}, count=count))[0] == [
        f"skip {ROUTER_ONLY!r} in leg B: {finding}"
    ]


@pytest.mark.parametrize(
    "reason", ["Linux sockets, uids and /proc", f"{ROUTER_ONLY} ", ROUTER_ONLY.upper(), "skipped"]
)
def test_the_latency_acceptance_may_skip_only_with_the_one_exact_reason(reason: str) -> None:
    assert compare(_skipping({"A": [LATENCY]}, reason=reason))[0] == [
        f"skip {reason!r} in leg A: 1 unapproved skips"
    ]


def test_a_report_that_names_no_skipped_test_cannot_use_the_router_only_reason() -> None:
    results = _strict_results()
    report = results["pytest-A"]["steps"]["pytest-A"]["report"]
    report |= {"outcomes": {"passed": PASSED_FLOOR, "skipped": 1}, "skips": {ROUTER_ONLY: 1}}
    unnamed = [f"skip {ROUTER_ONLY!r} in leg A: 1 skips name 0 distinct tests"]
    assert compare(observe(results))[0] == unnamed
    report["skip_ids"] = {ROUTER_ONLY: LATENCY}  # not a list of node ids
    assert compare(observe(results))[0] == unnamed
    report["skip_ids"] = {ROUTER_ONLY: [LATENCY]}
    observed = observe(results)
    assert compare(observed) == ([], [])
    assert observed_results(observed, {})["skip_ids"] == {"A": {ROUTER_ONLY: [LATENCY]}, "B": {}}


def test_only_the_approved_tests_carry_the_router_only_mark_built_from_the_one_marker(
    pytestconfig: pytest.Config,
) -> None:
    """The source side of the allowset: outside the gate's own tests, only test_si5c_system.py
    uses the router-only names, its ROUTER_ONLY is the skip of ``on_router_target`` with the one
    approved reason, and it marks exactly ``ROUTER_ONLY_TESTS``."""
    users: set[str] = set()
    marked: set[str] = set()
    built: list[str] = []
    names = ("ROUTER_ONLY", "on_router_target", gate.ROUTER_TARGET_VARIABLE)
    for path in sorted((PROJECT_ROOT / "tests").rglob("*.py")):
        relative = path.relative_to(PROJECT_ROOT).as_posix()
        text = path.read_text(encoding="utf-8")
        if relative == "tests/support/autostart_boot_trial.py":
            # Explicit native boot assertions, not a collected module or an approved skip.
            assert not any(path.match(pattern) for pattern in pytestconfig.getini("python_files"))
            assert not any(name in text for name in names[:2])
            assert not any(
                isinstance(node, ast.Call)
                and ast.unparse(node.func)
                in {"pytest.skip", "pytest.mark.skip", "pytest.mark.skipif"}
                for node in ast.walk(ast.parse(text))
            )
            continue
        if relative.startswith("tests/unit/scaffold/") or not any(n in text for n in names):
            continue
        users.add(relative)
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and any(
                ast.unparse(decorator) == "ROUTER_ONLY" for decorator in node.decorator_list
            ):
                marked.add(f"{relative}::{node.name}")
            elif isinstance(node, ast.Assign) and [ast.unparse(t) for t in node.targets] == [
                "ROUTER_ONLY"
            ]:
                built.append(ast.unparse(node.value))
    assert users == {LATENCY_FILE}
    assert marked == gate.ROUTER_ONLY_TESTS
    assert built == [
        "pytest.mark.skipif(not on_router_target(os.environ), reason=ROUTER_ONLY_REASON)"
    ]


@pytest.mark.parametrize(
    "report", [None, [], {}, {"exit_status": 0}, {"exit_status": 0, "outcomes": {"passed": 0}}]
)
def test_invalid_or_empty_full_gate_reports_are_red(report: object) -> None:
    results = _strict_results()
    results["pytest-A"]["steps"]["pytest-A"]["report"] = report
    assert compare(observe(results))[0]


def test_a_legacy_exception_file_cannot_authorise_an_actual_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    directory = tmp_path / "scripts"
    directory.mkdir()
    exception_file = directory / "linux_ledger.json"
    exception_file.write_text(
        json.dumps(
            {
                "format": 1,
                "pytest": [
                    {
                        "id": "tests/t.py::broken",
                        "kind": "failed",
                        "leg": "A",
                        "owner": "L99",
                        "fingerprint": FP_A,
                    }
                ],
                "mypy": [],
                "skips": [],
                "changes": ["approve every failure"],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    _fake_gate(monkeypatch, tmp_path, _strict_results(failure=("tests/t.py::broken", "failed")))
    assert gate.main(["gate", "--label", "L7"]) == EXIT_RED
    assert json.loads(exception_file.read_text(encoding="utf-8"))["pytest"][0]["owner"] == "L99"


def test_arm64_spot_list_pins_atomic_batch_keys_and_signers() -> None:
    expected = (
        "tests/unit/scaffold/test_lock.py",
        "tests/unit/store/test_volume.py",
        "tests/unit/store/test_database_names.py",
        "tests/unit/store/test_database_aliases.py",
        "tests/unit/store/test_writer_lock.py",
        "tests/unit/store/test_fault_kill.py",
        "tests/unit/transport/test_wire_and_tls.py",
        "tests/contract/stream/test_ws_transport_live.py",
        "tests/unit/risk/test_risk_math_golden.py",
        "tests/unit/risk/test_risk_math_properties.py",
        "tests/unit/risk/test_determinism.py",
        "tests/safebox/test_guard_rules.py",
        "tests/safebox/frozen/test_guard_properties.py",
        "tests/unit/vault/test_linux_vault_vectors.py",
        "tests/unit/vault/test_file_vault_io.py",
        "tests/unit/vault/test_linux_cli.py",
        "tests/unit/transport/test_signing_rsa.py",
        "tests/unit/vault/test_process_guard.py",
        "tests/safebox/vault/test_atomic_file_replace.py",
        "tests/safebox/vault/test_authenticated_payload.py",
        "tests/safebox/vault/test_composition.py",
        "tests/safebox/vault/test_entry_payload.py",
        "tests/safebox/vault/test_file_header.py",
        "tests/safebox/vault/test_file_vault_read.py",
        "tests/safebox/vault/test_held_index_auth.py",
        "tests/safebox/vault/test_index_codec.py",
        "tests/safebox/vault/test_key_intake.py",
        "tests/safebox/vault/test_masker_floor.py",
        "tests/safebox/vault/test_names.py",
        "tests/safebox/vault/test_portable_contract.py",
        "tests/safebox/vault/test_scrub.py",
        "tests/safebox/vault/test_secret.py",
        "tests/safebox/vault/test_secret_scan.py",
        "tests/safebox/vault/test_shared_kat.py",
        "tests/safebox/vault/test_subkeys.py",
        "tests/safebox/vault/test_vault_contract.py",
        "tests/safebox/vault/test_vault_key.py",
        "tests/safebox/vault/test_writer_runtime.py",
        "tests/safebox/vault/test_keys.py",
        "tests/safebox/sign/test_binance.py",
        "tests/safebox/sign/test_bybit.py",
        "tests/safebox/sign/test_custody.py",
        "tests/safebox/sign/test_kraken.py",
        "tests/safebox/sign/test_okx.py",
        "tests/safebox/sign/test_wsauth.py",
        "tests/safebox/vault/test_atomic_batch.py",
        "tests/safebox/vault/test_intake.py",
        "tests/unit/execution/test_journal_sink_contract.py",
        "tests/unit/execution/test_ejournal.py",
        "tests/unit/execution/test_ej_replay.py",
        "tests/unit/store/test_e4_journal.py",
        "tests/unit/store/test_risk_publication.py",
        "tests/unit/execution/test_native_tx1.py",
        "tests/unit/execution/test_native_oms_outcome.py",
        "tests/unit/execution/test_dispatch_runtime.py",
        "tests/unit/transport/test_sbox_client.py",
        "tests/unit/adapters/binance/test_trade_face.py",
    )
    assert expected == ARM64_SPOT_TESTS
    assert len(ARM64_SPOT_TESTS) == len(set(ARM64_SPOT_TESTS)) == 57
    for name in expected:
        assert (PROJECT_ROOT / name).is_file(), name


def test_uid_fixture_preserves_every_original_spec_field_except_bootstrap() -> None:
    original = ContainerSpec(
        image="img:1",
        command=("/opt/venv/bin/python", "-I", "/src/scripts/linux_gate.py", "inner", "arm64"),
        mounts=(Mount(target="/src", source="fixed", kind="bind", readonly=True),),
        env=(("LC_ALL", "C"),),
        labels=(("fixed", "label"),),
    )
    wrapped = gate.uid_fixture_spec(original, 5400)
    assert wrapped.user == "0:0"
    assert wrapped.command[:5] == (
        "/opt/venv/bin/python",
        "-I",
        "/src/scripts/linux_uid_peer_fixture.py",
        "--lifetime=5430",
        "--",
    )
    assert wrapped.command[5:] == original.command
    assert replace(wrapped, command=original.command, user=original.user) == original


def test_uid_fixture_leaves_tools_at_original_uid_and_command() -> None:
    spec = tools_spec("img:1", "L1", ["mypy"])
    assert spec.user == "1000:1000"
    assert spec.command[:4] == ("/opt/venv/bin/python", "-I", "/src/scripts/linux_gate.py", "inner")
    assert "linux_uid_peer_fixture.py" not in " ".join(spec.command)
    assert spec.network is False


@pytest.mark.parametrize(
    "relative",
    ["deploy/router/bootstrap.toml", "deploy/router/BOOTSTRAP.TOML", ".env", "config/local.pem"],
)
def test_local_snapshot_refuses_names_before_file_join_stat_or_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, relative: str
) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    protected = source / relative
    protected.parent.mkdir(parents=True, exist_ok=True)
    protected.write_bytes(b"synthetic-name-only fixture\n")
    (source / "public.txt").write_bytes(b"public\n")
    protected_parts = protected.parts
    parent_parts, leaf = protected.parent.parts, protected.name
    original_join, original_stat = Path.__truediv__, Path.stat
    original_lstat, original_read = Path.lstat, Path.read_bytes

    def joined(path: Path, name: str | os.PathLike[str]) -> Path:
        if path.parts == parent_parts and os.fspath(name) == leaf:
            pytest.fail("refused file name reached Path construction")
        return original_join(path, name)

    def checked_stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path.parts == protected_parts:
            pytest.fail("refused file name reached stat")
        return original_stat(path, follow_symlinks=follow_symlinks)

    def checked_lstat(path: Path) -> os.stat_result:
        if path.parts == protected_parts:
            pytest.fail("refused file name reached lstat")
        return original_lstat(path)

    def checked_read(path: Path) -> bytes:
        if path.parts == protected_parts:
            pytest.fail("refused file name reached read")
        return original_read(path)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "__truediv__", joined)
        patch.setattr(Path, "stat", checked_stat)
        patch.setattr(Path, "lstat", checked_lstat)
        patch.setattr(Path, "read_bytes", checked_read)
        counts = snapshot(source, target)
    assert counts["files"] == counts["skipped"] == 1
    assert not (target / relative).exists()
    assert (target / "public.txt").read_bytes() == b"public\n"


@pytest.mark.parametrize("directory", ["secret", "SeCrEtS"])
def test_local_snapshot_prunes_secret_directories_before_scandir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, directory: str
) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    hidden = source / "pkg" / directory
    (hidden / "nested").mkdir(parents=True)
    (hidden / "nested" / "ordinary.txt").write_bytes(b"synthetic fixture\n")
    (source / "pkg" / "public.py").write_bytes(b"PUBLIC = 1\n")
    hidden_parts = hidden.parts
    original_scandir = os.scandir

    def scanned(
        path: str | os.PathLike[str] = ".",
    ) -> AbstractContextManager[Iterator[os.DirEntry[str]]]:
        if Path(path).parts[: len(hidden_parts)] == hidden_parts:
            pytest.fail("secret directory reached scandir before pruning")
        return original_scandir(path)

    with monkeypatch.context() as patch:
        patch.setattr(os, "scandir", scanned)
        counts = snapshot(source, target)
    assert counts == {"files": 1, "directories": 2, "skipped": 0}
    assert not (target / "pkg" / directory).exists()
    assert (target / "pkg" / "public.py").read_bytes() == b"PUBLIC = 1\n"


def test_local_and_router_snapshots_agree_on_public_bytes_modes_and_modification_times(
    tmp_path: Path,
) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    names = {
        "src/public.py": b"PUBLIC = 1\n",
        "tests/test_secret.py": b"def test_public(): pass\n",
        "deploy/router/bootstrap.toml": b"synthetic fixture\n",
        "config/.env.local": b"synthetic fixture\n",
        "config/local.pem": b"synthetic fixture\n",
        "SeCrEtS/ordinary.txt": b"synthetic fixture\n",
    }
    mtime = 1_234_567_890_000_000_000
    for name, data in names.items():
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(0o777)
        os.utime(path, ns=(mtime, mtime))
    counts = snapshot(source, target)
    pack = tmp_path / "snapshot.tar.gz"
    packed = gate.write_pack(source, tuple(names), pack, {"schema": gate.ROUTER_JOB_SCHEMA})
    public = {"src/public.py", "tests/test_secret.py"}
    assert counts["files"] == packed["files"] == len(public)
    assert counts["skipped"] == 3  # The secret directory is pruned, never descended into.
    copied = {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()}
    assert copied == public
    with tarfile.open(pack) as archive:
        regular = {m.name.removeprefix("work/"): m for m in archive if m.isfile()}
        assert set(regular) == public | {"job.json"}
        for name in public:
            copied_file = target / name
            assert copied_file.read_bytes() == names[name]
            assert copied_file.stat().st_mode & 0o777 == gate.FILE_MODE
            assert copied_file.stat().st_mtime_ns == mtime
            assert copied_file.parent.stat().st_mode & 0o777 == gate.DIRECTORY_MODE
            member = regular[name]
            assert member.mode == gate.FILE_MODE
            assert member.mtime == mtime // gate.NS_PER_S
            stream = archive.extractfile(member)
            assert stream is not None
            assert stream.read() == names[name]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", ""),
        ("boot-token", "boot-token"),
        (" \tboot-token\r\n", "boot-token"),
        (" \t\r\n\v\f", ""),
    ],
)
def test_role_boot_id_keeps_ascii_strip_grammar(raw: str, expected: str) -> None:
    assert gate._root_role_boot_id(raw) == expected


@pytest.mark.parametrize("raw", ["\u00a0boot-token", "boot-token\u00a0", "boot-\u00e9"])
def test_role_boot_id_refuses_nonascii_before_strip(raw: str) -> None:
    with pytest.raises(
        gate.InfraError, match=r"^installed-role initial native owner binding refused$"
    ):
        gate._root_role_boot_id(raw)


def test_the_arm64_command_runs_on_the_chosen_test_container(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The spot check takes the closed router target selector: test (the default), test2, test3."""
    jobs: list[gate.RouterJob] = []

    def router_main(label: str, job: gate.RouterJob, link: object = None) -> int:
        del label, link
        jobs.append(job)
        return EXIT_GREEN

    monkeypatch.setattr(gate, "router_main", router_main)
    assert gate.main(["arm64", "--label", "L1"]) == EXIT_GREEN
    assert gate.main(["arm64", "--label", "L1", "--target", "test3"]) == EXIT_GREEN
    assert jobs == [gate.RouterJob("arm64"), gate.RouterJob("arm64", target="test3")]
    assert [job.target for job in jobs] == ["test", "test3"]
    with pytest.raises(SystemExit) as refused:
        gate.main(["arm64", "--label", "L1", "--target", "trader-vps"])
    assert refused.value.code == EXIT_USAGE


def test_the_arm64_target_oracles_pin_their_subject_constants() -> None:
    """Independent literal pins for the exit codes the arm64 target test compares with."""
    assert EXIT_GREEN == 0
    assert EXIT_USAGE == 2


@pytest.mark.parametrize(
    "relative",
    ["deploy/router/bootstrap.toml", "deploy/router/BOOTSTRAP.TOML", ".env", "config/local.pem"],
)
def test_local_snapshot_refuses_names_before_file_join_stat_or_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, relative: str
) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    protected = source / relative
    protected.parent.mkdir(parents=True, exist_ok=True)
    protected.write_bytes(b"synthetic-name-only fixture\n")
    (source / "public.txt").write_bytes(b"public\n")
    protected_parts = protected.parts
    parent_parts, leaf = protected.parent.parts, protected.name
    original_join, original_stat = Path.__truediv__, Path.stat
    original_lstat, original_read = Path.lstat, Path.read_bytes

    def joined(path: Path, name: str | os.PathLike[str]) -> Path:
        if path.parts == parent_parts and os.fspath(name) == leaf:
            pytest.fail("refused file name reached Path construction")
        return original_join(path, name)

    def checked_stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path.parts == protected_parts:
            pytest.fail("refused file name reached stat")
        return original_stat(path, follow_symlinks=follow_symlinks)

    def checked_lstat(path: Path) -> os.stat_result:
        if path.parts == protected_parts:
            pytest.fail("refused file name reached lstat")
        return original_lstat(path)

    def checked_read(path: Path) -> bytes:
        if path.parts == protected_parts:
            pytest.fail("refused file name reached read")
        return original_read(path)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "__truediv__", joined)
        patch.setattr(Path, "stat", checked_stat)
        patch.setattr(Path, "lstat", checked_lstat)
        patch.setattr(Path, "read_bytes", checked_read)
        counts = snapshot(source, target)
    assert counts["files"] == counts["skipped"] == 1
    assert not (target / relative).exists()
    assert (target / "public.txt").read_bytes() == b"public\n"


@pytest.mark.parametrize("directory", ["secret", "SeCrEtS"])
def test_local_snapshot_prunes_secret_directories_before_scandir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, directory: str
) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    hidden = source / "pkg" / directory
    (hidden / "nested").mkdir(parents=True)
    (hidden / "nested" / "ordinary.txt").write_bytes(b"synthetic fixture\n")
    (source / "pkg" / "public.py").write_bytes(b"PUBLIC = 1\n")
    hidden_parts = hidden.parts
    original_scandir = os.scandir

    def scanned(
        path: str | os.PathLike[str] = ".",
    ) -> AbstractContextManager[Iterator[os.DirEntry[str]]]:
        if Path(path).parts[: len(hidden_parts)] == hidden_parts:
            pytest.fail("secret directory reached scandir before pruning")
        return original_scandir(path)

    with monkeypatch.context() as patch:
        patch.setattr(os, "scandir", scanned)
        counts = snapshot(source, target)
    assert counts == {"files": 1, "directories": 2, "skipped": 0}
    assert not (target / "pkg" / directory).exists()
    assert (target / "pkg" / "public.py").read_bytes() == b"PUBLIC = 1\n"


def test_local_and_router_snapshots_agree_on_public_bytes_modes_and_modification_times(
    tmp_path: Path,
) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    names = {
        "src/public.py": b"PUBLIC = 1\n",
        "tests/test_secret.py": b"def test_public(): pass\n",
        "deploy/router/bootstrap.toml": b"synthetic fixture\n",
        "config/.env.local": b"synthetic fixture\n",
        "config/local.pem": b"synthetic fixture\n",
        "SeCrEtS/ordinary.txt": b"synthetic fixture\n",
    }
    mtime = 1_234_567_890_000_000_000
    for name, data in names.items():
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(0o777)
        os.utime(path, ns=(mtime, mtime))
    counts = snapshot(source, target)
    pack = tmp_path / "snapshot.tar.gz"
    packed = gate.write_pack(source, tuple(names), pack, {"schema": gate.ROUTER_JOB_SCHEMA})
    public = {"src/public.py", "tests/test_secret.py"}
    assert counts["files"] == packed["files"] == len(public)
    assert counts["skipped"] == 3  # The secret directory is pruned, never descended into.
    copied = {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()}
    assert copied == public
    with tarfile.open(pack) as archive:
        regular = {m.name.removeprefix("work/"): m for m in archive if m.isfile()}
        assert set(regular) == public | {"job.json"}
        for name in public:
            copied_file = target / name
            assert copied_file.read_bytes() == names[name]
            assert copied_file.stat().st_mode & 0o777 == gate.FILE_MODE
            assert copied_file.stat().st_mtime_ns == mtime
            assert copied_file.parent.stat().st_mode & 0o777 == gate.DIRECTORY_MODE
            member = regular[name]
            assert member.mode == gate.FILE_MODE
            assert member.mtime == mtime // gate.NS_PER_S
            stream = archive.extractfile(member)
            assert stream is not None
            assert stream.read() == names[name]


def test_linux_gate_pins_its_subject_constants() -> None:
    assert gate.DIRECTORY_MODE == 493
    assert gate.FILE_MODE == 420
    assert gate.NS_PER_S == 1000000000
    assert gate.REPORT_OPTION == "--linux-gate-report"
