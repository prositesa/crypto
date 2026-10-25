"""The Linux gate (scripts/linux_gate.py, task L1 of the Linux port, plan section 1).

The gate itself runs Docker on the laptop; these tests check what can be checked without Docker:
the docker argument lists, the snapshot and its prune set, the step list, the two legs, the
transition ledger and its comparison (new failure, stale entry, skip ceiling, owner order), the
failure fingerprints, the frozen baseline the ledger may only shrink from, the reports a leg must
write, the pytest recorder plugin (in a nested pytest) and the exit codes. The review findings
RV-L1-01..03 and MUT-1..3 of the L1..L5 review each have their tests here.
"""

import itertools
import json
import os
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Mapping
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
    LEDGER_BASELINE,
    LEDGER_PATH,
    LEG_ENVIRONMENTS,
    OWNER_TASKS,
    PASSED_FLOOR,
    PRUNED_DIRECTORIES,
    TOOL_COMMANDS,
    Baseline,
    ContainerSpec,
    Ledger,
    Mount,
    MypyEntry,
    MypyError,
    Observed,
    PytestEntry,
    PytestRecorder,
    SkipEntry,
    UsageError,
    baseline_digest,
    baseline_of,
    baseline_problems,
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
    load_ledger,
    match_mypy,
    new_run_directory,
    observe,
    observed_ledger,
    parse_ledger,
    parse_mypy,
    single_findings,
    skip_reason,
    snapshot,
    task_number,
    tools_spec,
    validate_label,
)

from tests.conftest import PROJECT_ROOT
from tests.unit.scaffold.test_layout import GENERATED_DIRECTORIES

NESTED_TIMEOUT_S = 300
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
    parsed = gate._parser().parse_args(list(spec.command[3:]))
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
    assert image_tag("arm64", base) == f"trader-linux-test-arm64:{base}"


def test_the_build_passes_the_pinned_base_and_the_compile_mode(tmp_path: Path) -> None:
    args = gate.build_args("arm64", "t:1", "k", tmp_path)
    assert ("--platform", "linux/arm64") in _pairs(args)
    assert ("--build-arg", f"BASE=python:3.14-slim-trixie@{BASE_DIGESTS['arm64']}") in _pairs(args)
    assert ("--build-arg", "PIP_COMPILE=--no-compile") in _pairs(args)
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
    manifest = json.loads((PROJECT_ROOT / "deps" / "lock-manifest.json").read_text("utf-8"))
    assert manifest["targets"]["x86_64"]["image"] == BASE_DIGESTS["amd64"]
    assert manifest["targets"]["aarch64"]["image"] == BASE_DIGESTS["arm64"]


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
@pytest.mark.parametrize(("label", "number"), [("L1", 1), ("L3-fix", 3), ("L12", 12), ("H1", None)])
def test_the_task_of_a_label(label: str, number: int | None) -> None:
    assert task_number(label) == number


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


# --- the ledger -----------------------------------------------------------------------------
def _entry(**changes: object) -> dict[str, object]:
    return {"id": "tests/t.py::test_a", "kind": "failed", "leg": "A", "owner": "L2",
            "reason": "store path rules are Windows rules", "fingerprint": FP_A,
            **changes}  # fmt: skip


def _document(**parts: object) -> dict[str, object]:
    return {"format": 1, "pytest": [], "mypy": [], "skips": [], **parts}


def test_a_well_formed_ledger_parses_without_problems() -> None:
    ledger, problems = parse_ledger(
        _document(
            pytest=[_entry()],
            mypy=[
                {
                    "file": "src/a.py",
                    "code": "unreachable",
                    "message": "Statement",
                    "count": 2,
                    "owner": "L7",
                    "reason": "the Windows vault",
                }
            ],
            skips=[{"reason": "needs Windows", "ceiling": 3, "owner": "L7", "why": "windows_only"}],
        )
    )
    assert problems == []
    assert ledger.pytest[0].key == ("tests/t.py::test_a", "failed", "A")
    assert ledger.mypy[0].count == 2
    assert ledger.skips[0].ceiling == 3


