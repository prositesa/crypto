"""P78-3 r2 mutants (printed as JSON): the review's RV/R* mutants against the fixed head, plus
mutants for the behaviours r2 added. Every old text must occur once in the file.

usage: make_r2_mutants.py <copy-root> win|linux|engineer <engineer mutants.json>
"""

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
STATUS_NOW = (
    "    status = (\n"
    "        None\n"
    "        if status_text is None or version_refusal is not None\n"
    "        else parse_claude_auth_status(status_text)\n"
    "    )\n"
)
STATUS_BEFORE = "    status = None if status_text is None else parse_claude_auth_status(status_text)\n"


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
DIR_KIND_MODE = (
    "    if not view.is_dir or view.is_file:\n"
    '        return "account_dir_not_dir"\n'
    "    if view.mode != ACCOUNT_DIR_MODE:\n"
    '        return "account_dir_mode"\n'
)
DIR_MODE_KIND = (
    "    if view.mode != ACCOUNT_DIR_MODE:\n"
    '        return "account_dir_mode"\n'
    "    if not view.is_dir or view.is_file:\n"
    '        return "account_dir_not_dir"\n'
)
AUTH_KIND_MODE = (
    "    if not view.is_file or view.is_dir:\n"
    '        return "auth_not_file"\n'
    "    if view.mode not in AUTH_FILE_MODES:\n"
    '        return "auth_mode"\n'
)
AUTH_MODE_KIND = (
    "    if view.mode not in AUTH_FILE_MODES:\n"
    '        return "auth_mode"\n'
    "    if not view.is_file or view.is_dir:\n"
    '        return "auth_not_file"\n'
)
ANCESTOR_OWNER_THEN_MODE = (
    "    if view.uid is None or view.uid not in {ROOT_UID, uid}:\n"
    '        return "ancestor_owner"\n'
    "    execute = OWNER_EXECUTE if view.uid == uid else OTHER_EXECUTE\n"
    "    if (\n"
    "        view.mode is None\n"
    "        or view.mode & (ANCESTOR_WRITABLE | SPECIAL_MODE_BITS)\n"
    "        or not view.mode & execute\n"
    "    ):\n"
    '        return "ancestor_mode"\n'
)
ANCESTOR_MODE_THEN_OWNER = (
    "    execute = OWNER_EXECUTE if view.uid == uid else OTHER_EXECUTE\n"
    "    if (\n"
    "        view.mode is None\n"
    "        or view.mode & (ANCESTOR_WRITABLE | SPECIAL_MODE_BITS)\n"
    "        or not view.mode & execute\n"
    "    ):\n"
    '        return "ancestor_mode"\n'
    "    if view.uid is None or view.uid not in {ROOT_UID, uid}:\n"
    '        return "ancestor_owner"\n'
)
PASSWORD_NOW = (
    "_PASSWORD_PROMPT: Final = re.compile(\n"
    '    r"(?i)\\b(?:password|passphrase)s?\\b"\n'
    '    "|كلمة المرور"\n'
    '    "|كلمة السر"\n'
    ")\n"
)
READY_BLOCK = (
    "    ready_fd = plan.ready_fd\n"
    "    if ready_fd is not None:\n"
    "        _write_all(ready_fd, READY)\n"
    "        os.close(ready_fd)\n"
)
FIRST_OUTPUT = '    _flood(2, _count(behaviour, "stderr_flood_bytes"))\n'
VERSION_OR_INSTALLED = "    if not report.installed or report.version_ok is False:\n"

