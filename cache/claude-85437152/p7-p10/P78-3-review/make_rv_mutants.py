"""Reviewer's own mutants for P78-3 (printed as JSON); every old text must occur once in the file."""

import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
B = "tests/unit/brain/"
CANARY = [B + "test_outputs_canary.py"]
STATUS = [B + "test_brain_status.py", B + "test_provider_status.py"]
FAKE = [B + "test_fakecli.py", B + "test_provider_status.py"]
MATRIX = [B + "test_account_matrix.py"]
CORPUS = [B + "test_login_corpus.py"]
CORPUS_AND_PARSERS = [B + "test_login_corpus.py", B + "test_cli_parsers.py"]
PREP_ALL = [B + "test_account_matrix.py", B + "test_prep_claude.py", B + "test_prep_gemini.py"]

CANARY_FILE = "src/trader_domain/brain_canary.py"
STATUS_FILE = "src/trader_domain/brain_status.py"
CLAUDE_STATUS = "src/trader_harness/providers/claude/status.py"
GEMINI_STATUS = "src/trader_harness/providers/gemini/status.py"
FAKE_INIT = "tests/unit/brain/fakecli/__init__.py"
FAKE_CLI = "tests/unit/brain/fakecli/fake_cli.py"
CLAUDE_PREP = "src/trader_harness/providers/claude/prep.py"
GEMINI_PREP = "src/trader_harness/providers/gemini/prep.py"
CLI = "src/trader_domain/brain_cli.py"

OK_ECHO = (
    '    if answer["ok"] is not True:\n'
    "        return CanaryFault.OK_NOT_TRUE\n"
    '    if type(answer["echo"]) is not str or answer["echo"] != nonce:\n'
    "        return CanaryFault.ECHO_MISMATCH\n"
)
ECHO_OK = (
    '    if type(answer["echo"]) is not str or answer["echo"] != nonce:\n'
    "        return CanaryFault.ECHO_MISMATCH\n"
    '    if answer["ok"] is not True:\n'
    "        return CanaryFault.OK_NOT_TRUE\n"
)
PROBE_ORDER = (
    "    if not report.installed or report.version_ok is False:\n"
    "        return ProviderDisplay.UNAVAILABLE\n"
    "    if report.signed_in is False:\n"
    "        return ProviderDisplay.AUTH_REQUIRED\n"
)
PROBE_SWAPPED = (
    "    if report.signed_in is False:\n"
    "        return ProviderDisplay.AUTH_REQUIRED\n"
    "    if not report.installed or report.version_ok is False:\n"
    "        return ProviderDisplay.UNAVAILABLE\n"
)


def tree_first(spec: str) -> tuple[str, str]:
    old = (
        f"    version = version_of({spec}, version_text)\n"
        "    if version is None:\n"
        "        return _not_installed(account_id, BrainReason.CLI_ERROR, observed_utc_ns)\n"
        "    if tree_sha256 is None:\n"
        "        return _not_installed(account_id, None, observed_utc_ns)\n"
    )
    new = (
        "    if tree_sha256 is None:\n"
        "        return _not_installed(account_id, None, observed_utc_ns)\n"
        f"    version = version_of({spec}, version_text)\n"
        "    if version is None:\n"
        "        return _not_installed(account_id, BrainReason.CLI_ERROR, observed_utc_ns)\n"
    )
    return old, new


DIR_MODE_OWNER = (
    "    if view.mode != ACCOUNT_DIR_MODE:\n"
    '        return "account_dir_mode"\n'
    "    if view.uid is None or view.uid != uid:\n"
    '        return "account_dir_owner"\n'
)
DIR_OWNER_MODE = (
    "    if view.uid is None or view.uid != uid:\n"
    '        return "account_dir_owner"\n'
    "    if view.mode != ACCOUNT_DIR_MODE:\n"
    '        return "account_dir_mode"\n'
)
AUTH_MODE_OWNER = (
    "    if view.mode not in AUTH_FILE_MODES:\n"
    '        return "auth_mode"\n'
    "    if view.uid is None or view.uid != uid:\n"
    '        return "auth_owner"\n'
)
AUTH_OWNER_MODE = (
    "    if view.uid is None or view.uid != uid:\n"
    '        return "auth_owner"\n'
    "    if view.mode not in AUTH_FILE_MODES:\n"
    '        return "auth_mode"\n'
)
READY_BLOCK = (
    "    ready_fd = plan.ready_fd\n"
    "    if ready_fd is not None:\n"
    "        _write_all(ready_fd, READY)\n"
    "        os.close(ready_fd)\n"
)
FIRST_OUTPUT = '    _flood(2, _count(behaviour, "stderr_flood_bytes"))\n'

