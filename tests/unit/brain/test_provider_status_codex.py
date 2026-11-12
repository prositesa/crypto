"""Codex's L0/L1 probe as a status report, and its M§80 status (brain plan B6 and B13, Phase 8).

``providers/chatgpt/status.py`` binds the L0 parsers to the pinned ``codex_cli`` spec and builds
the runner's ``status.report``. Its inputs are the version and status texts of the corpus (K01
and K02 CAPTURED, S11 CAPTURED, S12 SYNTHETIC), read here straight from the fixture files: their
``input.stdout_lines`` joined with a newline after each line, as ``cli_fixtures.load`` joins
them. The status fixtures carry the captured STANDARD ERROR line of ``codex login status`` as the
status text (their ``derivation``; O2: exit 0 signed in, exit 1 signed out). A Codex version
other than the pin wins over any sign-in and leaves that sign-in UNKNOWN, an unreadable or
conflicting status text is CLI_ERROR (Error), never a guessed sign-in, and every report carries
the account, tree digest and time it was given.

Each control and one mutant of ``status.py`` (or, where named, of the L0 parser it binds) that
turns it RED (lessons 46 and 81):

* fixture texts: a fixture line or exit code edited (the controls below would then test
  another input);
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
from pathlib import Path
from typing import Final

import pydantic
import pytest

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import CODEX_VERSION_PIN
from trader_domain.brain_status import ProviderDisplay, probe_display
from trader_domain.brain_wire import BrainReason
from trader_harness.providers.chatgpt import status as codex_status

ACCOUNT: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"
TREE: Final = "b" * 64
OBSERVED_NS: Final = 1_792_000_000_000_000_000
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


def _stdout(scenario: str) -> str:
    lines = _input(scenario)["stdout_lines"]
    assert isinstance(lines, list)
    assert lines
    assert all(isinstance(line, str) for line in lines)
    return "".join(f"{line}\n" for line in lines)


def test_the_fixture_texts_are_the_ones_these_controls_rely_on() -> None:
    assert CODEX_VERSION_PIN == "0.162.1"
    assert _stdout("K02") == "codex-cli 0.162.1\n"
    assert _stdout("S12") == "codex-cli 0.163.0\n"
    assert _stdout("K01") == f"{SIGNED_IN_LINE}\n"
    assert _stdout("S11") == f"{SIGNED_OUT_LINE}\n"
    # O2 CAPTURED: exit 0 signed in, exit 1 signed out (the state is on standard error).
    assert (_input("K01")["exit_code"], _input("S11")["exit_code"]) == (0, 1)


def test_a_signed_in_codex_on_the_pin_is_reported_and_still_waits_for_its_canary() -> None:
    report = codex_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_stdout("K02"),
        status_text=_stdout("K01"),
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
        status_text=_stdout("S11"),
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
        status_text=None if status is None else _stdout(status),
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
        status_text=_stdout("K01"),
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
            status_text=_stdout("K01"),
            observed_utc_ns=OBSERVED_NS,
        )

    assert build(ACCOUNT, TREE) is not None  # the valid control reaches the same constructor
    with pytest.raises(pydantic.ValidationError):
        build(account, tree)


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
