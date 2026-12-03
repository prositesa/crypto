"""Claude's and agy's L0/L1 probe as a status report, and its M§80 status (brain plan B6).

``providers/claude/status.py`` and ``providers/gemini/status.py`` bind the L0 parsers to the
pinned specs and build the runner's ``status.report``. Their inputs are the CAPTURED version and
status texts of the corpus (K01, K02, S11, S25, agy S12), read both from the fixtures and from the
fake CLIs of ``tests/unit/brain/fakecli`` run as real processes. A Claude version other than the
pin wins over any sign-in and leaves that sign-in UNKNOWN, an unreadable text is CLI_ERROR (Error)
even when no tree was verified, every report carries the account, tree digest and time it was
given, and agy's sign-in is always UNKNOWN: only its canary can show it Connected.
"""

import ast
import os
import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest

from tests.unit.brain.cli_fixtures import load
from tests.unit.brain.fakecli import fake_argv, fixture_path, write_fake
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import SPECS
from trader_domain.brain_status import ProviderDisplay, probe_display
from trader_domain.brain_wire import BrainReason
from trader_harness.providers.claude import status as claude_status
from trader_harness.providers.gemini import status as gemini_status

ACCOUNT: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"
TREE: Final = "b" * 64
OBSERVED_NS: Final = 1_792_000_000_000_000_000
TIMEOUT_S: Final = 60.0
_CLAUDE: Final = ProviderId.CLAUDE_CLI
_AGY: Final = ProviderId.AGY_CLI


def _stdout(provider: ProviderId, scenario: str) -> str:
    return load(fixture_path(provider, scenario)).stdout


# --- Claude ---------------------------------------------------------------------------------------


def test_a_signed_in_claude_on_the_pin_is_reported_and_still_waits_for_its_canary() -> None:
    report = claude_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_stdout(_CLAUDE, "K02"),
        status_text=_stdout(_CLAUDE, "K01"),
        observed_utc_ns=OBSERVED_NS,
    )
    assert report.provider_id is _CLAUDE
    assert report.account_id == ACCOUNT
    assert report.installed is True
    assert (report.cli_version, report.tree_sha256) == ("2.1.292", TREE)
    assert report.version_ok is True
    assert (report.signed_in, report.auth_method, report.reason) == (True, "claude.ai", None)
    assert report.observed_utc_ns == OBSERVED_NS
    assert probe_display(report) is ProviderDisplay.UNAVAILABLE


def test_a_signed_out_claude_is_authentication_required() -> None:
    report = claude_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_stdout(_CLAUDE, "K02"),
        status_text=_stdout(_CLAUDE, "S11"),
        observed_utc_ns=OBSERVED_NS,
    )
    assert (report.signed_in, report.reason) == (False, BrainReason.NOT_SIGNED_IN)
    assert report.version_ok is True
    assert probe_display(report) is ProviderDisplay.AUTH_REQUIRED


def test_an_api_key_sign_in_is_refused_and_unavailable() -> None:
    """Mutation M27 at the probe: only claude.ai with the first-party API is accepted."""
    report = claude_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_stdout(_CLAUDE, "K02"),
        status_text=_stdout(_CLAUDE, "S25"),
        observed_utc_ns=OBSERVED_NS,
    )
    assert report.reason is BrainReason.AUTH_METHOD_REFUSED
    assert probe_display(report) is ProviderDisplay.UNAVAILABLE


@pytest.mark.parametrize("status", [None, "K01", "S11", "S25"])
def test_another_claude_version_wins_over_any_sign_in(status: str | None) -> None:
    """A wrong binary's status is no evidence about the account: its sign-in stays UNKNOWN."""
    report = claude_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text="2.1.300 (Claude Code)\n",
        status_text=None if status is None else _stdout(_CLAUDE, status),
        observed_utc_ns=OBSERVED_NS,
    )
    assert report.installed is True
    assert (report.cli_version, report.version_ok) == ("2.1.300", False)
    assert (report.signed_in, report.auth_method) == (None, None)
    assert report.reason is BrainReason.VERSION_MISMATCH
    assert probe_display(report) is ProviderDisplay.UNAVAILABLE