M = [
    # --- the review's own ids (finding 1: RV-P1, RV-P2) --------------------------------------
    ("RV-P1", STATUS_FILE, [(VERSION_OR_INSTALLED, "    if report.version_ok is False:\n")],
     STATUS, "probe_display ignores installed False (finding 1)"),
    ("RV-P2", STATUS_FILE, [(VERSION_OR_INSTALLED, "    if not report.installed:\n")],
     STATUS, "probe_display ignores version_ok False (finding 1)"),
    # --- brain_canary.py --------------------------------------------------------------------------
    ("RC1-nonce-del", CANARY_FILE, [(r"[\x21-\x7e]", r"[\x21-\x7f]")], CANARY,
     "nonce class widened to DEL (0x7f), a control character"),
    ("RC2-nonce-bang", CANARY_FILE, [(r"[\x21-\x7e]", r"[\x22-\x7e]")], CANARY,
     "nonce class narrowed: '!' (0x21) refused"),
    ("RC2b-nonce-tilde", CANARY_FILE, [(r"[\x21-\x7e]", r"[\x21-\x7d]")], CANARY,
     "nonce class narrowed: '~' (0x7e) refused"),
    ("RC3-nonce-min2", CANARY_FILE, [("{{1,{CANARY", "{{2,{CANARY")], CANARY,
     "one-character nonce refused (minimum 2)"),
    ("RC4-fault-order", CANARY_FILE, [(OK_ECHO, ECHO_OK)], CANARY,
     "echo checked before ok: a doubly wrong answer reports ECHO_MISMATCH"),
    ("RC5-nonce-max65", CANARY_FILE,
     [("{CANARY_NONCE_MAX_CHARS}}}\")", "{CANARY_NONCE_MAX_CHARS + 1}}}\")")], CANARY,
     "nonce bound 65 in the regex only"),
    # --- brain_status.py ------------------------------------------------------------------------
    ("RS1-probe-version-clause", STATUS_FILE,
     [(VERSION_OR_INSTALLED, "    if not report.installed:\n")], STATUS,
     "probe_display ignores version_ok False when no reason is given"),
    ("RS2-probe-installed-clause", STATUS_FILE,
     [(VERSION_OR_INSTALLED, "    if report.version_ok is False:\n")], STATUS,
     "probe_display ignores installed False"),
    ("RS3-probe-signin-first", STATUS_FILE, [(PROBE_ORDER, PROBE_SWAPPED)], STATUS,
     "probe_display: signed-out checked before missing/refused version"),
    # --- providers/claude/status.py -------------------------------------------------------------
    ("RSC1-inv-wrong-binary-status-read", CLAUDE_STATUS, [(STATUS_NOW, STATUS_BEFORE)], STATUS,
     "the r1 code: a refused binary's status text is read (sign-in reported from a wrong binary)"),
    ("RSC1b-only-refusal-blanks", CLAUDE_STATUS,
     [("        if status_text is None or version_refusal is not None\n",
       "        if status_text is None\n")], STATUS,
     "same as RSC1-inv through the condition alone"),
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
    ("RSC5-notinstalled-provider", CLAUDE_STATUS,
     [("        provider_id=PROVIDER,\n        account_id=account_id,\n        installed=False,",
       "        provider_id=ProviderId.AGY_CLI,\n        account_id=account_id,\n"
       "        installed=False,")], STATUS,
     "claude not-installed report names another provider"),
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
    ("RSG5-notinstalled-account", GEMINI_STATUS,
     [("        account_id=account_id,\n        installed=False,",
       "        account_id=None,\n        installed=False,")], STATUS,
     "agy not-installed report drops the account id"),
    ("RSG6-notinstalled-time", GEMINI_STATUS,
     [("        reason=reason,\n        observed_utc_ns=observed_utc_ns,",
       "        reason=reason,\n        observed_utc_ns=observed_utc_ns + 1,")], STATUS,
     "agy not-installed report carries another observation time"),
    # --- fakecli ----------------------------------------------------------------------------------
    ("RF1-count-negative", FAKE_INIT,
     [("            valid = type(value) is int and value >= 0\n",
       "            valid = type(value) is int\n")], FAKE,
     "write_fake accepts a negative flood byte count"),
    ("RF2-launcher-world-writable", FAKE_INIT,
     [("LAUNCHER_MODE: Final = 0o755", "LAUNCHER_MODE: Final = 0o777")], [B + "test_fakecli.py"],
     "launcher written world-writable (0777) instead of 0755"),
    ("RFC1-driver-raise-signal-check", FAKE_CLI,
     [("    if raise_signal is not None and (type(raise_signal) is not int or raise_signal <= 0):\n"
       '        raise FakeConfigError("raise_signal must be a signal number")\n', "")], FAKE,
     "the driver no longer refuses a raise_signal of 0 or a non-integer"),
    # --- prep judges against the T3 matrix alone --------------------------------------------------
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
    ("RP4b-account-ancestor-other-x", CLAUDE_PREP,
     [("    execute = OWNER_EXECUTE if view.uid == uid else OTHER_EXECUTE\n",
       "    execute = OTHER_EXECUTE\n")], MATRIX,
     "an account-owned ancestor is judged by the others' execute bit (0655 passes)"),
    ("RP5-claude-negative-uid", CLAUDE_PREP,
     [("    if type(uid) is not int or uid <= ROOT_UID:\n",
       "    if type(uid) is not int or uid == ROOT_UID:\n")], MATRIX,
     "claude call_refusal accepts a negative account uid (matrix alone)"),
    ("RP6-gemini-bool-uid", GEMINI_PREP,
     [("    if type(uid) is not int or uid <= ROOT_UID:\n",
       "    if uid <= ROOT_UID:\n")], MATRIX,
     "gemini call_refusal accepts uid True (matrix alone)"),
    ("RP7-gemini-auth-owner-first", GEMINI_PREP, [(AUTH_MODE_OWNER, AUTH_OWNER_MODE)], MATRIX,
     "gemini auth_file_refusal: owner checked before mode"),
    ("RP8-claude-dir-mode-before-kind", CLAUDE_PREP, [(DIR_KIND_MODE, DIR_MODE_KIND)], MATRIX,
     "claude account_dir_refusal: mode checked before kind"),
    ("RP9-claude-auth-mode-before-kind", CLAUDE_PREP, [(AUTH_KIND_MODE, AUTH_MODE_KIND)], MATRIX,
     "claude auth_file_refusal: mode checked before kind"),
    ("RP9b-gemini-auth-mode-before-kind", GEMINI_PREP, [(AUTH_KIND_MODE, AUTH_MODE_KIND)],
     MATRIX, "gemini auth_file_refusal: mode checked before kind"),
    ("RP9c-gemini-dir-mode-before-kind", GEMINI_PREP, [(DIR_KIND_MODE, DIR_MODE_KIND)],
     MATRIX, "gemini account_dir_refusal: mode checked before kind"),
    ("RP10-ancestor-mode-before-owner", CLAUDE_PREP,
     [(ANCESTOR_OWNER_THEN_MODE, ANCESTOR_MODE_THEN_OWNER)], MATRIX,
     "claude ancestor_refusal: mode checked before owner"),
    # --- login detectors against the T2 corpus alone ------------------------------------------
    ("RL1-long-run-41", CLI,
     [('_LONG_RUN: Final = re.compile(r"[A-Za-z0-9+/_=-]{40,}")',
       '_LONG_RUN: Final = re.compile(r"[A-Za-z0-9+/_=-]{41,}")')], CORPUS,
     "token run threshold 41 (a 40-char mixed run no longer token-shaped)"),
    ("RL2-long-run-39", CLI,
     [('_LONG_RUN: Final = re.compile(r"[A-Za-z0-9+/_=-]{40,}")',
       '_LONG_RUN: Final = re.compile(r"[A-Za-z0-9+/_=-]{39,}")')], CORPUS,
     "token run threshold 39 (a 39-char mixed run token-shaped)"),
    ("RL2b-long-run-20", CLI,
     [('_LONG_RUN: Final = re.compile(r"[A-Za-z0-9+/_=-]{40,}")',
       '_LONG_RUN: Final = re.compile(r"[A-Za-z0-9+/_=-]{20,}")')], CORPUS,
     "token run threshold 20 (the review's RL2)"),
    ("RL3-password-no-boundary", CLI,
     [('    r"(?i)\\b(?:password|passphrase)s?\\b"', '    r"(?i)(?:password|passphrase)s?"')],
     CORPUS, "password prompt without word boundaries (passwordless matches)"),
    ("RL3b-password-no-end-boundary", CLI,
     [('    r"(?i)\\b(?:password|passphrase)s?\\b"', '    r"(?i)\\b(?:password|passphrase)"')],
     CORPUS, "password prompt without its end boundary"),
    ("RL4-no-break-on-refusal", CLI,
     [("            refused_host = _host_of(url)\n            break\n",
       "            refused_host = _host_of(url)\n")], CORPUS,
     "a later on-list URL clears the refusal of an earlier off-list one"),
    ("RL5-token-in-urls", CLI,
     [("        token_shaped=_token_shaped(rest),", "        token_shaped=_token_shaped(clean),")],
     CORPUS, "URLs no longer left out of the token check (corpus alone)"),
    ("RPW1-plural-dropped", CLI,
     [('    r"(?i)\\b(?:password|passphrase)s?\\b"', '    r"(?i)\\b(?:password|passphrase)\\b"')],
     CORPUS, "the r1 detector: a plural 'Passwords:' prompt is not seen"),
    ("L-M68r2", CLI, [(PASSWORD_NOW, '_PASSWORD_PROMPT: Final = re.compile(r"(?!)")\n')],
     CORPUS, "every password-prompt alternative emptied (L-M68 on the r2 regex)"),
]

