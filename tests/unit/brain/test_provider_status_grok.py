"""Grok's L0/L1 probe as a status report, and its M§80 status (brain plan B6 and B13, Phase 8).

``providers/grok/status.py`` binds the L0 parsers to the pinned ``grok_cli`` spec and builds the
runner's ``status.report``. Its inputs are the version and status texts of the corpus (K01 and
K02 CAPTURED, S11 CAPTURED, S12 SYNTHETIC), read here straight from the fixture files: their
``input.stdout_lines`` joined with a newline after each line, as ``cli_fixtures.load`` joins
them (that module and the fake CLIs import ``fcntl`` and are not collectable on a Windows host).
A Grok version other than the pin wins over any sign-in and leaves that sign-in UNKNOWN, an
unreadable or conflicting status text is CLI_ERROR (Error), never a guessed sign-in, and every
report carries the account, tree digest and time it was given.
"""

import ast
import dataclasses
import json
from pathlib import Path
from typing import Final

import pydantic
import pytest

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import GROK_SPEC, GROK_VERSION_PIN
from trader_domain.brain_status import ProviderDisplay, probe_display
from trader_domain.brain_wire import BrainReason, ProviderStatusReport
from trader_harness.providers.grok import status as grok_status

# The approved Grok Build version (readme-answers GROK-P8-20261109), the one the CAPTURED K02 text
# prints. The controls compare with this literal, never with GROK_VERSION_PIN, which is pinned to
# it: an oracle read from the pin would move with a moved pin.
APPROVED_VERSION: Final = "1.0.52"
ACCOUNT: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"
TREE: Final = "b" * 64
OBSERVED_NS: Final = 1_792_000_000_000_000_000
_GROK: Final = ProviderId.GROK_CLI
_FIXTURES: Final = Path(__file__).resolve().parents[2] / "fixtures" / "brain" / "grok_cli"
_FILES: Final = {
    "K01": ("k01-captured-signed-in-status.json", "status"),
    "K02": ("k02-captured-pinned-version.json", "version"),
    "S11": ("s11-signed-out-status.json", "status"),
    "S12": ("s12-version-mismatch.json", "version"),
}
SIGNED_IN_LINE: Final = "You are logged in with grok.com."
SIGNED_OUT_LINE: Final = "You are not authenticated."


def _stdout(scenario: str) -> str:
    name, kind = _FILES[scenario]
    body = json.loads((_FIXTURES / name).read_text(encoding="utf-8"))
    assert (body["scenario"], body["provider"]) == (scenario, _GROK.value)
    given = body["input"]
    assert given["kind"] == kind
    lines = given["stdout_lines"]
    assert isinstance(lines, list)
    assert lines
    assert all(isinstance(line, str) for line in lines)
    return "".join(f"{line}\n" for line in lines)


def test_the_fixture_texts_are_the_ones_these_controls_rely_on() -> None:
    # Mutant pin-moved (GROK_VERSION_PIN "1.0.53") turns the pin RED here and the signed-in
    # control RED below (executed in test_a_moved_pin_turns_the_signed_in_control_red).
    assert ProviderId.GROK_CLI.value == "grok_cli"
    assert GROK_VERSION_PIN == "1.0.52" == APPROVED_VERSION
    assert _stdout("K02") == "grok 1.0.52 (0920c8169e27)\n"
    assert _stdout("S12") == "grok 1.0.53 (0920c8169e27)\n"
    assert _stdout("K01").splitlines()[0] == SIGNED_IN_LINE
    assert _stdout("S11").splitlines()[0] == SIGNED_OUT_LINE


def _signed_in_probe() -> ProviderStatusReport:
    """The probe of the signed-in control: the K02 version text and the K01 status text."""
    return grok_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_stdout("K02"),
        status_text=_stdout("K01"),
        observed_utc_ns=OBSERVED_NS,
    )


def test_a_signed_in_grok_on_the_pin_is_reported_and_still_waits_for_its_canary() -> None:
    report = _signed_in_probe()
    assert report.provider_id is _GROK
    assert report.account_id == ACCOUNT
    assert report.installed is True
    assert (report.cli_version, report.tree_sha256) == (APPROVED_VERSION, TREE)
    assert report.version_ok is True
    assert (report.signed_in, report.auth_method, report.reason) == (True, "grok.com", None)
    assert report.observed_utc_ns == OBSERVED_NS
    assert probe_display(report) is ProviderDisplay.UNAVAILABLE


