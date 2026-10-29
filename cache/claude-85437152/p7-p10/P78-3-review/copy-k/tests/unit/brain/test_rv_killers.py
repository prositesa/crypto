"""Reviewer's proposed killing tests for the P78-3 survivors (scratch copy only, never committed)."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest

from tests.unit.brain import test_account_matrix as matrix
from tests.unit.brain.cli_fixtures import load
from tests.unit.brain.fakecli import fake_argv, fixture_path, write_fake
from trader_domain.brain_canary import CanaryFault, parse_canary
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import extract_login
from trader_domain.brain_specs import AGY_SPEC, CLAUDE_SPEC
from trader_domain.brain_status import ProviderDisplay, probe_display
from trader_domain.brain_wire import BrainReason, ProviderStatusReport
from trader_harness.providers.claude import status as claude_status
from trader_harness.providers.gemini import status as gemini_status

ACCOUNT: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"
TREE: Final = "b" * 64
OBSERVED_NS: Final = 1_792_000_000_000_000_000
NONCE: Final = "c4n4ry-7f3a9e"


def _stdout(provider: ProviderId, scenario: str) -> str:
    return load(fixture_path(provider, scenario)).stdout


# --- canary (RC1-RC4) ----------------------------------------------------------------------


@pytest.mark.parametrize("nonce", ["!", "~", "a", "!" + "~" * 63])
def test_k_rc_every_printable_ascii_nonce_from_one_char_passes(nonce: str) -> None:
    assert parse_canary(json.dumps({"ok": True, "echo": nonce}), nonce) is None


def test_k_rc1_a_del_nonce_is_the_callers_error() -> None:
    with pytest.raises(ValueError, match="canary nonce"):
        parse_canary('{"ok":true,"echo":"x"}', "a\x7f")


def test_k_rc4_ok_is_judged_before_echo() -> None:
    assert parse_canary('{"ok":1,"echo":"other"}', NONCE) is CanaryFault.OK_NOT_TRUE


# --- probe display (RS1-RS3) -----------------------------------------------------------------


def _claude_report(**changes: object) -> ProviderStatusReport:
    fields: dict[str, object] = {
        "provider_id": ProviderId.CLAUDE_CLI,
        "account_id": ACCOUNT,
        "installed": True,
        "cli_version": "2.1.292",
        "tree_sha256": TREE,
        "version_ok": True,
        "signed_in": True,
        "auth_method": "claude.ai",
        "reason": None,
        "observed_utc_ns": OBSERVED_NS,
    }
    fields.update(changes)
    return ProviderStatusReport(**fields)  # type: ignore[arg-type]


def test_k_rs1_a_refused_version_is_unavailable_even_when_signed_out() -> None:
    report = _claude_report(
        cli_version="2.1.300", version_ok=False, signed_in=False, auth_method=None
    )
    assert probe_display(report) is ProviderDisplay.UNAVAILABLE


def test_k_rs2_a_missing_cli_is_unavailable_even_when_signed_out() -> None:
    report = _claude_report(
        installed=False,
        cli_version=None,
        tree_sha256=None,
        version_ok=None,
        signed_in=False,
        auth_method=None,
    )
    assert probe_display(report) is ProviderDisplay.UNAVAILABLE


# --- Claude and agy probe reports (RSC1-RSC4, RSG1-RSG4) --------------------------------------


@pytest.mark.parametrize("status", ["K01", "S25"])
def test_k_rsc1_a_wrong_binary_reports_no_sign_in(status: str) -> None:
    """The module docstring: a wrong binary's status is no evidence about the account."""
    report = claude_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text="2.1.300 (Claude Code)\n",
        status_text=_stdout(ProviderId.CLAUDE_CLI, status),
        observed_utc_ns=OBSERVED_NS,
    )
    assert (report.signed_in, report.auth_method) == (None, None)


def test_k_rsc2_an_unreadable_claude_version_is_an_error_even_without_a_tree() -> None:
    report = claude_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=None,
        version_text="claude version two\n",
        status_text=None,
        observed_utc_ns=OBSERVED_NS,
    )
    assert report.reason is BrainReason.CLI_ERROR


@pytest.mark.parametrize("version", [None, "claude version two\n", "2.1.292 (Claude Code)\n"])
def test_k_rsc3_a_claude_not_installed_report_keeps_its_account_and_time(
    version: str | None,
) -> None:
    report = claude_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=None,
        version_text=version,
        status_text=None,
        observed_utc_ns=OBSERVED_NS,
    )
    assert (report.provider_id, report.account_id, report.observed_utc_ns) == (
        ProviderId.CLAUDE_CLI,
        ACCOUNT,
        OBSERVED_NS,
    )


def test_k_rsg1_the_agy_report_binds_account_tree_and_time() -> None:
    report = gemini_status.probe_report(
        account_id=ACCOUNT,
        tree_sha256=TREE,
        version_text=_stdout(ProviderId.AGY_CLI, "K02"),
        observed_utc_ns=OBSERVED_NS,
    )
    assert (report.account_id, report.tree_sha256, report.observed_utc_ns) == (
        ACCOUNT,
        TREE,
        OBSERVED_NS,
    )


