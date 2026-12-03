# Deploy tests use the existing namespace imports without a package initializer.
# ruff: noqa: INP001
"""FN19 pure closure controls and a real empty venv observation, for later Linux qualification.

No worker is launched and no dependency is installed or downloaded. The temp-venv test observes
only that new empty venv and is not evidence for the production worker environment.
"""

import json
import sys
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from deploy.router import check_recorder_env as checker
from tests.conftest import PROJECT_ROOT
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_hypothesis import run_bounded

PREFIX = Path("/data/recorder/venv")
CONTEXT = checker.Context((3, 14), PREFIX, Path("/usr/local"), PREFIX / "bin/python", PREFIX)
GOOD = checker.Installed("websockets", "17.2", inside_prefix=True)
LOCK = PROJECT_ROOT / "deps/locks/recorder.lock"
SCRIPT = PROJECT_ROOT / "deploy/router/check_recorder_env.py"


def test_worker_subset_keeps_the_existing_pin_and_both_wheel_hashes() -> None:
    content = LOCK.read_bytes()
    assert checker.locked_version(content) == "17.2"
    assert b"42cbca10f82a8b2fb1536e8a0830ca6ceeb6bb3d8d64b766e0795369135654a8" in content
    assert b"c63ff5a21f26bd0e6a8464b53fadbe174825c8718ac14180df45665eaacdb6af" in content


def test_hash_options_unpinned_inputs_urls_and_extra_packages_are_refused() -> None:
    content = LOCK.read_bytes()
    refused = [
        content.replace(b"--require-hashes", b""),
        content.replace(b"--only-binary=:all:", b""),
        content.replace(b"websockets==17.2", b"websockets>=17.2"),
        content.replace(b"websockets==17.2", b"websockets@https://invalid.test/wheel"),
        content + b"\nother==1\n",
    ]
    for mutation in refused:
        with pytest.raises(checker.LockError):
            checker.locked_version(mutation)


def test_only_pip_is_omitted_like_default_python314_pip_freeze() -> None:
    pip = checker.Installed("pip", "26.2.1", inside_prefix=True)
    assert checker.observe("17.2", (GOOD, pip), CONTEXT) == checker.Observation(
        checker.Code.MATCH, distribution_count=2, omitted_pip_count=1
    )
    for extra in ("setuptools", "wheel"):
        installed = checker.Installed(extra, "synthetic", inside_prefix=True)
        assert checker.observe("17.2", (GOOD, pip, installed), CONTEXT).code is (
            checker.Code.UNEXPECTED_DISTRIBUTION
        )


@pytest.mark.parametrize(
    ("installed", "expected"),
    [
        ((), checker.Code.MISSING_DISTRIBUTION),
        ((replace(GOOD, version="17.1"),), checker.Code.VERSION_MISMATCH),
        ((GOOD, GOOD), checker.Code.DUPLICATE_DISTRIBUTION),
        ((replace(GOOD, inside_prefix=False),), checker.Code.DISTRIBUTION_OUTSIDE_VENV),
        ((checker.Installed(None, "unknown", inside_prefix=True),), checker.Code.METADATA_INVALID),
    ],
)
def test_the_actual_metadata_boundary_refuses_incomplete_or_changed_closures(
    installed: tuple[checker.Installed, ...], expected: checker.Code
) -> None:
    assert checker.observe("17.2", installed, CONTEXT).code is expected


@pytest.mark.parametrize(
    ("context", "expected"),
    [
        (replace(CONTEXT, python=(3, 13)), checker.Code.PYTHON_UNSUPPORTED),
        (replace(CONTEXT, base_prefix=PREFIX), checker.Code.NOT_VENV),
        (replace(CONTEXT, prefix=Path("/other")), checker.Code.PREFIX_MISMATCH),
        (replace(CONTEXT, executable=Path("/usr/bin/python")), checker.Code.INTERPRETER_MISMATCH),
    ],
)
def test_runtime_context_is_observed_before_enumerating_distributions(
    context: checker.Context, expected: checker.Code
) -> None:
    def unexpected_enumeration() -> tuple[checker.Installed, ...]:
        raise AssertionError("wrong runtime must not enumerate packages")

    # A generator does not enter its body unless observe iterates it.
    def lazy() -> Iterator[checker.Installed]:
        yield from unexpected_enumeration()

    assert checker.observe("17.2", lazy(), context).code is expected


def test_report_never_contains_unexpected_names_versions_or_direct_urls() -> None:
    hidden = "https://private.invalid/token=synthetic"
    extra = checker.Installed("unknown-package", hidden, inside_prefix=True)
    observation = checker.observe("17.2", (GOOD, extra), CONTEXT)
    rendered = json.dumps(checker.report(observation, CONTEXT, "17.2"))
    assert hidden not in rendered
    assert "unknown-package" not in rendered
    assert '"installed_file_integrity": "NOT_CHECKED"' in rendered


def test_cli_usage_errors_do_not_echo_supplied_unknown_values(
    capsys: pytest.CaptureFixture[str],
) -> None:
    hidden = "https://private.invalid/token=synthetic"
    assert checker.main(["--unknown", hidden]) == 1
    captured = capsys.readouterr()
    assert hidden not in captured.out + captured.err
    assert json.loads(captured.out) == {"status": "REFUSED", "reason": "ARGUMENTS_INVALID"}


def test_real_empty_temp_venv_reports_its_context_without_claiming_production_acceptance(
    tmp_path: Path,
) -> None:
    temporary = tmp_path / "worker-observation"
    wait_s = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    created = run_bounded(
        [sys.executable, "-I", "-m", "venv", "--without-pip", str(temporary)],
        cwd=tmp_path,
        env={},
        timeout_s=wait_s,
    )
    assert created.returncode == 0, created.stderr
    observed = run_bounded(
        [
            str(temporary / "bin/python"),
            "-I",
            str(SCRIPT),
            "--lock",
            str(LOCK),
            "--expected-prefix",
            str(temporary),
        ],
        cwd=tmp_path,
        env={},
        timeout_s=wait_s,
    )
    assert observed.returncode == 1, observed.stderr
    result = json.loads(observed.stdout)
    assert result["reason"] == "MISSING_DISTRIBUTION"
    assert result["distribution_count"] == 0
    assert result["runtime_prefix"] == str(temporary)
    assert result["is_venv"]
    assert result["prefix_matches"]
    assert result["executable_in_prefix"]
    assert result["installed_file_integrity"] == "NOT_CHECKED"