def test_a_moved_pin_turns_the_signed_in_control_red(monkeypatch: pytest.MonkeyPatch) -> None:
    # Lessons 46 and 81, mutant pin-moved: GROK_VERSION_PIN "1.0.53" in brain_specs, applied to
    # the GROK_SPEC the probe module consumes. The control's own probe on the same texts then
    # fails its version_ok, sign-in and reason checks (VERSION_MISMATCH, sign-in UNKNOWN), while
    # the parsed version stays the approved literal its cli_version check compares with.
    genuine = _signed_in_probe()
    assert (genuine.version_ok, genuine.signed_in, genuine.reason) == (True, True, None)
    moved = dataclasses.replace(GROK_SPEC, version_pin="1.0.53")
    monkeypatch.setattr(grok_status, "GROK_SPEC", moved)
    report = _signed_in_probe()
    assert report.cli_version == APPROVED_VERSION
    assert report.version_ok is False
    assert (report.signed_in, report.auth_method) == (None, None)
    assert report.reason is BrainReason.VERSION_MISMATCH


def test_a_signed_out_grok_is_authentication_required() -> None:
    report = grok_status.probe_report(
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
def test_another_grok_version_wins_over_any_sign_in(status: str | None) -> None:
    """A wrong binary's status is no evidence about the account: its sign-in stays UNKNOWN."""
    report = grok_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_stdout("S12"),
        status_text=None if status is None else _stdout(status),
        observed_utc_ns=OBSERVED_NS,
    )
    assert report.installed is True
    assert (report.cli_version, report.version_ok) == ("1.0.53", False)
    assert report.tree_sha256 == TREE
    assert (report.signed_in, report.auth_method) == (None, None)
    assert report.reason is BrainReason.VERSION_MISMATCH
    assert probe_display(report) is ProviderDisplay.UNAVAILABLE


@pytest.mark.parametrize(
    "text",
    [
        "No cached credentials found\n",
        "",
        "Default model: grok-4.7\n",
        # The state line must be a whole line: a longer line that only contains it is unknown.
        f"note: {SIGNED_IN_LINE} maybe\n",
        # Two conflicting state lines are UNKNOWN, whichever comes first.
        f"{SIGNED_IN_LINE}\n{SIGNED_OUT_LINE}\n",
        f"{SIGNED_OUT_LINE}\n{SIGNED_IN_LINE}\n",
    ],
)
def test_an_unknown_or_conflicting_status_is_an_error_never_a_guessed_sign_in(text: str) -> None:
    report = grok_status.probe_report(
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
    report = grok_status.probe_report(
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
        ("grok version one\n", TREE, BrainReason.CLI_ERROR, ProviderDisplay.ERROR),
        ("", TREE, BrainReason.CLI_ERROR, ProviderDisplay.ERROR),
        # The build suffix is part of Grok's form: the bare number is not a version text.
        ("1.0.52\n", TREE, BrainReason.CLI_ERROR, ProviderDisplay.ERROR),
        ("grok 1.0.52 (0920c8169e27)\n", None, None, ProviderDisplay.UNAVAILABLE),
        # An unreadable version is an Error even when no tree was verified: the text is judged
        # before the missing tree.
        ("grok version one\n", None, BrainReason.CLI_ERROR, ProviderDisplay.ERROR),
    ],
)
def test_no_version_or_no_tree_is_not_installed(
    version: str | None, tree: str | None, reason: BrainReason | None, shown: ProviderDisplay
) -> None:
    report = grok_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=tree,
        version_text=version,
        status_text=_stdout("K01"),
        observed_utc_ns=OBSERVED_NS,
    )
    assert (report.provider_id, report.account_id, report.observed_utc_ns) == (
        _GROK,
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
        return grok_status.probe_report(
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
    tree = ast.parse(Path(str(grok_status.__file__)).read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    assert imported
    assert all(name == "typing" or name.startswith("trader_domain.") for name in imported)
