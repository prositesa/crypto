"""Write the rv23 mutant table (named mutations of the design note plus reviewer mutants)."""

import json
import sys

K = ["-k", "not owned_s09 and not controlled_non_events and not documented"]
L0 = [
    "tests/unit/brain/test_cli_parsers.py",
    "tests/unit/brain/test_specs.py",
    "tests/unit/brain/test_fixture_conformance.py",
    "tests/unit/brain/test_catalog.py",
    "tests/unit/brain/test_outputs.py",
    *K,
]
PREP = ["tests/unit/brain/test_prep_claude.py", "tests/unit/brain/test_prep_gemini.py"]
CLI = "src/trader_domain/brain_cli.py"
SPECS = "src/trader_domain/brain_specs.py"
CP = "src/trader_harness/providers/claude/prep.py"
GP = "src/trader_harness/providers/gemini/prep.py"

M = []


def add(mid, file, old, new, tests, desc):
    M.append({"id": mid, "file": file, "old": old, "new": new, "tests": tests, "desc": desc})


# ---- named by the design note: T2 (login corpus oracle) on brain_cli ----
add("T2-M61", CLI, "(parts.hostname not in hosts, UrlRefusal.HOST),", "(False, UrlRefusal.HOST),", L0,
    "M61 L0 side: host allow-list removed in check_login_url")
add("T2-M68", CLI, 'r"(?i)\\b(?:password|passphrase)\\b"\n    "|كلمة المرور"\n    "|كلمة السر"',
    'r"(?!x)x"', L0, "M68 L0 side: every _PASSWORD_PROMPT alternative emptied")
add("T2-endswith", CLI, "(parts.hostname not in hosts, UrlRefusal.HOST),",
    "(not any((parts.hostname or '').endswith(h) for h in hosts), UrlRefusal.HOST),", L0,
    "host equality changed to endswith")
add("T2-ar1", CLI, '    "|كلمة المرور"\n', "", L0, "Arabic alternative 1 removed")
add("T2-ar2", CLI, '    "|كلمة السر"\n', "", L0, "Arabic alternative 2 removed")
# ---- named: T3 (account matrix oracle) on both prep modules ----
for tag, path in (("claude", CP), ("gemini", GP)):
    add(f"T3-{tag}-bittest", path, "    if view.mode != ACCOUNT_DIR_MODE:",
        "    if view.mode is None or view.mode & ACCOUNT_DIR_MODE != ACCOUNT_DIR_MODE:", PREP,
        "account dir mode != changed to a bit test")
    add(f"T3-{tag}-dirowner", path,
        '    if view.uid is None or view.uid != uid:\n        return "account_dir_owner"',
        '    if False:\n        return "account_dir_owner"', PREP, "account dir owner check removed")
    add(f"T3-{tag}-authowner", path,
        '    if view.uid is None or view.uid != uid:\n        return "auth_owner"',
        '    if False:\n        return "auth_owner"', PREP, "auth file owner check removed")
    add(f"T3-{tag}-dirsymlink", path,
        '    if view.is_symlink:\n        return "account_dir_symlink"',
        '    if False:\n        return "account_dir_symlink"', PREP, "account dir symlink check removed")
    add(f"T3-{tag}-authsymlink", path,
        '    if view.is_symlink:\n        return "auth_symlink"',
        '    if False:\n        return "auth_symlink"', PREP, "auth symlink check removed")
    add(f"T3-{tag}-0644", path, "AUTH_FILE_MODES: Final = frozenset({0o600, 0o400})",
        "AUTH_FILE_MODES: Final = frozenset({0o600, 0o400, 0o644})", PREP, "0644 auth file accepted")
# ---- named: T6 B5/B6 subset on brain_cli / brain_specs ----
add("T6-M01", CLI, "if stop is None and exit_code == 0 and signal is None and _answered(spec, parse):",
    "if stop is None and signal is None and _answered(spec, parse):", L0,
    "M01 a non-zero exit with valid JSON is OK")
add("T6-M02", CLI, "reading.final_ok = is_error is False and subtype == _SUCCESS_SUBTYPE",
    "reading.final_ok = subtype == _SUCCESS_SUBTYPE", L0, "M02 is_error ignored")
add("T6-M03", CLI, "    if not seen:\n        reading.refuse(ParseFault.EMPTY, None)\n    elif reading.finals == 0:",
    "    if not seen:\n        reading.finals = 1\n        reading.final_ok = True\n        reading.init_seen = True\n"
    "        reading.structured_output_json = '{\"decision\":\"HOLD\"}'\n    elif reading.finals == 0:", L0,
    "M03 empty claude output becomes a HOLD answer")
