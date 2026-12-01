"""Codex's L0/L1 probe as a status report, and its M§80 status (brain plan B6 and B13, Phase 8).

``providers/chatgpt/status.py`` binds the L0 parsers to the pinned ``codex_cli`` spec and builds
the runner's ``status.report``. Its inputs are the version and status texts of the corpus (K01
and K02 CAPTURED, S11 CAPTURED, S12 SYNTHETIC), read both from the fixture files and from the
fake CLIs of ``tests/unit/brain/fakecli`` run as real processes, each stream joined with a newline
after each line as ``cli_fixtures.load`` joins them. The version text is standard output; the
status text is the STANDARD ERROR of ``codex login status``, where the CLI writes its state line
with standard output empty (O2 case1 and case1b CAPTURED: exit 0 signed in, exit 1 signed out),
and the stream the original status-parser predicate selects. These direct L0/L1 probes do not
qualify ``account_control._report``: that runtime path currently admits parsing only for exit 0,
so its signed-out exit-1 case reports CLI_ERROR pending the Phase 6 owner's qualification. A Codex
version other than the pin wins over any sign-in and leaves that sign-in UNKNOWN, an unreadable or
conflicting status text is CLI_ERROR (Error), never a guessed sign-in, and every report carries
the account, tree digest and time it was given.

Each control and one mutant of ``status.py`` (or, where named, of the L0 parser it binds, the
fixtures or the fake) that turns it RED (lessons 46 and 81):

* fixture texts: a fixture line or exit code edited, or the K01/S11 state line moved back to
  standard output (the controls below would then test another input);
* from the fake processes: the status process's standard output passed as the status text
  (empty, so CLI_ERROR instead of the sign-in), ``codex_cli`` dropped from the fake providers
  (``write_fake`` refuses it), or the S12 version text handed over as the pinned one;
* signed in on the pin: the parser's method dropped (``auth_method=None``);
* signed out: the status reason dropped (``status_refusal = None``);
* another version wins: the status text read despite a refused version (K01 then shows
  signed in);
* unknown status: an unknown status taken as signed in (``signed_in=True`` when the parser
  says UNKNOWN); its two conflicting-line cases (both state lines, in either order) also go RED
  under the old first-match-wins branch of ``brain_cli.parse_codex_login_status`` (both then
  show signed in), since ``status.py`` adds no parsing of its own;
* status not run: a status not run parsed as an empty text (CLI_ERROR instead of no reason);
* not installed: the missing tree digest not refused (the wire then raises), the unreadable
  version judged after the missing tree (no reason instead of CLI_ERROR), or a version text of
  ``None`` reported as CLI_ERROR;
* wire refusal: the account id not passed to the wire (``account_id=None``), or the digest
  lower-cased before the wire;
* imports: ``status.py`` importing ``os``.
"""

import ast
import json
import os
import sys
from pathlib import Path
from typing import Final

import pydantic
import pytest

from tests.unit.brain.cli_fixtures import load
from tests.unit.brain.fakecli import fake_argv, fixture_path, write_fake
from tests.unit.scaffold.test_hypothesis import run_bounded
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import CODEX_VERSION_PIN
from trader_domain.brain_status import ProviderDisplay, probe_display
from trader_domain.brain_wire import BrainReason
from trader_harness.providers.chatgpt import status as codex_status

ACCOUNT: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"
TREE: Final = "b" * 64
OBSERVED_NS: Final = 1_792_000_000_000_000_000
TIMEOUT_S: Final = 60.0
_CODEX: Final = ProviderId.CODEX_CLI
_FIXTURES: Final = Path(__file__).resolve().parents[2] / "fixtures" / "brain" / "codex_cli"
_FILES: Final = {
    "K01": ("k01-status-signed-in.json", "status"),
    "K02": ("k02-version-pinned-binary.json", "version"),
    "S11": ("s11-sign-in-needed-status.json", "status"),
    "S12": ("s12-version-mismatch.json", "version"),
}
SIGNED_IN_LINE: Final = "Logged in using ChatGPT"
SIGNED_OUT_LINE: Final = "Not logged in"


