"""Write b5.json (B5 mutants) and regress.json (the previous review's 40 survivors, re-run).

Usage: C:/Python314/python.exe -I gen_b5.py
Review scratch only; the tree is never changed (mutants are applied to the COPY inside the runner).
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
WORK = BASE / "work"
PREV = BASE.parent / "mutation"
CLI = "src/trader_domain/brain_cli.py"
SPC = "src/trader_domain/brain_specs.py"
TESTS = ["tests/unit/brain", "tests/integration/brain"]

M: list[dict] = []


def mut(mid: str, area: str, file: str, old: str, new: str, desc: str) -> None:
    M.append({"id": mid, "area": area, "file": file, "old": old, "new": new, "desc": desc,
              "tests": TESTS})  # fmt: skip


# --- parsing and schema validation of the CLI output -------------------------------------------
mut("P1", "schema", CLI,
    "        parse.fault is None\n        and parse.finals == 1\n",
    "        parse.finals == 1\n",
    "_answered ignores a parse fault (garbage or a cap breach AFTER the result still answers)")
mut("P2", "schema", CLI,
    "    reading.final_ok = is_error is False and subtype == _SUCCESS_SUBTYPE",
    "    reading.final_ok = is_error is False",
    "a result with is_error false but a non-success subtype counts as success")
mut("P3", "schema", CLI,
    "    if nesting_depth(text) > MAX_NESTING:",
    "    if nesting_depth(text) > MAX_NESTING + 1:",
    "CLI JSON nesting cap off by one (33 levels accepted)")
mut("P4", "schema", CLI,
    "    elif len(text) > MAX_STDOUT_CHARS:",
    "    elif len(text) > MAX_STDOUT_CHARS * 2:",
    "agy envelope: the 4 MiB stdout cap doubled")
mut("P6", "lockdown", CLI,
    "            reading.mcp_servers.append(_name(named))",
    "            if isinstance(named, str):\n                reading.mcp_servers.append(_name(named))",
    "an MCP server entry without a text name is not counted (lockdown)")
mut("P7", "schema", CLI,
    '        items = (f"{json.dumps(key)}:{_json_text(item)}" for key, item in value.items())',
    '        items = (f"{json.dumps(key, ensure_ascii=False)}:{_json_text(item)}" for key, item in value.items())',
    "answer JSON keys no longer ASCII-escaped")
mut("P8", "classify", CLI,
    "    if parse.rate_limit_status == _RATE_LIMIT_REJECTED:",
    '    if parse.rate_limit_status in (_RATE_LIMIT_REJECTED, "allowed_warning"):',
    "a rate-limit WARNING read as a rejection (guessed QUOTA)")
mut("P9", "classify", CLI,
    "    texts = (parse.failure_text, stderr_tail, stdout_tail)",
    "    texts = (parse.failure_text, stderr_tail)",
    "plain stdout no longer searched for the anchored texts")
mut("P10", "schema", CLI,
    "    if model and model != _SYNTHETIC_MODEL and reading.model_reported is None:",
    "    if model and reading.model_reported is None:",
    "the '<synthetic>' model of an error message reported as the model")
mut("P13", "schema", CLI,
    "    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_INT64:",
    "    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value:",
    "a token count above int64 kept")
mut("P16", "schema", CLI,
    "    if len(text) > MAX_OUTPUT_JSON_BYTES:",
    "    if len(text) > MAX_OUTPUT_JSON_BYTES + 1:",
    "answer cap off by one (64 KiB + 1 accepted)")
mut("P20", "schema", CLI,
    "    if not isinstance(structured, dict):",
    "    if not isinstance(structured, dict | list):",
    "a structured_output that is a LIST accepted as the answer")
mut("P21", "schema", CLI,
    "    if rest.strip():\n        raise _StrictJsonError(ParseFault.NOT_JSON)\n    return value",
    "    return value",
    "text after the JSON object of a line accepted")
mut("P22", "schema", CLI,
    "    if len(result) != len(pairs):",
    "    if False:",
    "duplicate JSON keys accepted (M06)")
mut("P23", "schema", CLI,
    "        parse_float=Decimal, parse_constant=_refuse_constant, object_pairs_hook=_unique_pairs",
    "        parse_float=Decimal, object_pairs_hook=_unique_pairs",
    "NaN and Infinity accepted (M05)")

# --- lockdown ----------------------------------------------------------------------------------
mut("L1", "lockdown", CLI,
    "    used = [tool for tool in parse.tool_uses if tool not in spec.lockdown_tools]",
    "    used: list[str] = []",
    "a tool CALL outside the lockdown set ignored")
mut("L2", "lockdown", CLI,
    "        and (parse.init_seen or not spec.lockdown_init_required)",
    "        and True",
    "a Claude answer counts without the init event (M23)")
mut("L3", "lockdown", CLI,
    '        if isinstance(block, dict) and (_text(block, "type") or "").endswith("tool_use"):',
    '        if isinstance(block, dict) and (_text(block, "type") or "") == "tool_use":',
    "server_tool_use / mcp_tool_use blocks not seen as tool calls")
mut("L4", "lockdown", CLI,
    '    if parse.mcp_servers:\n        return code_of("mcp_server", parse.mcp_servers[0])\n',
    "",
    "an MCP server in the init event ignored")

# --- classify: evidence order (state transitions of a call) ---------------------------------------
mut("C1", "classify", CLI,
    "    if stop is None and exit_code == 0 and signal is None and _answered(spec, parse):",
    "    if exit_code == 0 and signal is None and _answered(spec, parse):",
    "an answer counts although the runner stopped the call (TIMEOUT / SIGN_IN_PROMPT)")
mut("C2", "classify", CLI,
    "    breach = lockdown_fault(spec, parse)\n    if breach is not None:\n"
    "        return Classification(BrainReason.LOCKDOWN_VIOLATION, None, breach)\n"
    "    if stop is not None and stop in _DECISIVE_STOPS:\n"
    '        return _abstain(_DECISIVE_STOPS[stop], "runner", stop.value)\n',
    "    if stop is not None and stop in _DECISIVE_STOPS:\n"
    '        return _abstain(_DECISIVE_STOPS[stop], "runner", stop.value)\n'
    "    breach = lockdown_fault(spec, parse)\n    if breach is not None:\n"
    "        return Classification(BrainReason.LOCKDOWN_VIOLATION, None, breach)\n",
    "a runner stop hides a lockdown breach")
mut("C3", "classify", CLI,
    "    identity = _identity_fault(spec, parse)\n    if identity is not None:\n        return identity\n"
    "    if stop is None and exit_code == 0 and signal is None and _answered(spec, parse):\n"
    "        return _ANSWERED\n",
    "    if stop is None and exit_code == 0 and signal is None and _answered(spec, parse):\n"
    "        return _ANSWERED\n"
    "    identity = _identity_fault(spec, parse)\n    if identity is not None:\n        return identity\n",
    "identity (API key, version, auth error) checked only after an answer")
mut("C4", "classify", CLI,
    "        lambda: _structured_failure(parse, now_utc),\n        lambda: _anchored(spec, texts, now_utc),\n",
    "        lambda: _anchored(spec, texts, now_utc),\n        lambda: _structured_failure(parse, now_utc),\n",
    "anchored texts before structured fields")
mut("C5", "classify", CLI,
    "        lambda: _structured_failure(parse, now_utc),\n        lambda: _anchored(spec, texts, now_utc),\n"
    '        lambda: None if stop is None else _abstain(_LATE_STOPS[stop], "runner", stop.value),\n',
    '        lambda: None if stop is None else _abstain(_LATE_STOPS[stop], "runner", stop.value),\n'
    "        lambda: _structured_failure(parse, now_utc),\n        lambda: _anchored(spec, texts, now_utc),\n",
    "the runner's TIMEOUT stop hides a QUOTA or sign-in that the output names")
mut("C6", "classify", CLI,
    "    if parse.final_subtype == _MAX_TURNS_SUBTYPE:\n"
    "        return _abstain(BrainReason.INVALID_OUTPUT, _MAX_TURNS_SUBTYPE)\n",
    "",
    "error_max_turns (schema not satisfied) no longer INVALID")
mut("C8", "classify", CLI,
    "    if exit_code in _TIMEOUT_EXITS and parse.finals == 0:",
    "    if exit_code in _TIMEOUT_EXITS:",
    "exit 143 after a final event read as TIMEOUT")
mut("C9", "classify", CLI,
    "_KILL_SIGNALS: Final = frozenset({1, 2, 9, 15})",
    "_KILL_SIGNALS: Final = frozenset({1, 2, 9, 11, 15})",
    "SIGSEGV read as a TIMEOUT kill")
mut("C12", "classify", CLI,
    "    if parse.auth_error == _AUTHENTICATION_FAILED:",
    "    if parse.auth_error is not None:",
    "ANY assistant error (rate_limit, billing, server) read as NOT_SIGNED_IN (guessed sign-in)")
mut("C14", "classify", CLI,
    "        if resets_s is not None and now_s < resets_s <= now_s + _HORIZON_S:",
    "        if resets_s is not None:",
    "a rate-limit reset in the past or beyond 8 days accepted")
mut("C15", "classify", CLI,
    "            until = resets_s * NS_PER_SECOND",
    "            until = resets_s * 1_000_000",
    "rate-limit reset seconds scaled to ms, not ns")
mut("C18", "classify", CLI,
    "            if row.resets:",
    "            if False:",
    "the reset time of a usage-limit text not read")

# --- status, version, identity ------------------------------------------------------------------
mut("A2", "status", CLI,
    "    return None if method in ACCEPTED_AUTH_METHODS else BrainReason.AUTH_METHOD_REFUSED",
    "    return None if method in ACCEPTED_AUTH_METHODS or method is None else BrainReason.AUTH_METHOD_REFUSED",
    "a status without authMethod accepted (UNKNOWN as PASS, M27 variant)")
mut("A4", "status", CLI,
    "    return None if version == spec.version_pin else BrainReason.VERSION_MISMATCH",
    '    return None if version.split(".")[:2] == spec.version_pin.split(".")[:2] else BrainReason.VERSION_MISMATCH',
    "version probe compares major.minor only")
mut("A5", "status", CLI,
    "    match = re.fullmatch(spec.version_regex, strip_terminal(text).strip())",
    "    match = re.search(spec.version_regex, strip_terminal(text).strip())",
    "version read from anywhere in the text")
mut("A7", "status", CLI,
    "        if any(re.match(pattern, line) for pattern in spec.sign_in_prompts):",
    "        if any(re.search(pattern, line) for pattern in spec.sign_in_prompts):",
    "live stop fires on a sign-in prompt quoted inside a line")
mut("A9", "status", CLI,
    "    if parse.cli_version is not None and parse.cli_version != spec.version_pin:",
    "    if False:",
    "the init event's CLI version not checked (M26)")
mut("A10", "status", CLI,
    "    if parse.api_key_source is not None and parse.api_key_source != _NO_KEY_SOURCE:",
    "    if False:",
    "an API key source in the init event accepted")

# --- reset times and backoff (arithmetic) --------------------------------------------------------
mut("R1", "reset", CLI,
    '        hour = hour % _AM_PM_HOURS + (_AM_PM_HOURS if ampm.lower().startswith("p") else 0)',
    '        hour = hour + (_AM_PM_HOURS if ampm.lower().startswith("p") else 0)',
    "12am/12pm not folded (12pm -> 24)")
mut("R2", "reset", CLI,
    "        if not 1 <= hour <= _AM_PM_HOURS:",
    "        if not 0 <= hour <= _AM_PM_HOURS:",
    "'0am' accepted")
mut("R3", "reset", CLI,
    '    elif match["mm"] is None or hour > _LAST_HOUR:',
    "    elif hour > _LAST_HOUR:",
    "a bare number ('resets 3') read as a 24h clock")
mut("R4", "reset", CLI,
    "    if minute > _LAST_MINUTE:\n        return None\n",
    "",
    "minute > 59 not refused")
mut("R5", "reset", CLI,
    "    return moment if moment > now_utc else moment + step",
    "    return moment if moment >= now_utc else moment + step",
    "a reset equal to now is today, not the next one")
mut("R6", "reset", CLI,
    "        step = timedelta(days=_DAYS_PER_WEEK)",
    "        step = timedelta(days=1)",
    "a weekday reset that passed rolls one day, not one week")
mut("R7", "reset", CLI,
    "    for year in (now_utc.year, now_utc.year + 1):",
    "    for year in (now_utc.year,):",
    "a dated reset never crosses into next year")
mut("R8", "reset", CLI,
    "            if weekday and _WEEKDAYS.index(weekday[:3].lower()) != moment.weekday():\n"
    "                return None\n",
    "",
    "a date whose weekday contradicts it accepted")
mut("R9", "reset", CLI,
    "    return now_utc < moment <= now_utc + MAX_RESET_HORIZON",
    "    return now_utc <= moment <= now_utc + MAX_RESET_HORIZON",
    "a reset at exactly now accepted")
mut("R10", "reset", CLI,
    "    return now_utc < moment <= now_utc + MAX_RESET_HORIZON",
    "    return now_utc < moment",
    "no 8-day horizon on reset times")
mut("R11", "reset", CLI,
    "    return zone is None or zone.strip().lower() in _UTC_NAMES",
    "    return True",
    "a non-UTC zone read as UTC")
mut("R12", "reset", CLI,
    "    return min(QUOTA_BACKOFF_FIRST_S << unknown_resets, QUOTA_BACKOFF_MAX_S)",
    "    return min(QUOTA_BACKOFF_FIRST_S << (unknown_resets + 1), QUOTA_BACKOFF_MAX_S)",
    "backoff starts at 60 min, not 30")
mut("R13", "reset", CLI,
    "    return min(QUOTA_BACKOFF_FIRST_S << unknown_resets, QUOTA_BACKOFF_MAX_S)",
    "    return QUOTA_BACKOFF_FIRST_S << unknown_resets",
    "backoff not capped at 6 h")
mut("R14", "reset", CLI,
    '    return now_utc + timedelta(hours=int(match["h"] or 0), minutes=int(match["m"] or 0))',
    '    return now_utc + timedelta(minutes=int(match["h"] or 0), hours=int(match["m"] or 0))',
    "'in 2h 30m' hours and minutes swapped")

# --- terminal text and sign-in screens ----------------------------------------------------------
mut("T1", "signin", CLI,
    '_CONTROL: Final = re.compile(r"[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\x7f-\\x9f]")',
    '_CONTROL: Final = re.compile(r"[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f]")',
    "C1 controls (DEL, NEL U+0085, ...) kept by strip_terminal")
mut("T2", "signin", CLI,
    '        return f"{target} " if target else ""',
    '        return ""',
    "OSC-8 link target dropped (a hidden phishing target escapes the URL check)")
mut("T4", "signin", CLI,
    "        (port is not None and port != _HTTPS_PORT, UrlRefusal.PORT),",
    "        (False, UrlRefusal.PORT),",
    "a sign-in URL with another port accepted (M61)")
mut("T5", "signin", CLI,
    '        ("@" in parts.netloc, UrlRefusal.USERINFO),',
    "        (False, UrlRefusal.USERINFO),",
    "user part in a sign-in URL not refused as such")
mut("T7", "signin", CLI,
    "        (parts.scheme.lower() != _HTTPS, UrlRefusal.SCHEME),",
    '        (parts.scheme.lower() not in (_HTTPS, "http"), UrlRefusal.SCHEME),',
    "plain http sign-in URL accepted (M61)")
mut("T8", "signin", CLI,
    "    for url in urls:\n        refusal = check_login_url(url, spec.login_url_hosts)",
    "    for url in urls[:1]:\n        refusal = check_login_url(url, spec.login_url_hosts)",
    "only the first URL of a sign-in screen checked (M61)")
mut("T9", "signin", CLI,
    "        url=urls[0] if urls and refusal is None else None,",
    "        url=urls[0] if urls else None,",
    "a refused screen still hands out its first URL")
mut("T10", "signin", CLI,
    "    r\"(?i)\\b(?:[a-z][a-z0-9+.-]{0,15}://|javascript:|vbscript:|data:)[^\\s<>\\\"'`]+\"",
    "    r\"(?i)\\b(?:[a-z][a-z0-9+.-]{0,15}://)[^\\s<>\\\"'`]+\"",
    "javascript:/vbscript:/data: URLs not seen on a sign-in screen")
mut("T12", "signin", CLI,
    "        token_shaped=_token_shaped(rest),",
    "        token_shaped=_token_shaped(clean),",
    "URL state values counted as token-shaped")
mut("T14", "signin", CLI,
    '    r"\\bsk-[A-Za-z0-9_-]{8,}|\\beyJ[A-Za-z0-9_-]{6,}|\\b(?:gh[opsu]_|github_pat_)[A-Za-z0-9_]{8,}"',
    '    r"\\bsk-[A-Za-z0-9_-]{8,}|\\b(?:gh[opsu]_|github_pat_)[A-Za-z0-9_]{8,}"',
    "a JWT (eyJ...) not seen as token-shaped")
mut("T17", "signin", CLI,
    "    return any(re.match(pattern, line) for pattern in patterns for line in lines)",
    "    return any(re.search(pattern, line) for pattern in patterns for line in lines)",
    "paste prompt / success line found inside a line")
mut("T18", "signin", CLI,
    '_TERMINAL: Final = re.compile(f"{_OSC}|{_STRING_SEQUENCE}|{_CSI}|{_CHARSET}|{_OTHER_ESCAPE}")',
    '_TERMINAL: Final = re.compile(f"{_OSC}|{_CSI}|{_CHARSET}|{_OTHER_ESCAPE}")',
    "DCS/SOS/PM/APC strings not removed")
mut("T19", "signin", CLI,
    "        (parts.hostname not in hosts, UrlRefusal.HOST),",
    '        (not any((parts.hostname or "").endswith(h) for h in hosts), UrlRefusal.HOST),',
    "host suffix match instead of exact (look-alike accepted, M61)")

# --- provider specs ------------------------------------------------------------------------------
mut("S1", "specs", SPC,
    "    return re.fullmatch(spec.model_regex, model) is not None",
    "    return re.match(spec.model_regex, model) is not None",
    "model id matched by prefix only (MODEL_REJECTED bypass)")
mut("S2", "specs", SPC,
    "    upper = name.upper()",
    "    upper = name",
    "forbidden env names compared case-sensitively (http_proxy allowed)")
mut("S3", "specs", SPC,
    'ENV_FORBIDDEN_SUFFIXES: Final = ("_API_KEY", "_AUTH_TOKEN", "_OAUTH_TOKEN")',
    'ENV_FORBIDDEN_SUFFIXES: Final = ("_API_KEY", "_AUTH_TOKEN")',
    "*_OAUTH_TOKEN no longer forbidden")
mut("S4", "specs", SPC,
    '    if forbidden:\n        raise ValueError(f"forbidden environment names: {forbidden}")\n',
    "",
    "render_env lets a forbidden name through")
mut("S5", "specs", SPC,
    '    if len(set(names)) != len(names):\n        raise ValueError("an environment name occurs twice")\n',
    "",
    "render_env accepts a name twice (later one wins)")
mut("S6", "specs", SPC,
    '    if unused:\n        raise ValueError(f"values for placeholders the template does not have: {unused}")\n',
    "",
    "render_argv silently drops an unused value")
mut("S7", "specs", SPC,
    '    if _NUL in value:\n        raise ValueError(f"the value of {{{name}}} holds a NUL character")\n',
    "",
    "a NUL in an argv/env value accepted")
mut("S9", "specs", SPC,
    '    if {"provider", "version"} & set(values):\n'
    '        raise ValueError("provider and version come from the spec, never from the caller")\n',
    "",
    "caller may override provider/version in the env (PATH to another binary dir)")
mut("S10", "specs", SPC,
    "    if spec.login_kind is not LoginKind.PASTE_CODE:\n        return False\n",
    "",
    "a pasted code accepted for a DEVICE_CODE sign-in")
mut("S11", "specs", SPC,
    '_PASTE_CODE_REGEX: Final = rf"[\\x21-\\x7e]{{{PASTE_CODE_MIN_CHARS},{PASTE_CODE_MAX_CHARS}}}"',
    '_PASTE_CODE_REGEX: Final = rf"[\\x20-\\x7e]{{{PASTE_CODE_MIN_CHARS},{PASTE_CODE_MAX_CHARS}}}"',
    "a space accepted in a pasted code")
mut("S12", "specs", SPC,
    '    "--strict-mcp-config",\n',
    "",
    "--strict-mcp-config dropped from the Claude argv")
mut("S14", "specs", SPC,
    '    model_regex=r"gemini-[a-z0-9][a-z0-9.-]{0,62}",',
    '    model_regex=r"[a-z]+-[a-z0-9][a-z0-9.-]{0,62}",',
    "agy model grammar no longer keeps Gemini on its family")
mut("S15", "specs", SPC,
    '    "--disable-slash-commands",\n',
    '    "--disable-slash-commands",\n    "--bare",\n',
    "--bare added to the Claude argv (M28)")
mut("S17", "specs", SPC,
    '    env_required=(("AGY_CLI_DISABLE_AUTO_UPDATE", "1"),),',
    "    env_required=(),",
    "agy auto-update env removed (M24)")
mut("S18", "specs", SPC,
    '    "--tools",\n    "",\n',
    "",
    '--tools "" dropped from the Claude argv (M22)')


def regress() -> list[dict]:
    allm = json.loads((PREV / "tools" / "all.json").read_text(encoding="utf-8"))["mutants"]
    table = (PREV / "table-compact.txt").read_text(encoding="utf-8").splitlines()
    survivors = {line.split()[0] for line in table if "SURVIVED" in line}
    out = []
    for m in allm:
        if m["id"] in survivors:
            item = dict(m)
            item["id"] = "RG-" + m["id"]
            item["tests"] = TESTS
            out.append(item)
    return out


def main() -> int:
    ids = [m["id"] for m in M]
    assert len(ids) == len(set(ids))
    bad = []
    for m in M:
        text = (WORK / m["file"]).read_text(encoding="utf-8")
        if text.count(m["old"]) != 1:
            bad.append((m["id"], text.count(m["old"])))
    reg = regress()
    for m in reg:
        text = (WORK / m["file"]).read_text(encoding="utf-8")
        if text.count(m["old"]) != 1:
            bad.append((m["id"], text.count(m["old"])))
    print("B5 mutants", len(M), "regress", len(reg), "bad", bad)
    (HERE / "b5.json").write_text(json.dumps({"timeout_s": 1500, "fresh_hypothesis_db": True,
                                              "mutants": M}, indent=1), encoding="utf-8")  # fmt: skip
    (HERE / "regress.json").write_text(json.dumps({"timeout_s": 1500, "fresh_hypothesis_db": True,
                                                   "mutants": reg}, indent=1), encoding="utf-8")  # fmt: skip
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