M = [
    # --- brain_canary.py ------------------------------------------------------------------------
    ("RC1-nonce-del", CANARY_FILE, [(r"[\x21-\x7e]", r"[\x21-\x7f]")], CANARY,
     "nonce class widened to DEL (0x7f), a control character"),
    ("RC2-nonce-bang", CANARY_FILE, [(r"[\x21-\x7e]", r"[\x22-\x7e]")], CANARY,
     "nonce class narrowed: '!' (0x21) refused"),
    ("RC3-nonce-min2", CANARY_FILE, [("{{1,{CANARY", "{{2,{CANARY")], CANARY,
     "one-character nonce refused (minimum 2)"),
    ("RC4-fault-order", CANARY_FILE, [(OK_ECHO, ECHO_OK)], CANARY,
     "echo checked before ok: a doubly wrong answer reports ECHO_MISMATCH"),
    ("RC5-nonce-max65", CANARY_FILE,
     [("{CANARY_NONCE_MAX_CHARS}}}\")", "{CANARY_NONCE_MAX_CHARS + 1}}}\")")], CANARY,
     "sanity: nonce bound 65 in the regex only"),
    # --- brain_status.py ------------------------------------------------------------------------
    ("RS1-probe-version-clause", STATUS_FILE,
     [("    if not report.installed or report.version_ok is False:\n",
       "    if not report.installed:\n")], STATUS,
     "probe_display ignores version_ok False when no reason is given"),
    ("RS2-probe-installed-clause", STATUS_FILE,
     [("    if not report.installed or report.version_ok is False:\n",
       "    if report.version_ok is False:\n")], STATUS,
     "probe_display ignores installed False"),
    ("RS3-probe-signin-first", STATUS_FILE, [(PROBE_ORDER, PROBE_SWAPPED)], STATUS,
     "probe_display: signed-out checked before missing/refused version"),
    # --- providers/claude/status.py -------------------------------------------------------------
    ("RSC1-wrong-binary-signin-dropped", CLAUDE_STATUS,
     [("        signed_in=None if status is None else status.signed_in,\n"
       "        auth_method=None if status is None else status.auth_method,\n",
       "        signed_in=None if status is None or version_refusal is not None"
       " else status.signed_in,\n"
       "        auth_method=None if status is None or version_refusal is not None"
       " else status.auth_method,\n")], STATUS,
     "a refused version blanks signed_in/auth_method (docstring: wrong binary is no evidence)"),
    ("RSC2-tree-before-version", CLAUDE_STATUS, [tree_first("CLAUDE_SPEC")], STATUS,
     "no tree checked before the version parse: unreadable version + no tree loses CLI_ERROR"),
    ("RSC3-notinstalled-account", CLAUDE_STATUS,
     [("        account_id=account_id,\n        installed=False,",
       "        account_id=None,\n        installed=False,")], STATUS,
     "claude not-installed report drops the account id"),
    ("RSC4-notinstalled-time", CLAUDE_STATUS,
     [("        reason=reason,\n        observed_utc_ns=observed_utc_ns,",
       "        reason=reason,\n        observed_utc_ns=observed_utc_ns + 1,")], STATUS,
     "claude not-installed report carries another observation time"),
    # --- providers/gemini/status.py -------------------------------------------------------------
    ("RSG1-tree-digest", GEMINI_STATUS,
     [("        tree_sha256=tree_sha256,\n", '        tree_sha256="0" * 64,\n')], STATUS,
     "agy report carries another tree digest than the helper verified"),
    ("RSG2-account", GEMINI_STATUS,
     [("        account_id=account_id,\n        installed=True,",
       "        account_id=None,\n        installed=True,")], STATUS,
     "agy installed report drops the account id"),
    ("RSG3-time", GEMINI_STATUS,
     [("        reason=version_refusal,\n        observed_utc_ns=observed_utc_ns,",
       "        reason=version_refusal,\n        observed_utc_ns=observed_utc_ns + 1,")], STATUS,
     "agy installed report carries another observation time"),
    ("RSG4-tree-before-version", GEMINI_STATUS, [tree_first("AGY_SPEC")], STATUS,
     "agy: no tree checked before the version parse"),
    # --- fakecli ----------------------------------------------------------------------------------
    ("RF1-count-negative", FAKE_INIT,
     [("            valid = type(value) is int and value >= 0\n",
       "            valid = type(value) is int\n")], FAKE,
     "write_fake accepts a negative flood byte count"),
    ("RFC1-driver-raise-signal-check", FAKE_CLI,
     [("    if raise_signal is not None and (type(raise_signal) is not int or raise_signal <= 0):\n"
       '        raise FakeConfigError("raise_signal must be a signal number")\n', "")], FAKE,
     "the driver no longer refuses a raise_signal of 0 or a non-integer"),
    # --- prep judges against the T3 matrix (and the prep tests) ------------------------------------
    ("RP1-claude-dir-owner-first", CLAUDE_PREP, [(DIR_MODE_OWNER, DIR_OWNER_MODE)], MATRIX,
     "claude account_dir_refusal: owner checked before mode"),
    ("RP2-claude-auth-owner-first", CLAUDE_PREP, [(AUTH_MODE_OWNER, AUTH_OWNER_MODE)], MATRIX,
     "claude auth_file_refusal: owner checked before mode"),
    ("RP3-gemini-dir-owner-first", GEMINI_PREP, [(DIR_MODE_OWNER, DIR_OWNER_MODE)], MATRIX,
     "gemini account_dir_refusal: owner checked before mode"),
    ("RP4-account-ancestor-no-traverse", CLAUDE_PREP,
     [("        or not view.mode & execute\n",
       "        or (view.uid != uid and not view.mode & execute)\n")], MATRIX,
     "an account-owned ancestor without its owner execute bit passes"),
    ("RP5-claude-negative-uid", CLAUDE_PREP,
     [("    if type(uid) is not int or uid <= ROOT_UID:\n",
       "    if type(uid) is not int or uid == ROOT_UID:\n")], MATRIX,
     "claude call_refusal accepts a negative account uid (matrix alone)"),
    ("RP6-gemini-bool-uid", GEMINI_PREP,
     [("    if type(uid) is not int or uid <= ROOT_UID:\n",
       "    if uid <= ROOT_UID:\n")], MATRIX,
     "gemini call_refusal accepts uid True (matrix alone)"),
    # --- login detectors against the T2 corpus --------------------------------------------------
    ("RL1-long-run-41", CLI,
     [('_LONG_RUN: Final = re.compile(r"[A-Za-z0-9+/_=-]{40,}")',
       '_LONG_RUN: Final = re.compile(r"[A-Za-z0-9+/_=-]{41,}")')], CORPUS_AND_PARSERS,
     "token run threshold 41 (a 40-char mixed run no longer token-shaped)"),
    ("RL2-long-run-20", CLI,
     [('_LONG_RUN: Final = re.compile(r"[A-Za-z0-9+/_=-]{40,}")',
       '_LONG_RUN: Final = re.compile(r"[A-Za-z0-9+/_=-]{20,}")')], CORPUS_AND_PARSERS,
     "token run threshold 20 (a 20-39 char mixed run token-shaped)"),
    ("RL3-password-no-boundary", CLI,
     [('    r"(?i)\\b(?:password|passphrase)\\b"', '    r"(?i)(?:password|passphrase)"')],
     CORPUS_AND_PARSERS, "password prompt without word boundaries (passwordless matches)"),
    ("RL4-no-break-on-refusal", CLI,
     [("            refused_host = _host_of(url)\n            break\n",
       "            refused_host = _host_of(url)\n")], CORPUS,
     "a later on-list URL clears the refusal of an earlier off-list one"),
    ("RL5-token-in-urls", CLI,
     [("        token_shaped=_token_shaped(rest),", "        token_shaped=_token_shaped(clean),")],
     CORPUS, "URLs no longer left out of the token check (corpus alone)"),
]