def _input(scenario: str) -> dict[str, object]:
    name, kind = _FILES[scenario]
    body = json.loads((_FIXTURES / name).read_text(encoding="utf-8"))
    assert (body["scenario"], body["provider"]) == (scenario, _CODEX.value)
    given = body["input"]
    assert isinstance(given, dict)
    assert given["kind"] == kind
    return given


def _stream(scenario: str, stream: str) -> str:
    lines = _input(scenario)[f"{stream}_lines"]
    assert isinstance(lines, list)
    assert all(isinstance(line, str) for line in lines)
    return "".join(f"{line}\n" for line in lines)


def _stdout(scenario: str) -> str:
    """A version text: ``codex --version`` writes it on standard output."""
    text = _stream(scenario, "stdout")
    assert text
    return text


def _stderr(scenario: str) -> str:
    """A status text: ``codex login status`` writes its state line on standard error."""
    text = _stream(scenario, "stderr")
    assert text
    return text


def test_the_fixture_texts_are_the_ones_these_controls_rely_on() -> None:
    assert CODEX_VERSION_PIN == "0.162.1"
    assert _stdout("K02") == "codex-cli 0.162.1\n"
    assert _stdout("S12") == "codex-cli 0.163.0\n"
    assert _stderr("K01") == f"{SIGNED_IN_LINE}\n"
    assert _stderr("S11") == f"{SIGNED_OUT_LINE}\n"
    # O2 CAPTURED: the state line on standard error, standard output empty (0 bytes); the
    # version on standard output, standard error empty.
    assert (_stream("K01", "stdout"), _stream("S11", "stdout")) == ("", "")
    assert (_stream("K02", "stderr"), _stream("S12", "stderr")) == ("", "")
    # O2 CAPTURED: exit 0 signed in, exit 1 signed out.
    assert (_input("K01")["exit_code"], _input("S11")["exit_code"]) == (0, 1)


def test_a_signed_in_codex_on_the_pin_is_reported_and_still_waits_for_its_canary() -> None:
    report = codex_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_stdout("K02"),
        status_text=_stderr("K01"),
        observed_utc_ns=OBSERVED_NS,
    )
    assert report.provider_id is _CODEX
    assert report.account_id == ACCOUNT
    assert report.installed is True
    assert (report.cli_version, report.tree_sha256) == (CODEX_VERSION_PIN, TREE)
    assert report.version_ok is True
    assert (report.signed_in, report.auth_method, report.reason) == (True, "chatgpt", None)
    assert report.observed_utc_ns == OBSERVED_NS
    assert probe_display(report) is ProviderDisplay.UNAVAILABLE


def test_a_signed_out_codex_is_authentication_required() -> None:
    report = codex_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_stdout("K02"),
        status_text=_stderr("S11"),
        observed_utc_ns=OBSERVED_NS,
    )
    assert (report.installed, report.version_ok) == (True, True)
    assert (report.signed_in, report.auth_method) == (False, None)
    assert report.reason is BrainReason.NOT_SIGNED_IN
    assert probe_display(report) is ProviderDisplay.AUTH_REQUIRED


@pytest.mark.parametrize("status", [None, "K01", "S11"])
def test_another_codex_version_wins_over_any_sign_in(status: str | None) -> None:
    """A wrong binary's status is no evidence about the account: its sign-in stays UNKNOWN."""
    report = codex_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_stdout("S12"),
        status_text=None if status is None else _stderr(status),
        observed_utc_ns=OBSERVED_NS,
    )
    assert report.installed is True
    assert (report.cli_version, report.version_ok) == ("0.163.0", False)
    assert report.tree_sha256 == TREE
    assert (report.signed_in, report.auth_method) == (None, None)
    assert report.reason is BrainReason.VERSION_MISMATCH
    assert probe_display(report) is ProviderDisplay.UNAVAILABLE