@pytest.mark.parametrize(
    ("label", "document", "needle"),
    [
        ("unowned", _document(pytest=[_entry(owner="UNOWNED")]), "owner"),
        ("owned by L1", _document(pytest=[_entry(owner="L1")]), "owner"),
        ("owned by L8", _document(pytest=[_entry(owner="L8")]), "owner"),
        ("no reason", _document(pytest=[_entry(reason="  ")]), "reason"),
        ("bad kind", _document(pytest=[_entry(kind="flaky")]), "kind"),
        ("bad leg", _document(pytest=[_entry(leg="C")]), "leg"),
        ("twice", _document(pytest=[_entry(), _entry()]), "twice"),
        ("format", {**_document(), "format": 2}, "format"),
        ("not a list", _document(pytest={"a": 1}), "list"),
        ("no fingerprint", _document(pytest=[_entry(fingerprint=None)]), "fingerprint"),
        ("short fingerprint", _document(pytest=[_entry(fingerprint="a" * 63)]), "fingerprint"),
        ("upper fingerprint", _document(pytest=[_entry(fingerprint="A" * 64)]), "fingerprint"),
        ("changes", _document(changes=["L6: fine", 7]), "changes"),
        (
            "zero count",
            _document(
                mypy=[
                    {
                        "file": "f",
                        "code": "c",
                        "message": "m",
                        "count": 0,
                        "owner": "L7",
                        "reason": "r",
                    }
                ]
            ),
            "count",
        ),
        (
            "no why",
            _document(skips=[{"reason": "r", "ceiling": 1, "owner": "L7", "why": ""}]),
            "why",
        ),
    ],
)
def test_a_malformed_or_unowned_ledger_entry_is_a_problem(
    label: str, document: dict[str, object], needle: str
) -> None:
    _, problems = parse_ledger(document)
    assert any(needle in problem for problem in problems), (label, problems)


def test_no_ledger_file_is_the_strict_empty_ledger(tmp_path: Path) -> None:
    assert load_ledger(tmp_path / "missing.json") == (Ledger(), [])
    (tmp_path / "broken.json").write_text("{", encoding="utf-8")
    assert load_ledger(tmp_path / "broken.json")[1]


def test_the_repository_ledger_is_well_formed_and_every_entry_has_an_owner() -> None:
    """Structure and the frozen baseline: ``load_ledger`` checks both."""
    ledger, problems = load_ledger(LEDGER_PATH)
    assert problems == []
    assert {owner for owner, _ in ledger.owners()} <= set(OWNER_TASKS)
    assert all(HEX64.fullmatch(entry.fingerprint) for entry in ledger.pytest)
    document = json.loads(LEDGER_PATH.read_text(encoding="utf-8"))
    assert document["format"] == 1


# --- the frozen baseline: the ledger only shrinks (RV-L1-02, MUT-1) ------------------------------
# sha256 of the canonical form of LEDGER_BASELINE (scripts/linux_gate.py). Widening the baseline
# needs this pin changed as well: three visible edits for one hidden failure.
BASELINE_SHA256 = "41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb"


def test_the_baseline_is_pinned() -> None:
    assert baseline_digest(LEDGER_BASELINE) == BASELINE_SHA256


def test_the_baseline_holds_only_entries_owned_by_l6_and_l7() -> None:
    owners = {row[3] for row in LEDGER_BASELINE.pytest} | {row[4] for row in LEDGER_BASELINE.mypy}
    assert owners | {row[2] for row in LEDGER_BASELINE.skips} == {"L6", "L7"}
    assert all(HEX64.fullmatch(row[4]) for row in LEDGER_BASELINE.pytest)