add("T6-M04", CLI, '    if "structured_output" not in final:\n        return\n',
    '    if "structured_output" not in final:\n        text = final.get("result", final.get("response"))\n'
    '        if isinstance(text, str) and text.strip().startswith("{"):\n'
    '            reading.structured_output_json = text.strip().splitlines()[0]\n        return\n', L0,
    "M04 the result/response text parsed when structured_output is missing")
add("T6-M23a", CLI, "    if parse.init_unreported:\n        return code_of(", "    if False:\n        return code_of(", L0,
    "M23 init event lockdown fields not reported is ignored")
add("T6-M23b", CLI, "    extra_tools = [tool for tool in parse.tools if tool not in spec.lockdown_tools]",
    "    extra_tools: list[str] = []", L0, "M23 init event tools list ignored")
add("T6-M27a", CLI, "    return None if method in ACCEPTED_AUTH_METHODS else BrainReason.AUTH_METHOD_REFUSED",
    '    return None if method in ACCEPTED_AUTH_METHODS | {"api_key"} else BrainReason.AUTH_METHOD_REFUSED', L0,
    "M27 authMethod api_key accepted (status probe)")
add("T6-M27b", CLI, "    if parse.api_key_source is not None and parse.api_key_source != _NO_KEY_SOURCE:",
    "    if False:", L0, "M27 apiKeySource in the init event ignored")
add("T6-M31", SPECS,
    '        r"Server is temporarily limiting requests \\(not your usage limit\\)",\n        BrainReason.SERVER_THROTTLED,',
    '        r"Server is temporarily limiting requests \\(not your usage limit\\)",\n        BrainReason.QUOTA_EXHAUSTED,', L0,
    "M31 server throttle taken as QUOTA")
add("T6-M19", SPECS, '"GOOGLE_APPLICATION_CREDENTIALS", "GH_TOKEN", "GITHUB_TOKEN",',
    '"GOOGLE_APPLICATION_CREDENTIALS", "GITHUB_TOKEN",', L0, "M19 GH_TOKEN allowed")
add("T6-M22", SPECS, '    "{system_file}",\n    "--tools",\n    "",\n    "--disallowedTools",',
    '    "{system_file}",\n    "--disallowedTools",', L0, 'M22 --tools "" dropped')
add("T6-M24c", SPECS, '        ("DISABLE_AUTOUPDATER", "1"),\n        ("ENABLE_CLAUDEAI_MCP_SERVERS", "false"),',
    '        ("ENABLE_CLAUDEAI_MCP_SERVERS", "false"),', L0, "M24 claude auto-update env removed")
add("T6-M24a", SPECS, '    env_required=(("AGY_CLI_DISABLE_AUTO_UPDATE", "1"),),',
    '    env_required=(("AGY_CLI_DISABLE_AUTO_UPDATE", "0"),),', L0, "M24 agy auto-update env value flipped")
add("T6-M28", SPECS, 'CLAUDE_ARGV: Final[tuple[str, ...]] = (\n    "-p",',
    'CLAUDE_ARGV: Final[tuple[str, ...]] = (\n    "-p",\n    "--bare",', L0, "M28 --bare added")
add("T6-M29", SPECS, "    upper = name.upper()\n    return (\n",
    '    upper = name.upper()\n    if upper == "CLAUDE_CODE_OAUTH_TOKEN":\n        return False\n    return (\n', L0,
    "M29 CLAUDE_CODE_OAUTH_TOKEN allowed")
# ---- reviewer mutants on the oracles the design builds on ----
add("R01-port", CLI, "(port is not None and port != _HTTPS_PORT, UrlRefusal.PORT),",
    "(port is not None and port not in (_HTTPS_PORT, 8443), UrlRefusal.PORT),", L0, "port 8443 accepted")
add("R02-userinfo", CLI, '("@" in parts.netloc, UrlRefusal.USERINFO),', "(False, UrlRefusal.USERINFO),", L0,
    "userinfo check removed")
add("R03-scheme", CLI, "(parts.scheme.lower() != _HTTPS, UrlRefusal.SCHEME),",
    '(parts.scheme.lower() not in (_HTTPS, "http"), UrlRefusal.SCHEME),', L0, "http scheme accepted")
add("R04-url-when-refused", CLI, "url=urls[0] if urls and refusal is None else None,", "url=urls[0] if urls else None,",
    L0, "URL handed out even when a URL on the screen was refused")
add("R05-no-break", CLI, "            refused_host = _host_of(url)\n            break\n",
    "            refused_host = _host_of(url)\n", L0, "later URLs overwrite the first refusal")