@pytest.mark.parametrize(
    "text",
    [
        "",
        # Synthetic: an API-key sign-in is not the ChatGPT subscription line.
        "Logged in using an API key\n",
        # The state lines are exact: another case or a trailing full stop is unknown.
        "logged in using chatgpt\n",
        f"{SIGNED_IN_LINE}.\n",
        # The state line must be a whole line: a longer line that only contains it is unknown.
        f"note: {SIGNED_IN_LINE} maybe\n",
        f"note: {SIGNED_OUT_LINE} maybe\n",
        # Two conflicting state lines are UNKNOWN, whichever comes first.
        f"{SIGNED_IN_LINE}\n{SIGNED_OUT_LINE}\n",
        f"{SIGNED_OUT_LINE}\n{SIGNED_IN_LINE}\n",
    ],
)
def test_an_unknown_status_is_an_error_never_a_guessed_sign_in(text: str) -> None:
    report = codex_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_stdout("K02"),
        status_text=text,
        observed_utc_ns=OBSERVED_NS,
    )
    assert (report.installed, report.version_ok) == (True, True)
    assert (report.signed_in, report.auth_method) == (None, None)
    assert report.reason is BrainReason.CLI_ERROR
    assert probe_display(report) is ProviderDisplay.ERROR


def test_a_status_not_run_is_unknown() -> None:
    report = codex_status.probe_report(
        account_id=None,
        tree_sha256=TREE,
        version_text=_stdout("K02"),
        status_text=None,
        observed_utc_ns=OBSERVED_NS,
    )
    assert (report.installed, report.version_ok) == (True, True)
    assert (report.account_id, report.signed_in, report.auth_method) == (None, None, None)
    assert report.reason is None
    assert probe_display(report) is ProviderDisplay.UNAVAILABLE


@pytest.mark.parametrize(
    ("version", "tree", "reason", "shown"),
    [
        (None, TREE, None, ProviderDisplay.UNAVAILABLE),
        # Another CLI's version text is not Codex's form.
        ("grok 1.0.52 (x)\n", TREE, BrainReason.CLI_ERROR, ProviderDisplay.ERROR),
        ("", TREE, BrainReason.CLI_ERROR, ProviderDisplay.ERROR),
        # The 'codex-cli' prefix is part of Codex's form: the bare number is not a version text.
        ("0.162.1\n", TREE, BrainReason.CLI_ERROR, ProviderDisplay.ERROR),
        ("codex-cli 0.162.1\n", None, None, ProviderDisplay.UNAVAILABLE),
        # An unreadable version is an Error even when no tree was verified: the text is judged
        # before the missing tree.
        ("grok 1.0.52 (x)\n", None, BrainReason.CLI_ERROR, ProviderDisplay.ERROR),
    ],
)
def test_no_version_or_no_tree_is_not_installed(
    version: str | None, tree: str | None, reason: BrainReason | None, shown: ProviderDisplay
) -> None:
    report = codex_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=tree,
        version_text=version,
        status_text=_stderr("K01"),
        observed_utc_ns=OBSERVED_NS,
    )
    assert (report.provider_id, report.account_id, report.observed_utc_ns) == (
        _CODEX,
        ACCOUNT,
        OBSERVED_NS,
    )
    assert report.installed is False
    assert (report.cli_version, report.tree_sha256, report.version_ok) == (None, None, None)
    assert (report.signed_in, report.auth_method) == (None, None)
    assert report.reason is reason
    assert probe_display(report) is shown