def _repository_document() -> dict[str, Any]:
    """Fresh historical L6/L7 data for planted policy faults, never live exceptions.

    The helper name/call sites stay stable for the original assertion oracles.
    This explicit accepted-baseline subset keeps both historical owners, four
    mypy shapes and both skip ceilings after the operational ledger shrinks.
    The real repository is still checked directly by load_ledger(LEDGER_PATH)
    and test_the_repository_ledger_is_well_formed_and_every_entry_has_an_owner.
    """
    loaded: dict[str, Any] = {
        "format": 1,
        "pytest": [
            {
                "id": "tests/unit/ctl/test_entry.py",
                "kind": "collect",
                "leg": "A",
                "owner": "L6",
                "reason": "the ctl entry imports the Windows vault at module level "
                "(entry.py:28; L6 adds a lazy factory)",
                "fingerprint": "4077f6eeaa6cbf2d719b48a06b56bf6d1cea648d223022391537badf6e0f73c1",
            },
            {
                "id": (
                    "tests/architecture/test_process_boundaries.py::"
                    "test_every_import_respects_the_process_boundaries"
                ),
                "kind": "failed",
                "leg": "A",
                "owner": "L7",
                "reason": "IMP-3: src/trader/admin/vault/windows.py imports pywintypes, "
                "win32cred and win32crypt, which no Linux lock provides (L7 "
                "removes windows.py)",
                "fingerprint": "035b2369db979e3797d6801c5aa5b580e364a3614a25e266a84d92d2eb1e8e47",
            },
        ],
        "mypy": [
            {
                "file": "src/trader/admin/vault/console.py",
                "code": "name-defined",
                "message": 'Name "msvcrt" is not defined',
                "count": 1,
                "owner": "L6",
                "reason": "the console guard uses msvcrt (L6: os.isatty only)",
            },
            {
                "file": "src/trader/admin/vault/console.py",
                "code": "unreachable",
                "message": "Statement is unreachable",
                "count": 1,
                "owner": "L6",
                "reason": "the console guard uses msvcrt (L6: os.isatty only)",
            },
            {
                "file": "tests/unit/vault/test_windows_real.py",
                "code": "unreachable",
                "message": "Statement is unreachable",
                "count": 1,
                "owner": "L7",
                "reason": "the Windows Credential Manager vault and its tests (L7 removes them)",
            },
            {
                "file": "tests/unit/vault/test_windows_real.py",
                "code": "unused-ignore",
                "message": 'Unused "type: ignore" comment',
                "count": 3,
                "owner": "L7",
                "reason": "the Windows Credential Manager vault and its tests (L7 removes them)",
            },
        ],
        "skips": [
            {
                "reason": "needs the Windows APIs",
                "ceiling": 113,
                "owner": "L7",
                "why": "Windows-only vault and wiring tests (test_keypairs_rsa "
                "windows_only, the windows_credman and Credential Manager tests, "
                "ctl test_real_wiring; L6 rewrites test_real_wiring, L7 deletes the "
                "Windows vault tests)",
            },
            {
                "reason": "the Windows Credential Manager exists on Windows only",
                "ceiling": 2,
                "owner": "L7",
                "why": "the real Credential Manager tests (L7 deletes them with windows.py)",
            },
        ],
        "changes": [],
    }
    return loaded


def _baseline_verdict(document: dict[str, Any]) -> list[str]:
    ledger, problems = parse_ledger(document)
    assert problems == []
    return baseline_problems(ledger, LEDGER_BASELINE)


def _grow_pytest(document: dict[str, Any]) -> None:
    """LG2 / G2b: a later task breaks a test and lists it under a later owner."""
    node = (
        "tests/unit/store/test_writer_lock.py::"
        "test_second_lock_object_is_refused_even_in_the_same_process"
    )
    for leg in ("A", "B"):
        document["pytest"].append({**_entry(id=node, leg=leg, owner="L7", reason="planted")})


def _grow_skips(document: dict[str, Any]) -> None:
    """LG3: forty new skips under a new skip row."""
    document["skips"].append({"reason": "planted: skipped on Linux", "ceiling": 40,
                              "owner": "L7", "why": "planted"})  # fmt: skip


def _raise_ceiling(document: dict[str, Any]) -> None:
    """LG1: the 'needs the Windows APIs' ceiling raised from 113 to 200."""
    document["skips"][0]["ceiling"] = 200


def _raise_mypy_count(document: dict[str, Any]) -> None:
    document["mypy"][0]["count"] += 1


def _new_mypy_row(document: dict[str, Any]) -> None:
    document["mypy"].append({**document["mypy"][0], "message": 'Name "winreg" is not defined'})


def _owner_earlier(document: dict[str, Any]) -> None:
    document["pytest"][0]["owner"] = "L5"


def _owner_later_unrecorded(document: dict[str, Any]) -> None:
    document["pytest"][0]["owner"] = "L7"


def _fingerprint_refreshed_unrecorded(document: dict[str, Any]) -> None:
    document["pytest"][0]["fingerprint"] = FP_B


