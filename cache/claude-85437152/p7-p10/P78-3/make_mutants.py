"""P78-3 T6 (and T1-T4, status): the mutant list; written to the path given as argv[1]."""

import json
import sys
from pathlib import Path

CLI = "src/trader_domain/brain_cli.py"
SPECS = "src/trader_domain/brain_specs.py"
WIRE = "src/trader_domain/brain_wire.py"
CPREP = "src/trader_harness/providers/claude/prep.py"
GPREP = "src/trader_harness/providers/gemini/prep.py"
FAKE = "tests/unit/brain/fakecli/fake_cli.py"
CANARY = "src/trader_domain/brain_canary.py"
STATUS = "src/trader_domain/brain_status.py"
CSTATUS = "src/trader_harness/providers/claude/status.py"
GSTATUS = "src/trader_harness/providers/gemini/status.py"

T_PARSERS = "tests/unit/brain/test_cli_parsers.py"
T_CONFORM = "tests/unit/brain/test_fixture_conformance.py"
T_STATUS = "tests/unit/brain/test_brain_status.py"
T_PSTATUS = "tests/unit/brain/test_provider_status.py"
T_LOGIN = "tests/unit/brain/test_login_corpus.py"
T_SPECS = "tests/unit/brain/test_specs.py"
T_WIRE = "tests/unit/brain/test_wire.py"
T_PREPC = "tests/unit/brain/test_prep_claude.py"
T_PREPG = "tests/unit/brain/test_prep_gemini.py"
T_MATRIX = "tests/unit/brain/test_account_matrix.py"
T_FAKE = "tests/unit/brain/test_fakecli.py"
T_CANARY = "tests/unit/brain/test_outputs_canary.py"

PASSWORD = (
    '_PASSWORD_PROMPT: Final = re.compile(\n'
    '    r"(?i)\\b(?:password|passphrase)\\b"\n'
    '    "|كلمة المرور"\n'
    '    "|كلمة السر"\n'
    ')'
)
HOST = "        (parts.hostname not in hosts, UrlRefusal.HOST),\n"
ANSWERED = "if stop is None and exit_code == 0 and signal is None and _answered(spec, parse):"
DIGIT = "_DIGIT.search(run) and _LOWER"
STRUCTURED = '    if "structured_output" not in final:\n        return\n'
STRUCTURED_FROM_TEXT = (
    '    if "structured_output" not in final:\n'
    "        try:\n"
    '            text = str(final.get("result") or final.get("response") or "")\n'
    '            final = {"structured_output": _strict_object(text)}\n'
    "        except _StrictJsonError:\n"
    "            return\n"
)
DIR_MODE = '    if view.mode != ACCOUNT_DIR_MODE:\n        return "account_dir_mode"'
DIR_BITS = '    if view.mode is None or view.mode & 0o077:\n        return "account_dir_mode"'
DIR_LINK = '    if view.is_symlink:\n        return "account_dir_symlink"'
AUTH_LINK = '    if view.is_symlink:\n        return "auth_symlink"'
MODES = "AUTH_FILE_MODES: Final = frozenset({0o600, 0o400})"

mutants: list[dict[str, object]] = []


def m(mid: str, file: str, edits: list[tuple[str, str]], tests: list[str], desc: str) -> None:
    mutants.append({"id": mid, "file": file, "edits": [list(e) for e in edits], "tests": tests,
                    "desc": desc})


# --- T6: B5 subset on brain_cli.py ----------------------------------------------------------------
B5_TESTS = [T_PARSERS, T_CONFORM, T_STATUS]
m("M01", CLI, [(ANSWERED, "if stop is None and signal is None and _answered(spec, parse):")],
  B5_TESTS, "a non-zero exit with valid JSON is OK")
m("M02", CLI, [("reading.final_ok = is_error is False and subtype == _SUCCESS_SUBTYPE",
                "reading.final_ok = subtype == _SUCCESS_SUBTYPE")], B5_TESTS, "is_error ignored")
m("M03", CLI, [(ANSWERED, "if stop is None and exit_code == 0 and signal is None and "
                          "(parse.fault is ParseFault.EMPTY or _answered(spec, parse)):")],
  B5_TESTS, "empty output (exit 0) becomes an answer")
m("M04", CLI, [(STRUCTURED, STRUCTURED_FROM_TEXT)], B5_TESTS,
  "the result/response text is parsed when structured_output is missing")
m("M23", CLI, [('    if subtype == "init":\n        _on_init(reading, event)',
                '    if subtype == "init":\n        pass')], B5_TESTS,
  "the lockdown init event ignored (L0 side)")