def test_an_unreadable_status_is_an_error_never_a_guessed_sign_in() -> None:
    report = claude_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_stdout(_CLAUDE, "K02"),
        status_text="Not logged in · Please run /login\n",
        observed_utc_ns=OBSERVED_NS,
    )
    assert (report.signed_in, report.reason) == (None, BrainReason.CLI_ERROR)
    assert probe_display(report) is ProviderDisplay.ERROR


def test_a_status_not_run_is_unknown() -> None:
    report = claude_status.probe_report(
        account_id=None,
        tree_sha256=TREE,
        version_text=_stdout(_CLAUDE, "K02"),
        status_text=None,
        observed_utc_ns=OBSERVED_NS,
    )
    assert (report.account_id, report.signed_in, report.auth_method) == (None, None, None)
    assert report.reason is None
    assert probe_display(report) is ProviderDisplay.UNAVAILABLE


@pytest.mark.parametrize(
    ("version", "tree", "reason", "shown"),
    [
        (None, TREE, None, ProviderDisplay.UNAVAILABLE),
        ("claude version two\n", TREE, BrainReason.CLI_ERROR, ProviderDisplay.ERROR),
        ("", TREE, BrainReason.CLI_ERROR, ProviderDisplay.ERROR),
        ("2.1.292 (Claude Code)\n", None, None, ProviderDisplay.UNAVAILABLE),
        # An unreadable version is an Error even when no tree was verified: the text is judged
        # before the missing tree.
        ("claude version two\n", None, BrainReason.CLI_ERROR, ProviderDisplay.ERROR),
    ],
)
def test_no_version_or_no_tree_is_not_installed(
    version: str | None, tree: str | None, reason: BrainReason | None, shown: ProviderDisplay
) -> None:
    report = claude_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=tree,
        version_text=version,
        status_text=_stdout(_CLAUDE, "K01"),
        observed_utc_ns=OBSERVED_NS,
    )
    assert (report.provider_id, report.account_id, report.observed_utc_ns) == (
        _CLAUDE,
        ACCOUNT,
        OBSERVED_NS,
    )
    assert report.installed is False
    assert (report.cli_version, report.tree_sha256, report.version_ok) == (None, None, None)
    assert (report.signed_in, report.auth_method) == (None, None)
    assert report.reason is reason
    assert probe_display(report) is shown


# --- agy ------------------------------------------------------------------------------------------


def test_agy_on_the_pin_has_an_unknown_sign_in_and_waits_for_its_canary() -> None:
    report = gemini_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_stdout(_AGY, "K02"),
        observed_utc_ns=OBSERVED_NS,
    )
    assert report.provider_id is _AGY
    assert (report.account_id, report.tree_sha256, report.observed_utc_ns) == (
        ACCOUNT,
        TREE,
        OBSERVED_NS,
    )
    assert (report.installed, report.cli_version, report.version_ok) == (True, "1.3.5", True)
    assert (report.signed_in, report.auth_method, report.reason) == (None, None, None)
    assert probe_display(report) is ProviderDisplay.UNAVAILABLE


def test_another_agy_version_is_a_mismatch() -> None:
    report = gemini_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_stdout(_AGY, "S12"),
        observed_utc_ns=OBSERVED_NS,
    )
    assert report.version_ok is False
    assert report.cli_version != SPECS[_AGY].version_pin
    assert report.reason is BrainReason.VERSION_MISMATCH
    assert probe_display(report) is ProviderDisplay.UNAVAILABLE