@pytest.mark.parametrize(
    ("edit", "needle"),
    [
        (_grow_pytest, "is not in the frozen baseline"),
        (_grow_skips, "is not in the frozen baseline"),
        (_raise_ceiling, "ceiling 200 is above the baseline's 113"),
        (_raise_mypy_count, "is above the baseline's"),
        (_new_mypy_row, "is not in the frozen baseline"),
        (_owner_earlier, "is earlier than the baseline's L6"),
        (_owner_later_unrecorded, "owner moved from L6 to L7 without a 'changes' line"),
        (_fingerprint_refreshed_unrecorded, "is not the baseline's"),
    ],
)
def test_a_ledger_that_grows_past_the_baseline_is_a_problem(edit: Any, needle: str) -> None:
    """The surviving mutants LG1..LG3 of MUT-1 and the grown ledger of RV-L1-02, among others."""
    assert _baseline_verdict(_repository_document()) == []
    document = _repository_document()
    edit(document)
    problems = _baseline_verdict(document)
    assert any(needle in problem for problem in problems), problems


def test_an_owner_move_or_a_fingerprint_refresh_recorded_in_changes_is_allowed() -> None:
    document = _repository_document()
    node = document["pytest"][0]["id"]
    document["pytest"][0]["owner"] = "L7"
    document["pytest"][0]["fingerprint"] = FP_B
    document["changes"].append(f"L6: {node} moved to L7 and refreshed to {FP_B[:12]}: planted")
    assert _baseline_verdict(document) == []


def test_shrinking_needs_no_record() -> None:
    document = _repository_document()
    del document["pytest"][0]
    document["mypy"][3]["count"] -= 1
    document["skips"][0]["ceiling"] -= 1
    assert _baseline_verdict(document) == []


def test_load_ledger_applies_the_baseline_it_is_given(tmp_path: Path) -> None:
    path = tmp_path / "ledger.json"
    document = _document(pytest=[_entry()])
    path.write_text(json.dumps(document), encoding="utf-8")
    ledger, problems = load_ledger(path, baseline_of(parse_ledger(document)[0]))
    assert (ledger.pytest[0].fingerprint, problems) == (FP_A, [])
    _, problems = load_ledger(path, Baseline())
    assert problems == [
        (
            "ledger: pytest entry tests/t.py::test_a [failed, leg A] is not in the frozen "
            "baseline: the ledger only shrinks (fix the failure; a new one is never listed)"
        )
    ]


PASSING_REPORT: dict[str, Any] = {"exit_status": 0, "outcomes": {"passed": PASSED_FLOOR},
                                  "failures": [], "skips": {}}  # fmt: skip


def _green_observed() -> Observed:
    exits = {step: 0 for step, _ in expected_steps()}
    return Observed(
        step_exits=exits,
        skips={"A": Counter(), "B": Counter()},
        reports={"A": dict(PASSING_REPORT), "B": dict(PASSING_REPORT)},
    )


def test_an_empty_ledger_and_a_clean_run_are_green() -> None:
    assert compare(Ledger(), _green_observed(), "L1") == ([], [])


def test_a_failure_that_the_ledger_lists_is_green_and_a_new_one_is_red() -> None:
    entry = PytestEntry("tests/t.py::test_a", "failed", "A", "L2", "store")
    observed = _green_observed()
    observed.failures = {entry.key}
    assert compare(Ledger(pytest=(entry,)), observed, "L1")[0] == []
    observed.failures.add(("tests/t.py::test_b", "error", "B"))
    findings, _ = compare(Ledger(pytest=(entry,)), observed, "L1")
    assert findings == ["new pytest error in leg B: tests/t.py::test_b"]


def test_an_entry_that_now_passes_is_red() -> None:
    entry = PytestEntry("tests/t.py::test_a", "failed", "A", "L2", "store")
    findings, _ = compare(Ledger(pytest=(entry,)), _green_observed(), "L1")
    assert findings == [
        "pytest entry tests/t.py::test_a [failed, leg A] now passes: delete this entry"
    ]