LINUX_ONLY = [
    ("RF2-launcher-world-writable", FAKE_INIT,
     [("LAUNCHER_MODE: Final = 0o755", "LAUNCHER_MODE: Final = 0o777")], [B + "test_fakecli.py"],
     "launcher written world-writable (0777) instead of 0755"),
    ("RFC1-driver-raise-signal-check", FAKE_CLI,
     [("    if raise_signal is not None and (type(raise_signal) is not int or raise_signal <= 0):\n"
       '        raise FakeConfigError("raise_signal must be a signal number")\n', "")],
     [B + "test_fakecli.py"], "the driver no longer refuses a bad raise_signal (True included)"),
    ("RFC2-ready-before-output", FAKE_CLI,
     [(READY_BLOCK, ""), (FIRST_OUTPUT, READY_BLOCK + FIRST_OUTPUT)], [B + "test_fakecli.py"],
     "READY reported before any output byte is written"),
    ("RP1-claude-dir-owner-first", CLAUDE_PREP, [(DIR_MODE_OWNER, DIR_OWNER_MODE)], MATRIX,
     "claude account_dir_refusal: owner checked before mode (Linux real-tree cases too)"),
    ("RP2-claude-auth-owner-first", CLAUDE_PREP, [(AUTH_MODE_OWNER, AUTH_OWNER_MODE)], MATRIX,
     "claude auth_file_refusal: owner checked before mode (Linux real-tree cases too)"),
    ("RSC1-inv-wrong-binary-status-read", CLAUDE_STATUS, [(STATUS_NOW, STATUS_BEFORE)], STATUS,
     "the r1 code: a refused binary's status text is read"),
    ("RPW1-plural-dropped", CLI,
     [('    r"(?i)\\b(?:password|passphrase)s?\\b"', '    r"(?i)\\b(?:password|passphrase)\\b"')],
     CORPUS, "the r1 detector: a plural 'Passwords:' prompt is not seen"),
]


def engineer(path: Path) -> list[dict]:
    """The r1 engineer mutants; L-M68 is replaced by L-M68r2 (its regex text changed in r2)."""
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [row for row in rows if row["id"] != "L-M68"]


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
    which, out = sys.argv[2], Path(sys.argv[-1])
    if which == "engineer":
        body = engineer(Path(sys.argv[3]))
    else:
        body = as_json(M if which == "win" else LINUX_ONLY)
    out.write_bytes(json.dumps(body, indent=1, ensure_ascii=False).encode("utf-8"))
    print(out.name, len(body))
