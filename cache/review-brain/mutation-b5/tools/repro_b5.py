"""Reproductions of the B5 review findings, run INSIDE the Linux runner on the UNMUTATED copy.

Usage (host): launch_cmd.py repro repro_b5.py
Each case prints one line ``REPRO <id> <what> -> <observed>``; nothing is changed.
"""

import json
from datetime import UTC, datetime

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import (
    classify,
    extract_login,
    parse_claude_auth_status,
    parse_claude_stream,
    parse_stdout,
)
from trader_domain.brain_specs import AGY_SPEC

NOW = datetime(2026, 10, 15, 19, 0, tzinfo=UTC)
CLAUDE = ProviderId.CLAUDE_CLI
INIT = {
    "type": "system",
    "subtype": "init",
    "tools": ["StructuredOutput"],
    "mcp_servers": [],
    "model": "claude-sonnet-5-5",
    "apiKeySource": "none",
    "claude_code_version": "2.1.292",
}
RESULT = {
    "type": "result",
    "subtype": "success",
    "is_error": False,
    "num_turns": 2,
    "result": '{"side":"HOLD"}',
    "structured_output": {"side": "HOLD"},
}


def show(case: str, what: str, value: object) -> None:
    print(f"REPRO {case} {what} -> {value}", flush=True)


def cls(parse, exit_code=0, stderr=""):  # noqa: ANN001, ANN202
    return tuple(classify(parse.provider, exit_code, None, "", stderr, parse, now_utc=NOW))


def stream(*events: dict) -> list[str]:
    return [json.dumps(e) for e in events]


def without(event: dict, key: str) -> dict:
    return {k: v for k, v in event.items() if k != key}


# F1: the lockdown proof fails OPEN when the init event does not list its tools as a list.
show("F1.control", "init tools [StructuredOutput, Bash]",
     cls(parse_claude_stream(stream({**INIT, "tools": ["StructuredOutput", "Bash"]}, RESULT))))
show("F1.a", "init WITHOUT a tools key", cls(parse_claude_stream(stream(without(INIT, "tools"), RESULT))))
show("F1.b", "init tools as a string 'Bash'",
     cls(parse_claude_stream(stream({**INIT, "tools": "Bash"}, RESULT))))
show("F1.c", "init mcp_servers as an object",
     cls(parse_claude_stream(stream({**INIT, "mcp_servers": {"files": {"status": "connected"}}}, RESULT))))
show("F1.d", "init WITHOUT an mcp_servers key",
     cls(parse_claude_stream(stream(without(INIT, "mcp_servers"), RESULT))))

# F2: identity fields that are missing pass (UNKNOWN treated as PASS).
show("F2.control", "init apiKeySource ANTHROPIC_API_KEY",
     cls(parse_claude_stream(stream({**INIT, "apiKeySource": "ANTHROPIC_API_KEY"}, RESULT))))
show("F2.a", "init WITHOUT apiKeySource", cls(parse_claude_stream(stream(without(INIT, "apiKeySource"), RESULT))))
show("F2.b", "init WITHOUT claude_code_version",
     cls(parse_claude_stream(stream(without(INIT, "claude_code_version"), RESULT))))
show("F2.c", "init apiKeySource as a number 7",
     cls(parse_claude_stream(stream({**INIT, "apiKeySource": 7}, RESULT))))
status = json.dumps({"loggedIn": True, "authMethod": "claude.ai"})
show("F2.d", "auth status WITHOUT apiProvider", parse_claude_auth_status(status).reason)

# F3: parse_stdout splits JSON Lines with str.splitlines(): U+2028, U+2029, U+0085 inside a JSON
# string (JSON.stringify writes them raw) cut a valid event in two.
for name, char in (("U+2028", " "), ("U+2029", " "), ("U+0085", "\u0085")):
    answer = {**RESULT, "result": f"thesis{char}line two", "structured_output": {"thesis": f"a{char}b"}}
    text = "".join(line + "\n" for line in (json.dumps(INIT), json.dumps(answer, ensure_ascii=False)))
    assert char in text
    parsed = parse_stdout(CLAUDE, text)
    show(f"F3.{name}", "parse_stdout fault", parsed.fault)
    show(f"F3.{name}", "classify via parse_stdout", cls(parsed))
    show(f"F3.{name}", "classify via split('\\n')", cls(parse_claude_stream(text.split("\n"))))

# F5: the LAST rate_limit_event wins: a rejection followed by another window's warning is lost.
reset = int(NOW.timestamp()) + 7200
rejected = {"type": "rate_limit_event",
            "rate_limit_info": {"status": "rejected", "resetsAt": reset, "rateLimitType": "five_hour"}}
warned = {"type": "rate_limit_event",
          "rate_limit_info": {"status": "allowed_warning", "resetsAt": reset + 86400,
                              "rateLimitType": "seven_day"}}
failed = {**RESULT, "is_error": True, "structured_output": None, "result": "API Error: 429"}
show("F5.control", "rejected only", cls(parse_claude_stream(stream(INIT, rejected, failed)), exit_code=1))
show("F5.a", "rejected then warning", cls(parse_claude_stream(stream(INIT, rejected, warned, failed)), exit_code=1))

# F6: a URL glued to a run of 17+ letters is never extracted, so it is never checked.
hidden = ("Sign in at abcdefghijklmnopqrstu\x1b]8;;https://evil.example/\x1b\\"
          "https://accounts.google.com/o/oauth2/auth\x1b]8;;\x1b\\")
view = extract_login(hidden, AGY_SPEC)
show("F6.a", "OSC-8 hidden target after 21 letters", (view.url, view.refusal, view.refused_host))
plain = "Visit abcdefghijklmnopqrstuvwhttps://evil.example/login or https://accounts.google.com/x"
view = extract_login(plain, AGY_SPEC)
show("F6.b", "glued plain URL", (view.url, view.refusal, view.refused_host))
short = "Sign in at abc\x1b]8;;https://evil.example/\x1b\\https://accounts.google.com/x\x1b]8;;\x1b\\"
view = extract_login(short, AGY_SPEC)
show("F6.control", "OSC-8 hidden target after 3 letters", (view.url, view.refusal, view.refused_host))
print("REPRO-DONE", flush=True)