def test_the_kind_and_the_leg_are_part_of_the_key() -> None:
    entry = PytestEntry("tests/t.py::test_a", "failed", "A", "L2", "store")
    observed = _green_observed()
    observed.failures = {
        ("tests/t.py::test_a", "error", "A"),
        ("tests/t.py::test_a", "failed", "B"),
    }
    findings, _ = compare(Ledger(pytest=(entry,)), observed, "L1")
    assert len(findings) == 3


def test_a_skip_above_its_ceiling_or_without_an_entry_is_red() -> None:
    ledger = Ledger(skips=(SkipEntry("needs Windows", 2, "L7", "windows_only"),))
    observed = _green_observed()
    observed.skips = {"A": Counter({"needs Windows": 2}), "B": Counter({"needs Windows": 2})}
    assert compare(ledger, observed, "L1") == ([], [])
    observed.skips["B"]["needs Windows"] = 3
    observed.skips["A"]["silently skipped"] = 1
    findings, _ = compare(ledger, observed, "L1")
    assert sorted(findings) == [
        "skip 'needs Windows' in leg B: 3 above the ceiling 2",
        "skip 'silently skipped' in leg A: 1 above the ceiling 0",
    ]


def test_a_skip_entry_without_skips_is_stale_and_a_ceiling_above_the_count_is_red() -> None:
    """MUT-1 (b): the ceiling follows the run exactly, like a pytest entry. Slack under a
    ceiling would let a task add skips that nobody sees (LG1 raised it to 200 unnoticed)."""
    ledger = Ledger(skips=(SkipEntry("needs Windows", 5, "L7", "windows_only"),))
    observed = _green_observed()
    findings, _ = compare(ledger, observed, "L1")
    assert findings == ["skip entry 'needs Windows' now has no skip: delete this entry"]
    observed.skips = {"A": Counter({"needs Windows": 4}), "B": Counter({"needs Windows": 1})}
    findings, notes = compare(ledger, observed, "L1")
    assert findings == [
        "skip entry 'needs Windows': the ceiling 5 is above the 4 skips of this run: lower it to 4"
    ]
    assert notes == []
    observed.skips["A"]["needs Windows"] = 5
    assert compare(ledger, observed, "L1") == ([], [])


def test_an_entry_owned_by_an_earlier_task_is_red() -> None:
    entry = PytestEntry("tests/t.py::test_a", "failed", "A", "L2", "store")
    observed = _green_observed()
    observed.failures = {entry.key}
    assert compare(Ledger(pytest=(entry,)), observed, "L2")[0] == []
    findings, _ = compare(Ledger(pytest=(entry,)), observed, "L3")
    owned = "pytest tests/t.py::test_a [failed, leg A] is owned by L2, a task before L3"
    assert findings == [f"{owned}: fix it or move it"]
    findings, notes = compare(Ledger(pytest=(entry,)), observed, "review")
    assert findings == []
    assert notes == ["owner order not checked: 'review' is not a task label (L<n>)"]


def test_mypy_errors_are_compared_as_a_multiset_with_message_prefixes() -> None:
    entry = MypyEntry("src/v.py", "unreachable", "Statement is", 2, "L7", "windows branch")
    error = MypyError("src/v.py", 1, "unreachable", "Statement is unreachable")
    observed = _green_observed()
    observed.mypy_errors = [
        error,
        MypyError("src/v.py", 7, "unreachable", "Statement is unreachable"),
    ]
    assert compare(Ledger(mypy=(entry,)), observed, "L1")[0] == []
    observed.mypy_errors = [error]
    assert compare(Ledger(mypy=(entry,)), observed, "L1")[0] == [
        "mypy entry src/v.py [unreachable] 'Statement is': the ledger says 2, the run saw 1"
    ]
    observed.mypy_errors = []
    assert "now passes: delete this entry" in compare(Ledger(mypy=(entry,)), observed, "L1")[0][0]
    observed.mypy_errors = [MypyError("src/w.py", 3, "unreachable", "Statement is unreachable")]
    findings, _ = compare(Ledger(mypy=(entry,)), observed, "L1")
    assert "new mypy error src/w.py:3 [unreachable] Statement is unreachable" in findings