@pytest.mark.parametrize(
    ("account", "tree"),
    [
        ("not-an-account", TREE),
        ("", TREE),
        (ACCOUNT, "b" * 63),
        (ACCOUNT, "B" * 64),
    ],
)
def test_the_wire_refuses_a_bad_account_id_or_digest(account: str, tree: str) -> None:
    def build(account_id: str, tree_sha256: str) -> object:
        return codex_status.probe_report(
            account_id=account_id,
            tree_sha256=tree_sha256,
            version_text=_stdout("K02"),
            status_text=_stderr("K01"),
            observed_utc_ns=OBSERVED_NS,
        )

    assert build(ACCOUNT, TREE) is not None  # the valid control reaches the same constructor
    with pytest.raises(pydantic.ValidationError):
        build(account, tree)


# --- through the fake CLI, as real processes --------------------------------------------------


def _run_fake(tmp_path: Path, scenario: str) -> tuple[str, str]:
    """Run the fake ``codex`` of one fixture to its end; its (standard output, standard error).

    The run is bounded in its own session (``run_bounded``, AGENTS lesson 6): past ``TIMEOUT_S``
    the whole session is killed and ``TimeoutExpired`` fails the test, never a wait on pipes.
    """
    folder = tmp_path / f"{_CODEX.value}-{scenario}"
    folder.mkdir()
    launcher = write_fake(folder, _CODEX, scenario, {})
    env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
    if sys.platform == "win32":
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    result = run_bounded(fake_argv(launcher), cwd=folder, env=env, timeout_s=TIMEOUT_S)
    assert result.returncode == load(fixture_path(_CODEX, scenario)).exit_code
    return result.stdout, result.stderr


@pytest.mark.parametrize(
    ("status", "signed_in", "method", "reason", "shown"),
    [
        ("K01", True, "chatgpt", None, ProviderDisplay.UNAVAILABLE),
        ("S11", False, None, BrainReason.NOT_SIGNED_IN, ProviderDisplay.AUTH_REQUIRED),
    ],
)
def test_codex_probe_from_the_fake_cli_processes(
    tmp_path: Path,
    status: str,
    signed_in: bool,
    method: str | None,
    reason: BrainReason | None,
    shown: ProviderDisplay,
) -> None:
    """The direct probe consumes STANDARD ERROR; account-control exit-1 admission is separate."""
    version_out, version_err = _run_fake(tmp_path, "K02")
    status_out, status_err = _run_fake(tmp_path, status)
    assert (version_err, status_out) == ("", "")
    report = codex_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=version_out,
        status_text=status_err,
        observed_utc_ns=OBSERVED_NS,
    )
    assert (report.installed, report.cli_version, report.version_ok) == (
        True,
        CODEX_VERSION_PIN,
        True,
    )
    assert (report.signed_in, report.auth_method, report.reason) == (signed_in, method, reason)
    assert probe_display(report) is shown


@pytest.mark.parametrize(
    ("scenario", "version", "version_ok", "signed_in", "reason"),
    [
        ("K02", CODEX_VERSION_PIN, True, True, None),
        ("S12", "0.163.0", False, None, BrainReason.VERSION_MISMATCH),
    ],
)
def test_codex_version_probe_from_the_fake_cli_process(
    tmp_path: Path,
    scenario: str,
    version: str,
    version_ok: bool,
    signed_in: bool | None,
    reason: BrainReason | None,
) -> None:
    """The version process's standard output; a version other than the pin leaves the signed-in
    status process's sign-in UNKNOWN."""
    version_out, _ = _run_fake(tmp_path, scenario)
    _, status_err = _run_fake(tmp_path, "K01")
    report = codex_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=version_out,
        status_text=status_err,
        observed_utc_ns=OBSERVED_NS,
    )
    assert (report.cli_version, report.version_ok) == (version, version_ok)
    assert (report.signed_in, report.reason) == (signed_in, reason)
    assert probe_display(report) is ProviderDisplay.UNAVAILABLE


def test_the_probe_module_imports_only_l0_and_typing() -> None:
    """No process, file, environment, socket or clock: the runner hands the texts over."""
    tree = ast.parse(Path(str(codex_status.__file__)).read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    assert imported
    assert all(name == "typing" or name.startswith("trader_domain.") for name in imported)