@pytest.mark.parametrize(
    ("version", "tree", "reason"),
    [
        (None, TREE, None),
        ("agy\n", TREE, BrainReason.CLI_ERROR),
        ("1.3.5\n", None, None),
        ("agy\n", None, BrainReason.CLI_ERROR),  # the text is judged before the missing tree
    ],
)
def test_agy_with_no_version_or_no_tree_is_not_installed(
    version: str | None, tree: str | None, reason: BrainReason | None
) -> None:
    report = gemini_status.probe_report(
        account_id=ACCOUNT, tree_sha256=tree, version_text=version, observed_utc_ns=OBSERVED_NS
    )
    assert (report.provider_id, report.account_id, report.observed_utc_ns) == (
        _AGY,
        ACCOUNT,
        OBSERVED_NS,
    )
    assert (report.installed, report.cli_version, report.reason) == (False, None, reason)
    assert (report.tree_sha256, report.version_ok) == (None, None)


@pytest.mark.parametrize("version", ["1.3.5\n", "9.9.9\n", "agy\n", None])
def test_agy_never_reports_a_sign_in(version: str | None) -> None:
    report = gemini_status.probe_report(
        account_id=ACCOUNT, tree_sha256=TREE, version_text=version, observed_utc_ns=OBSERVED_NS
    )
    assert (report.signed_in, report.auth_method) == (None, None)
    assert probe_display(report) is not ProviderDisplay.CONNECTED


# --- through the fake CLIs, as real processes --------------------------------------------------


def _run_fake(tmp_path: Path, provider: ProviderId, scenario: str) -> str:
    folder = tmp_path / f"{provider.value}-{scenario}"
    folder.mkdir()
    launcher = write_fake(folder, provider, scenario, {})
    env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
    if sys.platform == "win32":
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    result = subprocess.run(
        fake_argv(launcher),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        env=env,
        cwd=folder,
        timeout=TIMEOUT_S,
        check=False,
    )
    assert result.returncode == load(fixture_path(provider, scenario)).exit_code
    return result.stdout.decode("utf-8")


@pytest.mark.parametrize(
    ("status", "signed_in", "reason", "shown"),
    [
        ("K01", True, None, ProviderDisplay.UNAVAILABLE),
        ("S11", False, BrainReason.NOT_SIGNED_IN, ProviderDisplay.AUTH_REQUIRED),
        ("S25", True, BrainReason.AUTH_METHOD_REFUSED, ProviderDisplay.UNAVAILABLE),
    ],
)
def test_claude_probe_from_the_fake_cli_processes(
    tmp_path: Path,
    status: str,
    signed_in: bool,
    reason: BrainReason | None,
    shown: ProviderDisplay,
) -> None:
    report = claude_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_run_fake(tmp_path, _CLAUDE, "K02"),
        status_text=_run_fake(tmp_path, _CLAUDE, status),
        observed_utc_ns=OBSERVED_NS,
    )
    assert (report.version_ok, report.signed_in, report.reason) == (True, signed_in, reason)
    assert probe_display(report) is shown


@pytest.mark.parametrize(("scenario", "version_ok"), [("K02", True), ("S12", False)])
def test_agy_probe_from_the_fake_cli_process(
    tmp_path: Path, scenario: str, version_ok: bool
) -> None:
    report = gemini_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_run_fake(tmp_path, _AGY, scenario),
        observed_utc_ns=OBSERVED_NS,
    )
    assert report.version_ok is version_ok
    assert probe_display(report) is ProviderDisplay.UNAVAILABLE


# --- the modules' own rules -----------------------------------------------------------------------


@pytest.mark.parametrize("module", [claude_status, gemini_status])
def test_the_probe_modules_import_only_l0_and_typing(module: object) -> None:
    """No process, file, environment, socket or clock: the runner hands the texts over."""
    tree = ast.parse(Path(str(getattr(module, "__file__", ""))).read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    assert imported
    assert all(name == "typing" or name.startswith("trader_domain.") for name in imported)