def test_k_rsg4_an_unreadable_agy_version_is_an_error_even_without_a_tree() -> None:
    report = gemini_status.probe_report(
        account_id=ACCOUNT, tree_sha256=None, version_text="agy\n", observed_utc_ns=OBSERVED_NS
    )
    assert report.reason is BrainReason.CLI_ERROR


# --- fake CLI (RF1, RFC1, RF2) ----------------------------------------------------------------


@pytest.mark.parametrize("key", ["stdout_flood_bytes", "stderr_flood_bytes"])
def test_k_rf1_a_negative_flood_is_refused(tmp_path: Path, key: str) -> None:
    with pytest.raises(ValueError, match=f"{key} has the wrong type"):
        write_fake(tmp_path, ProviderId.AGY_CLI, "S01", {key: -1})


BAD_RAISE_SIGNALS: Final = [-15, "15"] if sys.platform == "win32" else [-15, "15", True]
"""``True`` is left out on Windows: there a driver that does not refuse it sends the console a
CTRL_BREAK (signal.CTRL_BREAK_EVENT == 1), which also ends the test runner."""


@pytest.mark.parametrize("value", BAD_RAISE_SIGNALS)
def test_k_rfc1_the_driver_refuses_a_bad_raise_signal(tmp_path: Path, value: object) -> None:
    """Run as its own process: a driver that does not refuse would signal or end the caller."""
    launcher = write_fake(tmp_path, ProviderId.AGY_CLI, "S01")
    config = launcher.with_name(launcher.name + ".json")
    body = json.loads(config.read_text(encoding="utf-8"))
    body["behaviour"] = {"raise_signal": value}
    config.write_text(json.dumps(body), encoding="utf-8")
    env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
    if sys.platform == "win32":
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    result = subprocess.run(
        fake_argv(launcher),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        env=env,
        cwd=tmp_path,
        timeout=60,
        check=False,
    )
    assert result.returncode == 1
    assert b"FakeConfigError: raise_signal must be a signal number" in result.stderr
    assert result.stdout == b""


@pytest.mark.skipif(sys.platform != "linux", reason="POSIX modes")
def test_k_rf2_the_launcher_mode_is_0755_by_the_plan(tmp_path: Path) -> None:
    launcher = write_fake(tmp_path, ProviderId.AGY_CLI, "S01")
    assert launcher.stat().st_mode & 0o777 == 0o755


# --- account matrix (RP1-RP4): multi-fault and no-traverse rows ----------------------------------

EXTRA_ROWS: Final = [
    # (id, provider, entry, (exists, symlink, kind, mode, owner), oracle)
    ("c-home-0755-other-owner", "claude_cli", "home", (True, False, "dir", "0755", "other"),
     "account_dir_mode"),
    ("c-dir1-0750-root-owner", "claude_cli", "dir1", (True, False, "dir", "0750", "root"),
     "account_dir_mode"),
    ("g-dir2-0755-other-owner", "agy_cli", "dir2", (True, False, "dir", "0755", "other"),
     "account_dir_mode"),
    ("c-auth-0644-other-owner", "claude_cli", "auth", (True, False, "file", "0644", "other"),
     "auth_mode"),
    ("g-auth-0644-root-owner", "agy_cli", "auth", (True, False, "file", "0644", "root"),
     "auth_mode"),
    ("c-ancestor-account-0600", "claude_cli", "ancestor", (True, False, "dir", "0600", "account"),
     "ancestor_mode"),
    ("g-ancestor-account-0655", "agy_cli", "ancestor", (True, False, "dir", "0655", "account"),
     "ancestor_mode"),
]


@pytest.mark.parametrize("extra", EXTRA_ROWS, ids=lambda extra: extra[0])
def test_k_rp_multi_fault_and_no_traverse_rows(
    extra: tuple[str, str, str, tuple[object, ...], str], monkeypatch: pytest.MonkeyPatch
) -> None:
    ident, provider, entry, (exists, symlink, kind, mode, owner), oracle = extra
    row = {
        "id": ident,
        "provider": provider,
        "entry": entry,
        "owner_uid": matrix.ACCOUNT_UID[ProviderId(provider)],
        "state": {"exists": exists, "symlink": symlink, "kind": kind, "mode": mode, "owner": owner},
        "expect": {"oracle": oracle, "helper": oracle},
    }
    assert matrix._oracle(row, monkeypatch) == oracle


# --- login detectors (RL1-RL3) ------------------------------------------------------------------

_RUN: Final = "aB1" * 14


@pytest.mark.parametrize(("size", "shaped"), [(40, True), (39, False)])
def test_k_rl12_the_token_run_threshold_is_forty(size: int, shaped: bool) -> None:
    text = "Code: " + _RUN[:size]
    assert extract_login(text, AGY_SPEC).token_shaped is shaped
    assert extract_login(text, CLAUDE_SPEC).token_shaped is shaped


@pytest.mark.parametrize(
    ("text", "prompt"),
    [("Passwordless sign-in is on for this account", False), ("Password:", True)],
)
def test_k_rl3_the_password_word_is_whole(text: str, prompt: bool) -> None:
    assert extract_login(text, CLAUDE_SPEC).password_prompt is prompt