LINUX_ONLY = [
    ("RF2-launcher-world-writable", FAKE_INIT,
     [("LAUNCHER_MODE: Final = 0o755", "LAUNCHER_MODE: Final = 0o777")], [B + "test_fakecli.py"],
     "launcher written world-writable (0777) instead of 0755"),
    ("RFC2-ready-before-output", FAKE_CLI,
     [(READY_BLOCK, ""), (FIRST_OUTPUT, READY_BLOCK + FIRST_OUTPUT)], [B + "test_fakecli.py"],
     "READY reported before any output byte is written"),
    ("RP1-claude-dir-owner-first", CLAUDE_PREP, [(DIR_MODE_OWNER, DIR_OWNER_MODE)], MATRIX,
     "claude account_dir_refusal: owner checked before mode (Linux real-tree cases too)"),
    ("RP2-claude-auth-owner-first", CLAUDE_PREP, [(AUTH_MODE_OWNER, AUTH_OWNER_MODE)], MATRIX,
     "claude auth_file_refusal: owner checked before mode (Linux real-tree cases too)"),
]


def as_json(rows: list[tuple[str, str, list[tuple[str, str]], list[str], str]]) -> list[dict]:
    out = []
    for ident, file, edits, tests, desc in rows:
        text = (ROOT / file).read_text(encoding="utf-8")
        for old, new in edits:
            assert text.count(old) == 1, (ident, old, text.count(old))
            text = text.replace(old, new, 1)
        out.append({"id": ident, "file": file, "edits": [list(e) for e in edits], "tests": tests,
                    "desc": desc})
    return out


if __name__ == "__main__":
    which = sys.argv[2]
    rows = M if which == "win" else LINUX_ONLY
    print(json.dumps(as_json(rows), indent=1, ensure_ascii=False))