def test_the_longest_matching_prefix_takes_the_error() -> None:
    short = MypyEntry("f.py", "c", "Module", 1, "L7", "r")
    long = MypyEntry("f.py", "c", "Module has no attribute", 1, "L7", "r")
    errors = [MypyError("f.py", 1, "c", "Module has no attribute x"),
              MypyError("f.py", 2, "c", "Module is odd")]  # fmt: skip
    unmatched, counts = match_mypy([short, long], errors)
    assert unmatched == []
    assert counts == {short: 1, long: 1}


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
    findings, _ = compare(Ledger(), observed, "L1")
    assert findings == [f"step {step} failed with exit {code}"]


def test_a_step_that_did_not_report_is_red() -> None:
    observed = _green_observed()
    del observed.step_exits["lint-imports"]
    assert compare(Ledger(), observed, "L1")[0] == ["step lint-imports did not run"]


def test_a_listed_node_that_fails_differently_is_red() -> None:
    """RV-L1-01: the entry pins how the node fails, not only that it fails."""
    entry = PytestEntry("tests/t.py::test_a", "failed", "A", "L6", "windows vault", FP_A)
    observed = _green_observed()
    observed.failures = {entry.key}
    observed.fingerprints = {entry.key: FP_A}
    assert compare(Ledger(pytest=(entry,)), observed, "L6") == ([], [])
    observed.fingerprints = {entry.key: FP_B}
    findings, _ = compare(Ledger(pytest=(entry,)), observed, "L6")
    assert findings == [
        (
            "pytest entry tests/t.py::test_a [failed, leg A] fails differently now: fingerprint "
            f"{FP_B[:12]}, the ledger says {FP_A[:12]} (failures.json of the run shows how it "
            "fails)"
        )
    ]


def test_a_leg_that_wrote_no_report_is_red_even_with_an_empty_ledger() -> None:
    """RV-L1-03 as reproduced: both legs exit 0 without a report; the strict gate of L7 on used to
    call that GREEN, and a listed entry was then wrongly told to be deleted."""
    setup = {"snapshot": {"exit": 0}, "install": {"exit": 0}}
    results: dict[str, dict[str, Any]] = {
        "tools": {"steps": {**setup, **{name: {"exit": 0} for name in TOOL_COMMANDS}}}
    }
    for leg in ("A", "B"):
        step = {"exit": 0, "tail": "no report was written", "report": None}
        results[f"pytest-{leg}"] = {"steps": {**setup, f"pytest-{leg}": step}}
    findings, _ = compare(Ledger(), observe(results), "L8")
    assert findings == [
        "step pytest-A wrote no pytest report (exit 0): its tests were not judged",
        "step pytest-B wrote no pytest report (exit 0): its tests were not judged",
    ]
    entry = PytestEntry("tests/t.py::test_a", "failed", "A", "L6", "r", FP_A)
    skip = SkipEntry("needs Windows", 2, "L7", "w")
    findings, _ = compare(Ledger(pytest=(entry,), skips=(skip,)), observe(results), "L6")
    assert not any("delete this entry" in finding for finding in findings)


def test_a_report_whose_exit_status_is_not_the_process_s_is_red() -> None:
    """The report was written, then the run was cut short (``os._exit`` after the session)."""
    observed = _green_observed()
    observed.reports["B"] = {**PASSING_REPORT, "exit_status": 1}
    assert compare(Ledger(), observed, "L1")[0] == [
        "step pytest-B: the pytest report says exit status 1, the process ended with 0"
    ]