m("M27", CLI, [("    return None if method in ACCEPTED_AUTH_METHODS else "
                "BrainReason.AUTH_METHOD_REFUSED", "    return None")],
  [*B5_TESTS, T_PSTATUS], "authMethod api_key accepted")
m("M31a", SPECS, [('        r"Server is temporarily limiting requests \\(not your usage limit\\)",\n'
                   "        BrainReason.SERVER_THROTTLED,",
                   '        r"Server is temporarily limiting requests \\(not your usage limit\\)",\n'
                   "        BrainReason.QUOTA_EXHAUSTED,")],
  [T_CONFORM, T_PARSERS, T_SPECS, T_STATUS], "a server throttle taken as QUOTA (spec row)")
m("M31b", WIRE, [("        _R.SERVER_THROTTLED: _E.FAULT,", "        _R.SERVER_THROTTLED: _E.QUOTA,")],
  [T_STATUS, T_WIRE], "a server throttle taken as QUOTA (state effect)")
m("M61", CLI, [(HOST, "")], [T_PARSERS, T_LOGIN], "the URL allow-list removed (L0 side)")
m("M68", CLI, [("        password_prompt=_PASSWORD_PROMPT.search(clean) is not None,",
                "        password_prompt=False,")], [T_PARSERS, T_LOGIN],
  "a password prompt not refused (L0 side)")

# --- T6: B6 subset on brain_specs.py rows ----------------------------------------------------------
m("M19", SPECS, [('"GH_TOKEN", "GITHUB_TOKEN"', '"GITHUB_TOKEN"')], [T_SPECS],
  "GH_TOKEN in the allow-list")
m("M22", SPECS, [('    "--tools",\n    "",\n    "--disallowedTools",', '    "--disallowedTools",')],
  [T_SPECS], '--tools "" dropped')
m("M24a", SPECS, [('env_required=(("AGY_CLI_DISABLE_AUTO_UPDATE", "1"),),', "env_required=(),")],
  [T_SPECS], "agy auto-update env removed")
m("M24b", SPECS, [('        ("DISABLE_AUTOUPDATER", "1"),\n        ("ENABLE_CLAUDEAI', '        ("ENABLE_CLAUDEAI')],
  [T_SPECS], "claude auto-update env removed")
m("M28", SPECS, [('CLAUDE_ARGV: Final[tuple[str, ...]] = (\n    "-p",',
                  'CLAUDE_ARGV: Final[tuple[str, ...]] = (\n    "-p",\n    "--bare",')],
  [T_SPECS], "--bare added")
m("M29", SPECS, [('"CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_BASE_URL"', '"ANTHROPIC_BASE_URL"'),
                 ('("_API_KEY", "_AUTH_TOKEN", "_OAUTH_TOKEN")', '("_API_KEY", "_AUTH_TOKEN")')],
  [T_SPECS], "CLAUDE_CODE_OAUTH_TOKEN allowed (name and its suffix rule)")

# --- rev 2 rows re-run on the P78-3 head -------------------------------------------------------------
m("R06-digit", CLI, [(DIGIT, "_LOWER")], [T_PARSERS], "token-shaped run without a digit")
m("R06b-lower", CLI, [("_DIGIT.search(run) and _LOWER.search(run) and", "_DIGIT.search(run) and")],
  [T_PARSERS], "token-shaped run without a lower-case letter")
m("R06c-upper", CLI, [("and _LOWER.search(run) and _UPPER.search(run)", "and _LOWER.search(run)")],
  [T_PARSERS], "token-shaped run without an upper-case letter")
m("R09-special", CPREP, [("view.mode & (ANCESTOR_WRITABLE | SPECIAL_MODE_BITS)",
                          "view.mode & ANCESTOR_WRITABLE")], [T_PREPC],
  "claude ancestor setuid/setgid/sticky accepted")
m("G0-uid0", GPREP, [("uid <= ROOT_UID", "uid < ROOT_UID")], [T_PREPG],
  "gemini account uid 0 accepted")

# --- T2: login corpus, each against test_login_corpus.py alone -------------------------------------
m("L-M61", CLI, [(HOST, "")], [T_LOGIN], "host check removed from check_login_url")
m("L-M68", CLI, [(PASSWORD, '_PASSWORD_PROMPT: Final = re.compile(r"(?!)")')], [T_LOGIN],
  "every password-prompt alternative emptied")
