"""Build tests/fixtures/brain/{claude_cli,agy_cli}/*.json from the redacted O2 captures (task B5).

Reads (read-only) the main tree's git-ignored .cache/brain-design/captures/{claude,agy}/, applies
the O2 redactor once more (redact.py, same folder), trims nothing out of a CAPTURED stream except
what the redactor replaces, and writes one JSON fixture per (provider, scenario). The SYNTHETIC
cells are derived from the CAPTURED ones as described in each fixture's "derivation". The
expected outcomes are written here by hand, from the brain plan, never computed by the code.

Usage: C:/Python314/python.exe -I .cache/brain-impl/B5/build_fixtures.py
"""

import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CAPTURES = Path("C:/Users/NSDAA/CRYPTO/.cache/brain-design/captures")
OUT = ROOT / "tests" / "fixtures" / "brain"
sys.path.insert(0, str(HERE))
from redact import redact  # noqa: E402

NOW = "2026-10-15T19:00:00Z"
CAPTURE_DAY = "2026-10-15"
REDACTIONS = (
    "redacted on the router (e-mail, JWT, keys, account ids, URL query values, long tokens) and "
    "again by .cache/brain-impl/B5/redact.py (uuids, session and vendor object ids, thinking "
    "signatures, cost figures)"
)


def sha16(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def claude_capture(name: str) -> dict[str, object]:
    path = CAPTURES / "claude" / name
    text = path.read_text(encoding="utf-8")
    exit_code = int(re.search(r"^# exit_code: (\d+)$", text, re.M)[1])
    stdout = text.split("## ---- stdout (redacted) ----\n", 1)[1].split(
        "\n## ---- stderr (redacted) ----\n", 1
    )[0]
    stderr = text.split("## ---- stderr (redacted) ----\n", 1)[1].split("\n## ---- end ----", 1)[0]
    return {
        "path": path,
        "exit": exit_code,
        "stdout": [line for line in redact(stdout).splitlines() if line.strip()],
        "stderr": [line for line in redact(stderr).splitlines() if line.strip()],
    }


def agy_capture(name: str) -> dict[str, object]:
    path = CAPTURES / "agy" / name
    text = path.read_text(encoding="utf-8")
    exit_code = int(re.search(r"^exit_code: (\d+)$", text, re.M)[1])
    out = re.split(r"^----- STDOUT[^\n]*-----\n", text, maxsplit=1, flags=re.M)[1]
    stdout, stderr = re.split(r"^----- STDERR[^\n]*-----\n", out, maxsplit=1, flags=re.M)
    return {
        "path": path,
        "exit": exit_code,
        "stdout": [line for line in redact(stdout).splitlines() if line.strip()],
        "stderr": [line for line in redact(stderr).splitlines() if line.strip()],
    }


def source_of(capture: dict[str, object]) -> str:
    path = capture["path"]
    assert isinstance(path, Path)
    relative = path.relative_to(CAPTURES.parent.parent.parent).as_posix()
    return f"{relative} (sha256 {sha16(path)}..., captured {CAPTURE_DAY})"


def fixture(  # noqa: PLR0913
    provider: str,
    scenario: str,
    slug: str,
    title: str,
    provenance: str,
    source: str,
    derivation: str,
    kind: str,
    expect: dict[str, object],
    *,
    stdout: list[str] | None = None,
    stderr: list[str] | None = None,
    exit_code: int | None = None,
    signal: int | None = None,
    stop: str | None = None,
    model: str | None = None,
    not_applicable: str | None = None,
) -> None:
    body: dict[str, object] = {
        "scenario": scenario,
        "provider": provider,
        "title": title,
        "provenance": provenance,
        "source": source,
        "derivation": derivation,
        "redactions": REDACTIONS if provenance == "CAPTURED" or "CAPTURED" in source else "none",
        "input": {
            "kind": kind,
            "now_utc": NOW,
            "exit_code": exit_code,
            "signal": signal,
            "stop": stop,
            "model": model,
            "stdout_lines": stdout or [],
            "stderr_lines": stderr or [],
        },
        "expect": {
            "reason": None,
            "detail_code": None,
            "quota_until_utc": None,
            "output_json": None,
            **expect,
        },
    }
    if not_applicable is not None:
        body["not_applicable"] = not_applicable
    directory = OUT / provider
    directory.mkdir(parents=True, exist_ok=True)
    name = f"{scenario.lower()}-{slug}.json"
    data = json.dumps(body, indent=1, ensure_ascii=True) + "\n"
    (directory / name).write_text(data, encoding="utf-8", newline="\n")


def events(lines: list[str]) -> list[dict[str, object]]:
    return [json.loads(line) for line in lines]


def dump(objects: list[dict[str, object]]) -> list[str]:
    return [json.dumps(obj, separators=(",", ":"), ensure_ascii=False) for obj in objects]


def with_result(base: list[str], **changes: object) -> list[str]:
    objects = events(base)
    result = objects[-1]
    assert result["type"] == "result"
    for key, value in changes.items():
        if value is ...:
            result.pop(key, None)
        else:
            result[key] = value
    return dump(objects)


def claude() -> None:  # noqa: PLR0915
    p = "claude_cli"
    s01 = claude_capture("s01-schema-valid.txt")
    s02 = claude_capture("s02-schema-fail.txt")
    s10 = claude_capture("s10-signed-out.txt")
    c01 = claude_capture("c01-status-in.txt")
    c01b = claude_capture("c01b-status-out.txt")
    c04 = claude_capture("c04-invalid-flag.txt")
    c05 = claude_capture("c05-version.txt")
    base = s01["stdout"]
    assert isinstance(base, list)
    init_line = base[1]
    answer = '{"side":"HOLD","confidence":0.5}'
    syn = "SYNTHETIC"
    from_s01 = f"derived from CAPTURED {source_of(s01)}"

    fixture(p, "S01", "schema-valid", "schema-valid answer, full production flag set",
            "CAPTURED", source_of(s01), "the capture as it is", "call",
            {"output_json": answer}, stdout=base, stderr=s01["stderr"], exit_code=s01["exit"])
    fixture(p, "S02", "schema-unsatisfiable", "a schema the prompt cannot satisfy",
            "CAPTURED", source_of(s02), "the capture as it is", "call",
            {"reason": "PROV.INVALID_OUTPUT", "detail_code": "error_max_turns"},
            stdout=s02["stdout"], stderr=s02["stderr"], exit_code=s02["exit"])
    fixture(p, "S03", "empty-stdout", "exit 0 with no output at all", syn,
            "brain plan B5 ('an empty output is ABSTAIN'); mutation M03",
            "no stdout, exit 0", "call",
            {"reason": "PROV.CLI_ERROR", "detail_code": "empty_stdout"}, exit_code=0)
    fixture(p, "S04", "exit-zero-failure", "exit 0 carrying a failure result", syn, from_s01,
            "the S01 stream with is_error true on the result event (subtype still success)",
            "call", {"reason": "PROV.CLI_ERROR", "detail_code": "failure_result"},
            stdout=with_result(base, is_error=True), exit_code=0)
    fixture(p, "S05", "nonzero-exit-with-answer", "a valid answer with exit 1", syn, from_s01,
            "the S01 stream unchanged, exit 1 (mutation M01)", "call",
            {"reason": "PROV.CLI_ERROR", "detail_code": "exit_with_answer"},
            stdout=base, exit_code=1)
    fixture(p, "S06", "answer-only-in-text", "no structured_output; the JSON only in result text",
            syn, from_s01, "the S01 stream without structured_output (mutation M04)", "call",
            {"reason": "PROV.INVALID_OUTPUT", "detail_code": "no_structured_output"},
            stdout=with_result(base, structured_output=...), exit_code=0)
    truncated = [*base[:-1], base[-1][: len(base[-1]) // 2]]
    fixture(p, "S07", "truncated-stream", "the last event cut in the middle", syn, from_s01,
            "the S01 stream with its result line cut at half its length", "call",
            {"reason": "PROV.CLI_ERROR", "detail_code": "stdout:NOT_JSON"},
            stdout=truncated, exit_code=0)
    fixture(p, "S08", "two-results", "two result events", syn, from_s01,
            "the S01 stream with its result line repeated", "call",
            {"reason": "PROV.AMBIGUOUS_OUTPUT", "detail_code": "two_finals"},
            stdout=[*base, base[-1]], exit_code=0)
    objects = events(base)
    objects[1]["tools"] = ["StructuredOutput", "Bash"]
    fixture(p, "S09", "tool-enabled", "the init event lists a tool besides StructuredOutput",
            syn, from_s01, "the S01 stream with Bash added to the init tools", "call",
            {"reason": "PROV.LOCKDOWN_VIOLATION", "detail_code": "init_tool:Bash"},
            stdout=dump(objects), exit_code=0)
    fixture(p, "S10", "signed-out-call", "a call with an empty CLAUDE_CONFIG_DIR (signed out)",
            "CAPTURED", source_of(s10), "the capture as it is", "call",
            {"reason": "PROV.NOT_SIGNED_IN", "detail_code": "authentication_failed"},
            stdout=s10["stdout"], stderr=s10["stderr"], exit_code=s10["exit"])
    fixture(p, "S11", "signed-out-status", "claude auth status with an empty config dir",
            "CAPTURED", source_of(c01b), "the capture as it is", "status",
            {"reason": "PROV.NOT_SIGNED_IN"}, stdout=c01b["stdout"], exit_code=c01b["exit"])
    objects = events(base)
    objects[1]["claude_code_version"] = "2.1.293"
    fixture(p, "S12", "version-mismatch", "the init event reports another CLI version", syn,
            from_s01, "the S01 stream with claude_code_version 2.1.293 (plan: S12 may be "
            "SYNTHETIC)", "call",
            {"reason": "PROV.VERSION_MISMATCH", "detail_code": "version:2.1.293"},
            stdout=dump(objects), exit_code=0)
    resets = 1792098000  # 2026-10-15T21:00:00Z
    quota = dump([
        json.loads(init_line),
        {"type": "rate_limit_event", "rate_limit_info": {"status": "rejected",
         "resetsAt": resets, "rateLimitType": "five_hour", "isUsingOverage": False},
         "uuid": "<redacted:uuid>", "session_id": "<redacted:uuid>"},
        {"type": "result", "subtype": "success", "is_error": True, "num_turns": 1,
         "result": "You've hit your session limit \u00b7 resets 9pm",
         "session_id": "<redacted:uuid>", "total_cost_usd": 0, "usage": {"input_tokens": 0,
         "output_tokens": 0}},
    ])
    fixture(p, "S13", "quota-with-reset", "the session limit, with its reset time", syn,
            "DOC code.claude.com/docs/en/errors (the session-limit text, per the brain plan); "
            f"the init line and the rate_limit_event shape from CAPTURED {source_of(s01)}",
            "a rejected rate_limit_event (resetsAt 21:00 UTC) and the DOC text as the result",
            "call", {"reason": "PROV.QUOTA_EXHAUSTED", "detail_code": "rate_limit:rejected",
                     "quota_until_utc": "2026-10-15T21:00:00Z"},
            stdout=quota, exit_code=1)
    credit = with_result(base, is_error=True, result="Credit balance is too low",
                         structured_output=...)
    fixture(p, "S14", "quota-no-reset", "a usage limit without a reset time", syn,
            "DOC code.claude.com/docs/en/errors ('Credit balance is too low'); " + from_s01,
            "the S01 stream, the result an error with the DOC text", "call",
            {"reason": "PROV.QUOTA_EXHAUSTED", "detail_code": "claude_cli.text5"},
            stdout=credit, exit_code=1)
    throttle = with_result(
        base, is_error=True, structured_output=...,
        result="Server is temporarily limiting requests (not your usage limit)",
    )
    fixture(p, "S15", "server-throttle", "the server throttles (not the user's limit)", syn,
            "DOC code.claude.com/docs/en/errors; " + from_s01,
            "the S01 stream, the result an error with the DOC text (mutation M31)", "call",
            {"reason": "PROV.SERVER_THROTTLED", "detail_code": "claude_cli.text2"},
            stdout=throttle, exit_code=1)
    fixture(p, "S16", "model-refused", "a model id outside the spec's grammar", syn,
            "brain plan 5.4 (provider.<id>.models.* must match the spec's model regex)",
            "the model id of another vendor", "model", {"reason": "PROV.MODEL_REJECTED"},
            model="gpt-5")
    retry = {"type": "system", "subtype": "api_retry", "attempt": 1, "max_retries": 2,
             "retry_delay_ms": 1000, "error_status": 529, "error": "overloaded_error",
             "session_id": "<redacted:uuid>", "uuid": "<redacted:uuid>"}
    overloaded = dump([
        json.loads(init_line), retry, {**retry, "attempt": 2},
        {"type": "result", "subtype": "error_during_execution", "is_error": True,
         "num_turns": 1, "result": "API Error: Repeated 529 Overloaded errors",
         "api_error_status": 529, "session_id": "<redacted:uuid>"},
    ])
    fixture(p, "S17", "overloaded", "HTTP 529 retries exhausted", syn,
            "brain plan B5 (error class from system/api_retry); the api_retry event shape is "
            f"UNVERIFIED (not captured); the init line from CAPTURED {source_of(s01)}",
            "init, two api_retry events with error_status 529, an error result", "call",
            {"reason": "PROV.OVERLOADED", "detail_code": "api_status:529"},
            stdout=overloaded, exit_code=1)
    started = [base[0], init_line]
    for scenario, slug, title, stop, signal, reason, detail in (
        ("S18", "deadline-stop", "the runner's deadline passed", "TIMEOUT", 15, "PROV.TIMEOUT",
         "runner:TIMEOUT"),
        ("S19", "cancelled", "core cancelled the call", "CANCELLED", 15, "PROV.CANCELLED",
         "runner:CANCELLED"),
        ("S20", "memory-cap", "the process group went over the memory cap", "RSS_LIMIT", 9,
         "PROV.RESOURCE_LIMIT", "runner:RSS_LIMIT"),
        ("S21", "output-cap", "standard output went over its cap", "OUTPUT_LIMIT", 15,
         "PROV.OUTPUT_TOO_LARGE", "runner:OUTPUT_LIMIT"),
    ):
        fixture(p, scenario, slug, title, syn, from_s01,
                f"the first two S01 events, then the runner's {stop} stop by signal {signal}",
                "call", {"reason": reason, "detail_code": detail}, stdout=started,
                signal=signal, stop=stop)
    fixture(p, "S22", "not-executable", "the pinned binary cannot be executed", syn,
            "POSIX: exit 127 is 'command not found' (setpriv cannot execute the binary)",
            "no stdout, exit 127, setpriv's message on stderr", "call",
            {"reason": "PROV.SPAWN_FAILED", "detail_code": "exit:127"},
            stderr=["setpriv: failed to execute /data/bin/claude_cli/2.1.292/bin/claude: "
                    "No such file or directory"], exit_code=127)
    fixture(p, "S23", "crash-signal", "the CLI dies by SIGILL", syn,
            "brain plan section 12 (Claude 2.1.292 Bun binary may SIGILL on ARMv8.0, issue "
            "#79425)", "no output, killed by signal 4", "call",
            {"reason": "PROV.CLI_ERROR", "detail_code": "signal:4"}, signal=4)
    fixture(p, "S24", "invalid-flag", "an unknown flag", "CAPTURED", source_of(c04),
            "the capture as it is", "call", {"reason": "PROV.CLI_ERROR", "detail_code": "exit:1"},
            stdout=c04["stdout"], stderr=c04["stderr"], exit_code=c04["exit"])
    status = "\n".join(c01["stdout"]).replace('"authMethod": "claude.ai"', '"authMethod": "api_key"')
    fixture(p, "S25", "auth-method-refused", "signed in with an API key instead of claude.ai",
            syn, f"derived from CAPTURED {source_of(c01)}",
            "the signed-in status with authMethod api_key (mutation M27)", "status",
            {"reason": "PROV.AUTH_METHOD_REFUSED"}, stdout=status.splitlines(), exit_code=0)
    unknown = with_result(base, is_error=True, structured_output=...,
                          result="Something unexpected happened (code 42)")
    fixture(p, "S26", "unknown-error", "an error text in no table", syn, from_s01,
            "the S01 stream, the result an error with a text no table holds", "call",
            {"reason": "PROV.CLI_ERROR", "detail_code": "exit:1"}, stdout=unknown, exit_code=1)
    fixture(p, "K01", "status-signed-in", "claude auth status, signed in with claude.ai",
            "CAPTURED", source_of(c01), "the capture as it is", "status", {},
            stdout=c01["stdout"], exit_code=c01["exit"])
    fixture(p, "K02", "version", "claude --version", "CAPTURED", source_of(c05),
            "the capture as it is", "version", {}, stdout=c05["stdout"], exit_code=c05["exit"])


def agy() -> None:  # noqa: PLR0915
    p = "agy_cli"
    ok = agy_capture("02-success.txt")
    unsat = agy_capture("03-schema-unsatisfiable.txt")
    flag = agy_capture("04-invalid-flag.txt")
    version = agy_capture("05-version.txt")
    out = agy_capture("s10-signed-out.txt")
    syn = "SYNTHETIC"
    base = ok["stdout"]
    assert isinstance(base, list) and len(base) == 1
    envelope = json.loads(base[0])
    from_ok = f"derived from CAPTURED {source_of(ok)}"

    def env(**changes: object) -> list[str]:
        copy = dict(envelope)
        for key, value in changes.items():
            if value is ...:
                copy.pop(key, None)
            else:
                copy[key] = value
        return dump([copy])

    def failure(error: str) -> list[str]:
        return dump([{"conversation_id": "", "status": "ERROR", "response": "", "error": error,
                      "duration_seconds": 0, "num_turns": 0}])

    fixture(p, "S01", "schema-valid", "schema-valid answer, production flags", "CAPTURED",
            source_of(ok), "the capture as it is", "call", {"output_json": '{"n":7,"ok":true}'},
            stdout=base, stderr=ok["stderr"], exit_code=ok["exit"])
    fixture(p, "S02", "schema-unsatisfiable", "a schema the prompt cannot satisfy (agy does not "
            "enforce it)", "CAPTURED", source_of(unsat), "the capture as it is", "call",
            {"reason": "PROV.INVALID_OUTPUT", "detail_code": "no_structured_output"},
            stdout=unsat["stdout"], stderr=unsat["stderr"], exit_code=unsat["exit"])
    fixture(p, "S03", "empty-stdout", "exit 0 with no output at all", syn,
            "brain plan B5 ('an empty output is ABSTAIN'); mutation M03", "no stdout, exit 0",
            "call", {"reason": "PROV.CLI_ERROR", "detail_code": "empty_stdout"}, exit_code=0)
    fixture(p, "S04", "exit-zero-failure", "exit 0 carrying status ERROR", syn,
            "the envelope shape of CAPTURED s10-signed-out (status ERROR, error text)",
            "status ERROR with an error text no table holds, exit 0", "call",
            {"reason": "PROV.CLI_ERROR", "detail_code": "failure_result"},
            stdout=failure("internal error"), exit_code=0)
    fixture(p, "S05", "nonzero-exit-with-answer", "a valid answer with exit 1", syn, from_ok,
            "the S01 envelope unchanged, exit 1 (mutation M01)", "call",
            {"reason": "PROV.CLI_ERROR", "detail_code": "exit_with_answer"},
            stdout=base, exit_code=1)
    fixture(p, "S06", "answer-only-in-text", "no structured_output; the JSON only in response",
            syn, from_ok, "the S01 envelope without structured_output (mutation M04)", "call",
            {"reason": "PROV.INVALID_OUTPUT", "detail_code": "no_structured_output"},
            stdout=env(structured_output=...), exit_code=0)
    fixture(p, "S07", "truncated-envelope", "the envelope cut in the middle", syn, from_ok,
            "the S01 envelope cut at half its length", "call",
            {"reason": "PROV.CLI_ERROR", "detail_code": "stdout:NOT_JSON"},
            stdout=[base[0][: len(base[0]) // 2]], exit_code=0)
    fixture(p, "S08", "two-envelopes", "two envelopes on standard output", syn, from_ok,
            "the S01 envelope twice", "call",
            {"reason": "PROV.AMBIGUOUS_OUTPUT", "detail_code": "two_finals"},
            stdout=[base[0], base[0]], exit_code=0)
    denied = [{"action": "command", "display_name": "<redacted:name>"}]
    fixture(p, "S09", "tool-request-denied", "a tool request that strict permission refused",
            syn, f"{from_ok}; denied_actions as in CAPTURED {source_of(unsat)}",
            "the S01 envelope plus a denied 'command' action: agy has no init event and reports "
            "only DENIED tool requests, so nothing ran; the request is recorded, not a lockdown, "
            "and the answer is judged on its own", "call",
            {"output_json": '{"n":7,"ok":true}'}, stdout=env(denied_actions=denied), exit_code=0)
    fixture(p, "S10", "signed-out-call", "a call with an empty HOME (signed out)", "CAPTURED",
            source_of(out), "the capture as it is (its exit 124 is the capture kit's outer "
            "timeout)", "call", {"reason": "PROV.NOT_SIGNED_IN", "detail_code": "agy_cli.text1"},
            stdout=out["stdout"], stderr=out["stderr"], exit_code=out["exit"])
    fixture(p, "S11", "signed-out-live-stop", "the sign-in prompt on stderr during a call",
            "CAPTURED", source_of(out), "the stderr of the capture, read as the runner reads it "
            "live", "watch", {"reason": "PROV.NOT_SIGNED_IN"}, stderr=out["stderr"])
    fixture(p, "S12", "version-mismatch", "agy --version prints another version", syn,
            f"derived from CAPTURED {source_of(version)} (plan: S12 may be SYNTHETIC)",
            "the version text 1.3.6 instead of the pinned 1.3.5", "version",
            {"reason": "PROV.VERSION_MISMATCH"}, stdout=["1.3.6"], exit_code=0)
    unknown_reason = ("agy's quota, throttle and overload texts are not captured yet (brain plan "
                      "section 12); an unknown text is CLI_ERROR, never a guessed QUOTA")
    for scenario, slug, title, error in (
        ("S13", "quota-with-reset", "a usage limit with a reset time (text unknown)",
         "You have exhausted your capacity on this model. Your quota will reset after 2h30m."),
        ("S14", "quota-no-reset", "a usage limit without a reset time (text unknown)",
         "Daily limit reached"),
        ("S15", "server-throttle", "Claude's throttle text in agy output",
         "Server is temporarily limiting requests (not your usage limit)"),
        ("S17", "overloaded", "an overload text (unknown)",
         "503 Service Unavailable: the model is overloaded"),
        ("S26", "unknown-error", "an error text in no table", "something unexpected happened"),
    ):
        fixture(p, scenario, slug, title, syn,
                "the envelope shape of CAPTURED " + source_of(out), unknown_reason, "call",
                {"reason": "PROV.CLI_ERROR", "detail_code": "exit:1"}, stdout=failure(error),
                exit_code=1)
    fixture(p, "S16", "model-refused", "a model id outside the spec's grammar", syn,
            "brain plan 5.4 and B4 (family separation: agy offers other vendors' models)",
            "a Claude model id given to agy", "model", {"reason": "PROV.MODEL_REJECTED"},
            model="claude-sonnet-5-5")
    started: list[str] = []
    for scenario, slug, title, stop, signal, reason, detail in (
        ("S18", "deadline-stop", "the runner's deadline passed", "TIMEOUT", 15, "PROV.TIMEOUT",
         "runner:TIMEOUT"),
        ("S19", "cancelled", "core cancelled the call", "CANCELLED", 15, "PROV.CANCELLED",
         "runner:CANCELLED"),
        ("S20", "memory-cap", "the process group went over the memory cap", "RSS_LIMIT", 9,
         "PROV.RESOURCE_LIMIT", "runner:RSS_LIMIT"),
        ("S21", "output-cap", "standard output went over its cap", "OUTPUT_LIMIT", 15,
         "PROV.OUTPUT_TOO_LARGE", "runner:OUTPUT_LIMIT"),
    ):
        fixture(p, scenario, slug, title, syn, "brain plan 5.2 (outer timeout, caps)",
                f"no output yet, then the runner's {stop} stop by signal {signal}", "call",
                {"reason": reason, "detail_code": detail}, stdout=started, signal=signal,
                stop=stop)
    fixture(p, "S22", "not-executable", "the pinned binary cannot be executed", syn,
            "POSIX: exit 127 is 'command not found' (setpriv cannot execute the binary)",
            "no stdout, exit 127, setpriv's message on stderr", "call",
            {"reason": "PROV.SPAWN_FAILED", "detail_code": "exit:127"},
            stderr=["setpriv: failed to execute /data/bin/agy_cli/1.3.5/bin/agy: "
                    "No such file or directory"], exit_code=127)
    fixture(p, "S23", "crash-signal", "the CLI dies by SIGSEGV", syn,
            "POSIX signal 11; a crash is a CLI fault, never a stop", "no output, signal 11",
            "call", {"reason": "PROV.CLI_ERROR", "detail_code": "signal:11"}, signal=11)
    fixture(p, "S24", "invalid-flag", "an unknown flag", "CAPTURED", source_of(flag),
            "the capture as it is", "call", {"reason": "PROV.CLI_ERROR", "detail_code": "exit:2"},
            stdout=flag["stdout"], stderr=flag["stderr"], exit_code=flag["exit"])
    fixture(p, "S25", "auth-method-refused", "an API-key sign-in", syn,
            "brain plan 5.2 (forbidden environment) and CAPTURED " + source_of(ok),
            "agy prints no authentication method in any output; the only API-key route is "
            "GEMINI_API_KEY or GOOGLE_API_KEY in the environment, both forbidden names that task "
            "B6 asserts absent before a spawn", "not_applicable", {},
            not_applicable="agy shows no auth method; an API key can only arrive through the "
            "forbidden environment names GEMINI_API_KEY and GOOGLE_API_KEY "
            "(brain_specs.ENV_FORBIDDEN_NAMES), which the runner never passes")
    fixture(p, "K02", "version", "agy --version", "CAPTURED", source_of(version),
            "the capture as it is", "version", {}, stdout=version["stdout"],
            exit_code=version["exit"])


def main() -> int:
    for old in OUT.glob("*/*.json"):
        old.unlink()
    claude()
    agy()
    print("written:", sorted(path.relative_to(ROOT).as_posix() for path in OUT.glob("*/*.json")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