def test_a_leg_that_passed_fewer_tests_than_the_floor_is_red() -> None:
    observed = _green_observed()
    observed.reports["A"] = {**PASSING_REPORT, "outcomes": {"passed": PASSED_FLOOR - 1}}
    assert compare(Ledger(), observed, "L1")[0] == [
        (
            f"step pytest-A passed {PASSED_FLOOR - 1} tests, fewer than {PASSED_FLOOR}: the suite "
            "did not run through"
        )
    ]
    observed.reports["A"] = {"exit_status": 0}
    assert compare(Ledger(), observed, "L1")[0] == [
        f"step pytest-A passed 0 tests, fewer than {PASSED_FLOOR}: the suite did not run through"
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


def test_the_observed_ledger_keeps_known_owners_and_marks_new_entries_unowned() -> None:
    entry = PytestEntry("tests/t.py::test_a", "failed", "A", "L2", "store", FP_A)
    observed = observe(_results(failure=("tests/t.py::test_a", "failed")))
    observed.failures.add(("tests/t.py::test_new", "error", "B"))
    document = observed_ledger(Ledger(pytest=(entry,)), observed, {"label": "L1"})
    owners = {(row["id"], row["owner"], row["fingerprint"]) for row in document["pytest"]}
    assert owners == {("tests/t.py::test_a", "L2", FP_A), ("tests/t.py::test_new", "UNOWNED", "")}
    assert document["skips"] == [
        {"reason": "needs Windows", "ceiling": 2, "owner": "UNOWNED", "why": ""}
    ]
    assert document["mypy"][0]["count"] == 1
    assert document["label"] == "L1"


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
    assert document["exit_status"] == 1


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


def _write_ledger(path: Path, document: dict[str, object]) -> Path:
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _use_ledger(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    document: dict[str, Any],
    frozen: dict[str, Any] | None = None,
) -> None:
    """The gate reads ``document`` as its ledger, frozen to ``frozen`` (``document`` itself when
    None) as its baseline."""
    monkeypatch.setattr(gate, "LEDGER_PATH", _write_ledger(tmp_path / "l.json", document))
    ledger, problems = parse_ledger(document if frozen is None else frozen)
    assert problems == []
    monkeypatch.setattr(gate, "LEDGER_BASELINE", baseline_of(ledger))


def _ledger_for(*, with_test_a: bool) -> dict[str, Any]:
    return _document(
        mypy=[
            {
                "file": "src/v.py",
                "code": "import-not-found",
                "message": "No module",
                "count": 1,
                "owner": "L7",
                "reason": "pywin32 left the locks",
            }
        ],
        skips=[{"reason": "needs Windows", "ceiling": 2, "owner": "L7", "why": "windows_only"}],
        pytest=[_entry(id="tests/t.py::test_a")] if with_test_a else [],
    )


def test_the_gate_is_green_when_the_run_equals_the_ledger(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _use_ledger(monkeypatch, tmp_path, _ledger_for(with_test_a=True))
    _fake_gate(monkeypatch, tmp_path, _results(failure=("tests/t.py::test_a", "failed")))
    assert gate.main(["gate", "--label", "L1"]) == EXIT_GREEN
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert last.startswith("GREEN L1: ledger-exact")
    run_dir = tmp_path / "logs" / "L1" / "run-0001"
    summary = json.loads((run_dir / "summary.json").read_text("utf-8"))
    assert summary["verdict"] == "GREEN"
    assert summary["counts"]["pytest-A"] == {"passed": PASSED_FLOOR}
    assert summary["baseline_sha256"] == baseline_digest(gate.LEDGER_BASELINE)
    observed = json.loads((run_dir / "observed-ledger.json").read_text("utf-8"))
    assert observed["pytest"][0]["fingerprint"] == FP_A
    evidence = json.loads((run_dir / "failures.json").read_text("utf-8"))
    assert evidence["failures"] == [
        {"id": "tests/t.py::test_a", "kind": "failed", "leg": "A", "fingerprint": FP_A,
         "lines": ["E x"]}
    ]  # fmt: skip


def test_the_gate_is_red_when_a_test_breaks_and_the_ledger_does_not_list_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _use_ledger(monkeypatch, tmp_path, _ledger_for(with_test_a=False))
    _fake_gate(monkeypatch, tmp_path, _results(failure=("tests/t.py::test_x", "failed")))
    assert gate.main(["gate", "--label", "L1"]) == EXIT_RED
    output = capsys.readouterr().out
    assert "new pytest failed in leg A: tests/t.py::test_x" in output
    assert output.strip().splitlines()[-1].startswith("RED L1:")


def test_the_gate_is_red_when_a_listed_test_fails_differently(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """RV-L1-01 end to end: the listed node still fails, with a new failure inside it."""
    _use_ledger(monkeypatch, tmp_path, _ledger_for(with_test_a=True))
    _fake_gate(
        monkeypatch, tmp_path, _results(failure=("tests/t.py::test_a", "failed"), fingerprint=FP_B)
    )
    assert gate.main(["gate", "--label", "L1"]) == EXIT_RED
    assert "tests/t.py::test_a [failed, leg A] fails differently now" in capsys.readouterr().out


def test_the_gate_is_red_when_the_ledger_grows_to_hide_a_new_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """RV-L1-02 end to end (copy g2b): a new failure and a new ledger row owned by a later task,
    so compare() itself is satisfied; the frozen baseline is not."""
    grown = _ledger_for(with_test_a=True)
    grown["pytest"][0]["owner"] = "L6"
    _use_ledger(monkeypatch, tmp_path, grown, frozen=_ledger_for(with_test_a=False))
    _fake_gate(monkeypatch, tmp_path, _results(failure=("tests/t.py::test_a", "failed")))
    assert gate.main(["gate", "--label", "L5"]) == EXIT_RED
    output = capsys.readouterr().out
    assert "tests/t.py::test_a [failed, leg A] is not in the frozen baseline" in output


@pytest.mark.parametrize(
    ("defect", "needle"),
    [
        ("unowned", "ledger pytest[0]: owner 'UNOWNED' is not one of"),
        (
            "duplicated",
            "ledger: pytest entry ('tests/t.py::test_a', 'failed', 'A') is listed twice",
        ),
    ],
)
def test_a_structural_ledger_problem_alone_makes_the_gate_red(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    defect: str,
    needle: str,
) -> None:
    """MUT-3: the run equals the ledger exactly, so compare() finds nothing; the only defect is
    in the ledger's structure (rows pasted from observed-ledger.json are UNOWNED). Mutant G14
    dropped the ledger problems from the verdict and every other test stayed green."""
    document = _ledger_for(with_test_a=True)
    frozen = json.loads(json.dumps(document))
    if defect == "unowned":
        document["pytest"][0]["owner"] = "UNOWNED"
    else:
        document["pytest"].append(dict(document["pytest"][0]))
    _use_ledger(monkeypatch, tmp_path, document, frozen=frozen)
    _fake_gate(monkeypatch, tmp_path, _results(failure=("tests/t.py::test_a", "failed")))
    ledger, _ = parse_ledger(document)
    observed = observe(_results(failure=("tests/t.py::test_a", "failed")))
    assert compare(ledger, observed, "L1") == ([], [])
    assert gate.main(["gate", "--label", "L1"]) == EXIT_RED
    output = capsys.readouterr().out
    assert needle in output
    assert output.strip().splitlines()[-1].startswith("RED L1:")


def test_the_gate_is_an_infrastructure_failure_when_a_container_gives_no_result(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results: dict[str, dict[str, Any] | None] = dict(_results())
    results["pytest-B"] = None
    monkeypatch.setattr(gate, "LEDGER_PATH", tmp_path / "missing.json")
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
    monkeypatch.setattr(gate, "LOG_ROOT", tmp_path / "logs")
    monkeypatch.setattr(gate, "ensure_image", lambda arch, **_: f"img-{arch}")

    def run_container(
        _spec: ContainerSpec, log: Path, _timeout_s: int, *, echo: bool = False
    ) -> gate.ContainerOutcome:
        assert echo
        return gate.ContainerOutcome("slot", 0, log, {"steps": _spot_steps(report)})

    monkeypatch.setattr(gate, "run_container", run_container)
    assert gate.main(["arm64", "--label", "L1"]) == EXIT_RED
    output = capsys.readouterr().out
    assert needle in output
    summary = json.loads(
        (tmp_path / "logs" / "L1" / "run-0001" / "summary.json").read_text("utf-8")
    )
    assert summary["verdict"] == "RED"


def test_a_malformed_ledger_makes_the_gate_red(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(gate, "LEDGER_PATH", _write_ledger(tmp_path / "l.json", {"format": 9}))
    _fake_gate(monkeypatch, tmp_path, _results())
    assert gate.main(["gate", "--label", "L1"]) == EXIT_RED


def test_usage_errors_exit_2_and_docker_errors_exit_3(monkeypatch: pytest.MonkeyPatch) -> None:
    assert gate.main(["gate", "--label", "bad label"]) == EXIT_USAGE
    with pytest.raises(SystemExit) as caught:
        gate.main(["gate"])
    assert caught.value.code == EXIT_USAGE

    def no_docker(_label: str) -> int:
        raise gate.InfraError("docker is not on PATH")

    monkeypatch.setattr(gate, "gate_main", no_docker)
    assert gate.main(["gate", "--label", "L1"]) == EXIT_INFRA