m("L-endswith", CLI, [(HOST, "        (not any((parts.hostname or \"\").endswith(host) for host in "
                             "hosts), UrlRefusal.HOST),\n")], [T_LOGIN], "host equality made endswith")
m("L-arabic-murur", CLI, [('    "|كلمة المرور"\n', "")],
  [T_LOGIN], "Arabic alternative kalimat al-murur removed")
m("L-arabic-sirr", CLI, [('    "|كلمة السر"\n', "")], [T_LOGIN],
  "Arabic alternative kalimat al-sirr removed")
m("L-userinfo", CLI, [('        ("@" in parts.netloc, UrlRefusal.USERINFO),\n', "")], [T_LOGIN],
  "userinfo check removed")
m("L-port", CLI, [("        (port is not None and port != _HTTPS_PORT, UrlRefusal.PORT),\n", "")],
  [T_LOGIN], "port check removed")
m("L-osc8", CLI, [('        return f"{target} " if target else ""', '        return ""')], [T_LOGIN],
  "OSC-8 target no longer kept by strip_terminal")
m("L-digit", CLI, [(DIGIT, "_LOWER")], [T_LOGIN], "token class digit dropped")
m("L-lower", CLI, [("_DIGIT.search(run) and _LOWER.search(run) and", "_DIGIT.search(run) and")],
  [T_LOGIN], "token class lower dropped")
m("L-upper", CLI, [("and _LOWER.search(run) and _UPPER.search(run)", "and _LOWER.search(run)")],
  [T_LOGIN], "token class upper dropped")

# --- T3: account matrix, each against test_account_matrix.py alone ---------------------------------
m("AM-c-mode-bits", CPREP, [(DIR_MODE, DIR_BITS)], [T_MATRIX], "claude dir mode != made a bit test")
m("AM-g-mode-bits", GPREP, [(DIR_MODE, DIR_BITS)], [T_MATRIX], "gemini dir mode != made a bit test")
m("AM-c-owner", CPREP, [('        return "auth_owner"', "        return None")], [T_MATRIX],
  "claude auth owner check removed")
m("AM-g-owner", GPREP, [('        return "auth_owner"', "        return None")], [T_MATRIX],
  "gemini auth owner check removed")
m("AM-c-dir-owner", CPREP, [('        return "account_dir_owner"', "        return None")],
  [T_MATRIX], "claude dir owner check removed")
m("AM-c-symlink", CPREP, [(DIR_LINK, DIR_LINK.replace("view.is_symlink", "False"))], [T_MATRIX],
  "claude dir symlink check removed")
m("AM-g-symlink", GPREP, [(DIR_LINK, DIR_LINK.replace("view.is_symlink", "False"))], [T_MATRIX],
  "gemini dir symlink check removed")
m("AM-c-auth-symlink", CPREP, [(AUTH_LINK, AUTH_LINK.replace("view.is_symlink", "False"))],
  [T_MATRIX], "claude auth symlink check removed")
m("AM-c-0644", CPREP, [(MODES, MODES.replace("0o400}", "0o400, 0o644}"))], [T_MATRIX],
  "claude auth 0644 accepted")
m("AM-g-0644", GPREP, [(MODES, MODES.replace("0o400}", "0o400, 0o644}"))], [T_MATRIX],
  "gemini auth 0644 accepted")
m("AM-c-special", CPREP, [("view.mode & (ANCESTOR_WRITABLE | SPECIAL_MODE_BITS)",
                           "view.mode & ANCESTOR_WRITABLE")], [T_MATRIX],
  "claude ancestor special-bit check removed")
m("AM-c-ancestor-owner", CPREP, [("    if view.uid is None or view.uid not in {ROOT_UID, uid}:",
                                  "    if view.uid is None:")], [T_MATRIX],
  "claude ancestor accepts any owner")
m("AM-g-uid0", GPREP, [("uid <= ROOT_UID", "uid < ROOT_UID")], [T_MATRIX],
  "gemini account uid 0 accepted")

# --- T1: the fake CLI (F3 needs Linux) -----------------------------------------------------------------
m("F1", FAKE, [('_write_all(1, "".join(f"{line}\\n" for line in stdout_lines).encode("utf-8"))',
                '_write_all(1, "".join(f"{line}\\n" for line in stdout_lines[:-1]).encode("utf-8"))')],
  [T_FAKE], "drop the last stdout line")
m("F2", FAKE, [("    assert exit_code is not None\n    return exit_code",
                "    assert exit_code is not None\n    return 0")], [T_FAKE],
  "ignore the scenario exit code")