add("R06-token-classes", CLI, "_DIGIT.search(run) and _LOWER.search(run) and _UPPER.search(run)",
    "_LOWER.search(run) and _UPPER.search(run)", L0, "token-shaped run no longer needs a digit")
add("R07-urls-in-token", CLI, "        token_shaped=_token_shaped(rest),", "        token_shaped=_token_shaped(clean),", L0,
    "URLs included in the token-shaped check")
add("R08-success-anchor", CLI, "def _starts_line(patterns: Iterable[str], lines: Sequence[str]) -> bool:\n    return any(re.match(",
    "def _starts_line(patterns: Iterable[str], lines: Sequence[str]) -> bool:\n    return any(re.search(", L0,
    "success/paste detectors no longer anchored at line start")
add("R09-anc-special", CP, "view.mode & (ANCESTOR_WRITABLE | SPECIAL_MODE_BITS)", "view.mode & ANCESTOR_WRITABLE", PREP,
    "claude ancestor setuid/sticky bits accepted")
add("R10-anc-exec", CP, "        or not view.mode & execute\n", "", PREP, "claude ancestor traverse bit not required")
add("R11-anc-exec-owner", CP, "execute = OWNER_EXECUTE if view.uid == uid else OTHER_EXECUTE", "execute = OWNER_EXECUTE",
    PREP, "root-owned ancestor checked for owner-execute only")
add("R12-cfgdir", CP, ' or env.get("CLAUDE_CONFIG_DIR") != f"{home}/.claude":', ":", PREP,
    "CLAUDE_CONFIG_DIR not checked")
add("R13-toggles", CP, "    if any(env.get(name) != value for name, value in STATIC_ENV):", "    if False:", PREP,
    "static toggles not checked")
add("R14-home-skip", CP, "    for directory in (home, home / ACCOUNT_DIR_NAME):", "    for directory in (home / ACCOUNT_DIR_NAME,):",
    PREP, "account home itself not checked")
add("R15-uid0", CP, "    if type(uid) is not int or uid <= ROOT_UID:", "    if type(uid) is not int or uid < ROOT_UID:", PREP,
    "claude uid 0 accepted")
add("R16-dotdot", CP, '        or ".." in home.parts\n', "", PREP, "home with .. accepted")
add("R17-env-order", CP, "    refusal = environment_refusal(home, env)\n    if refusal is not None:\n        return refusal\n    for ancestor",
    "    for ancestor", PREP, "environment check skipped in call_refusal")
add("R18-merge-overwrite", GP, "    merged = dict(existing)\n    merged.update(SETTINGS_OVERRIDES)",
    "    merged = dict(SETTINGS_OVERRIDES)\n    merged.update(existing)", PREP, "user settings win over the overrides")
add("R19-settings-type", GP, "        if type(value) is not type(expected) or value != expected:", "        if value != expected:",
    PREP, "integer 0 accepted as boolean false")
add("R20-settings-key", GP, "    if any(type(key) is not str for key in existing):\n        raise", "    if False:\n        raise", PREP,
    "non-string settings key accepted")
add("R21-gem-dir2", GP, "    for part in ACCOUNT_DIR_PARTS:", "    for part in ACCOUNT_DIR_PARTS[:1]:", PREP,
    "gemini antigravity-cli dir not checked")
add("R22-env-prefix-xdg", SPECS, '    "XDG_",\n', "", L0, "XDG_ prefix no longer forbidden (R4 oracle)")
add("R23-env-upper", SPECS, "    upper = name.upper()\n    return (\n", "    upper = name\n    return (\n", L0,
    "env name compared case-sensitively (R4 oracle)")
add("R24-output-limit", CLI, "        RunnerStop.OUTPUT_LIMIT: BrainReason.OUTPUT_TOO_LARGE,",
    "        RunnerStop.OUTPUT_LIMIT: BrainReason.CLI_ERROR,", L0, "output cap stop mapped to CLI_ERROR")
add("R25-status-api", CLI, "    if api is not None and api != _FIRST_PARTY:\n        return BrainReason.AUTH_METHOD_REFUSED",
    "    if False:\n        return BrainReason.AUTH_METHOD_REFUSED", L0, "third-party apiProvider accepted in status")
add("R26-version", CLI, "    if parse.cli_version is not None and parse.cli_version != spec.version_pin:",
    "    if False:", L0, "init-event CLI version not compared (M26 L0 side)")
add("R27-lockdown-tooluse", CLI, "    used = [tool for tool in parse.tool_uses if tool not in spec.lockdown_tools]",
    "    used: list[str] = []", L0, "tool_use during the call ignored")

json.dump(M, open(sys.argv[1], "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print(len(M))