m("F3", FAKE, [("        signal.signal(signal.SIGTERM, signal.SIG_IGN)", "        pass")], [T_FAKE],
  "remove the SIG_IGN handler")
m("F4", FAKE, [("for name in sorted(env_allow & set(os.environ))", "for name in sorted(os.environ)")],
  [T_FAKE], "inherit the parent environment's values in the observation")

# --- T4: the canary ------------------------------------------------------------------------------------
m("C1", CANARY, [("    if set(answer) != CANARY_FIELDS:", "    if not CANARY_FIELDS <= set(answer):")],
  [T_CANARY], "allow extra fields")
m("C2", CANARY, [('    if answer["ok"] is not True:', '    if answer["ok"] != True:  # noqa: E712')],
  [T_CANARY], "accept ok: 1")
m("C3", CANARY, [('    if type(answer["echo"]) is not str or answer["echo"] != nonce:',
                  '    if type(answer["echo"]) is not str:')], [T_CANARY], "accept a different echo")

# --- M80 status mapping and the probe reports ------------------------------------------------------
S_TESTS = [T_STATUS, T_PSTATUS]
m("ST-quota", STATUS, [("        StateEffect.QUOTA: _D.RATE_LIMITED,", "        StateEffect.QUOTA: _D.ERROR,")],
  S_TESTS, "QUOTA shown as Error")
m("ST-fault", STATUS, [("        StateEffect.FAULT: _D.ERROR,", "        StateEffect.FAULT: _D.RATE_LIMITED,")],
  S_TESTS, "a fault (a throttle) shown as Rate Limited")
m("ST-signin", STATUS, [("        StateEffect.SIGN_IN_NEEDED: _D.AUTH_REQUIRED,",
                         "        StateEffect.SIGN_IN_NEEDED: _D.ERROR,")], S_TESTS,
  "sign-in needed shown as Error")
m("ST-disable", STATUS, [("        StateEffect.DISABLE: _D.UNAVAILABLE,",
                          "        StateEffect.DISABLE: _D.ERROR,")], S_TESTS, "DISABLE shown as Error")
m("ST-none", STATUS, [("        StateEffect.NONE: None,", "        StateEffect.NONE: _D.CONNECTED,")],
  S_TESTS, "a NONE-effect outcome shown as Connected")
m("ST-checking", STATUS, [("        _S.CHECKING: _D.UNAVAILABLE,", "        _S.CHECKING: _D.CONNECTED,")],
  S_TESTS, "CHECKING shown as Connected")
m("ST-okwarn", STATUS, [("        _S.OK_WARN: _D.CONNECTED,", "        _S.OK_WARN: _D.RATE_LIMITED,")],
  S_TESTS, "OK_WARN shown as Rate Limited")
m("ST-probe", STATUS, [("        return ProviderDisplay.AUTH_REQUIRED\n    return ProviderDisplay.UNAVAILABLE",
                        "        return ProviderDisplay.AUTH_REQUIRED\n    return ProviderDisplay.CONNECTED")],
  S_TESTS, "a passing probe shown as Connected before the canary")
m("ST-canary", STATUS, [("    return ProviderDisplay.CONNECTED if fault is None else None",
                         "    return ProviderDisplay.CONNECTED")], S_TESTS,
  "a wrong canary answer shown as Connected")
m("SC-order", CSTATUS, [("        reason=status_refusal if version_refusal is None else version_refusal,",
                         "        reason=version_refusal if status_refusal is None else status_refusal,")],
  S_TESTS, "claude probe: the status reason wins over the version")
m("SC-auth", CSTATUS, [("        auth_method=None if status is None else status.auth_method,",
                        "        auth_method=None,")], S_TESTS, "claude probe drops the auth method")
m("SC-unreadable", CSTATUS, [("        return _not_installed(account_id, BrainReason.CLI_ERROR, observed_utc_ns)",
                              "        return _not_installed(account_id, None, observed_utc_ns)")],
  S_TESTS, "claude probe: an unreadable version is no error")
m("SG-signed", GSTATUS, [("        signed_in=None,\n        auth_method=None,\n        reason=version_refusal,",
                          "        signed_in=version_refusal is None,\n        auth_method=None,\n"
                          "        reason=version_refusal,")], S_TESTS,
  "agy probe guesses a sign-in from the version")
m("SG-version", GSTATUS, [("        reason=version_refusal,", "        reason=None,")], S_TESTS,
  "agy probe drops the version mismatch")

Path(sys.argv[1]).write_text(json.dumps(mutants, indent=1, ensure_ascii=False), encoding="utf-8")
print(len(mutants), "mutants")
