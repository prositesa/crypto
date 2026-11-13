"""P78-2 D3/R8: attestd's pinned answer extractor agrees with the L0 parser and classifier.

The oracle is ``trader_domain.brain_cli`` (parse_stdout + classify, as the runner will run it on
the sealed memfd) and the S01-S26 corpus whose ``expect.output_json`` the B5 conformance test
already pins. Every refusal cell is checked against the same oracle; the one documented
divergence (L0 keeps the LAST init/assistant identity facts) is pinned in the safe direction.
"""

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import pytest

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import RunnerStop, classify, parse_stdout
from trader_safebox.attestd.answer import MAX_ANSWER_BYTES, extract_answer
from trader_safebox.attestd.reply import OutputStop

FIXTURES: Final = Path(__file__).parents[2] / "fixtures" / "brain"
NOW: Final = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)
VERSIONS: Final = {"claude_cli": "2.1.292", "agy_cli": "1.3.5", "codex_cli": "0.162.1"}
TAIL: Final = 8192


def l0_answer(
    provider: str,
    text: str,
    exit_code: int | None = 0,
    signal: int | None = None,
    stop: OutputStop | None = None,
    now: datetime = NOW,
) -> bytes | None:
    """What the runner's L0 code accepts as the answer (None: an ABSTAIN)."""
    parse = parse_stdout(ProviderId(provider), text)
    found = classify(
        ProviderId(provider),
        exit_code,
        signal,
        text[-TAIL:],
        "",
        parse,
        now_utc=now,
        stop=None if stop is None else RunnerStop(stop.value),
    )
    answer = parse.structured_output_json if found.reason is None else None
    return None if answer is None else answer.encode("ascii")


def ours(
    provider: str,
    text: str,
    exit_code: int | None = 0,
    signal: int | None = None,
    stop: OutputStop | None = None,
) -> bytes | None:
    return extract_answer(
        provider,
        text.encode("utf-8"),
        version=VERSIONS.get(provider, "0.0.0"),
        exit_code=exit_code,
        signal=signal,
        stop=stop,
    )


def call_fixtures() -> list[Path]:
    return sorted(
        path
        for provider in ("claude_cli", "agy_cli", "codex_cli")
        for path in (FIXTURES / provider).glob("*.json")
        if json.loads(path.read_text(encoding="utf-8"))["input"]["kind"] == "call"
    )


@pytest.mark.parametrize(
    "path", call_fixtures(), ids=lambda path: f"{path.parent.name}/{path.stem}"
)
def test_corpus_answers_equal_the_l0_parser_and_the_pinned_expectation(path: Path) -> None:
    body = json.loads(path.read_text(encoding="utf-8"))
    given = body["input"]
    provider = body["provider"]
    text = "".join(f"{line}\n" for line in given["stdout_lines"])
    stop = None if given["stop"] is None else OutputStop(given["stop"])
    now = datetime.strptime(given["now_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    found = ours(provider, text, given["exit_code"], given["signal"], stop)
    expected = body["expect"]["output_json"]
    assert found == (None if expected is None else expected.encode("ascii"))
    assert found == l0_answer(provider, text, given["exit_code"], given["signal"], stop, now)


def test_the_corpus_covers_answers_of_all_three_providers() -> None:
    answered = set()
    for path in call_fixtures():
        body = json.loads(path.read_text(encoding="utf-8"))
        if body["expect"]["output_json"] is not None:
            answered.add(body["provider"])
    assert answered == {"claude_cli", "agy_cli", "codex_cli"}
    assert len(call_fixtures()) >= 60


def test_grok_and_unknown_providers_never_yield_an_attested_answer() -> None:
    grok = json.loads((FIXTURES / "grok_cli" / "s01-schema-valid-answer.json").read_text("utf-8"))
    text = "".join(f"{line}\n" for line in grok["input"]["stdout_lines"])
    assert grok["expect"]["output_json"] is not None
    for provider in ("grok_cli", "copilot_cli", "", "CLAUDE_CLI"):
        assert ours(provider, text) is None


# --- claude stream-json cells ---------------------------------------------------------------

ANSWER: Final = {"side": "HOLD", "confidence": 0.5}


def claude_stream(  # noqa: PLR0913 - one switch per refusal cell
    *,
    tools: object = ("StructuredOutput",),
    servers: object = (),
    key: object = "none",
    version: object = "2.1.292",
    used: str = "StructuredOutput",
    structured: object = ANSWER,
    subtype: str = "success",
    is_error: object = False,
    results: int = 1,
    init: bool = True,
    error: str | None = None,
) -> str:
    events: list[dict[str, object]] = [{"type": "system", "subtype": "ui_invalidate"}]
    if init:
        row: dict[str, object] = {"type": "system", "subtype": "init", "model": "sonnet"}
        for name, value in (("tools", tools), ("mcp_servers", servers)):
            if value is not None:
                row[name] = list(value) if isinstance(value, tuple) else value
        row["apiKeySource"] = key
        row["claude_code_version"] = version
        events.append(row)
    assistant: dict[str, object] = {
        "type": "assistant",
        "message": {"content": [{"type": "tool_use", "name": used, "input": {}}]},
    }
    if error is not None:
        assistant["error"] = error
    events.append(assistant)
    events.append({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed"}})
    result: dict[str, object] = {"type": "result", "subtype": subtype, "is_error": is_error}
    if structured is not None:
        result["structured_output"] = structured
    events.extend([result] * results)
    return "".join(json.dumps(event) + "\n" for event in events)


def test_the_claude_baseline_answers_with_key_order_and_number_text_kept() -> None:
    expected = b'{"side":"HOLD","confidence":0.5}'
    assert (
        ours("claude_cli", claude_stream()) == expected == l0_answer("claude_cli", claude_stream())
    )
    text = claude_stream(structured={"b": 1, "a": 1.5, "c": "ت"}).replace("1.5", "1.50")
    assert (
        ours("claude_cli", text)
        == b'{"b":1,"a":1.50,"c":"\\u062a"}'
        == l0_answer("claude_cli", text)
    )


CLAUDE_CELLS: Final = [
    claude_stream(tools=("StructuredOutput", "Bash")),
    claude_stream(tools=None),
    claude_stream(tools="StructuredOutput"),
    claude_stream(servers=None),
    claude_stream(servers=({"name": "fs"},)),
    claude_stream(used="Bash"),
    claude_stream(used="mcp__fs__read"),
    claude_stream(key="ANTHROPIC_API_KEY"),
    claude_stream(version="2.1.300"),
    claude_stream(init=False),
    claude_stream(results=2),
    claude_stream(results=0),
    claude_stream(is_error=True),
    claude_stream(is_error=None),
    claude_stream(subtype="error_max_turns"),
    claude_stream(structured=None),
    claude_stream(structured=["HOLD"]),
    claude_stream(structured="{}"),
    claude_stream(structured={"pad": "x" * MAX_ANSWER_BYTES}),
    claude_stream(error="authentication_failed"),
    claude_stream() + "not json\n",
    claude_stream() + '{"type":"system"} trailing\n',
    claude_stream() + '{"type":"x","k":1,"k":1}\n',
    claude_stream() + '{"type":"x","k":NaN}\n',
    claude_stream() + '{"type":7}\n',
    claude_stream() + "[]\n",
    claude_stream() + '{"type":"x","deep":' + "[" * 32 + "]" * 32 + "}\n",
    "",
    "\n\n",
]


@pytest.mark.parametrize("text", CLAUDE_CELLS, ids=[f"cell{n}" for n in range(len(CLAUDE_CELLS))])
def test_claude_refusal_cells_match_the_l0_abstain(text: str) -> None:
    assert l0_answer("claude_cli", text) is None
    assert ours("claude_cli", text) is None


@pytest.mark.parametrize(
    ("exit_code", "signal", "stop"),
    [
        (1, None, None),
        (None, 9, None),
        (None, None, None),
        (0, None, OutputStop.TIMEOUT),
        (0, None, OutputStop.OUTPUT_LIMIT),
        (0, None, OutputStop.CANCELLED),
        (0, None, OutputStop.SIGN_IN_PROMPT),
    ],
)
def test_no_answer_without_a_clean_exit_and_no_attestd_stop(
    exit_code: int | None, signal: int | None, stop: OutputStop | None
) -> None:
    text = claude_stream()
    assert l0_answer("claude_cli", text, exit_code, signal, stop) is None
    assert ours("claude_cli", text, exit_code, signal, stop) is None


@pytest.mark.parametrize("exit_code", [True, False, 0.0, "0"])
def test_a_non_native_exit_code_is_never_a_clean_exit(exit_code: object) -> None:
    assert (
        extract_answer(
            "claude_cli",
            claude_stream().encode(),
            version="2.1.292",
            exit_code=exit_code,  # type: ignore[arg-type]
            signal=None,
            stop=None,
        )
        is None
    )


def test_unknown_event_types_are_skipped_like_the_l0_reader() -> None:
    text = '{"type":"stream_event","event":{"x":1}}\n' + claude_stream() + '{"type":"later"}\n'
    assert ours("claude_cli", text) == l0_answer("claude_cli", text) is not None


def test_invalid_utf8_and_oversize_streams_yield_nothing() -> None:
    raw = claude_stream().encode() + b"\xff\n"
    assert (
        extract_answer("claude_cli", raw, version="2.1.292", exit_code=0, signal=None, stop=None)
        is None
    )
    big = claude_stream() + ('{"type":"pad","p":"' + "x" * 1024 + '"}\n') * 4100
    assert len(big) > 4 * 1024 * 1024
    assert l0_answer("claude_cli", big) is None
    assert ours("claude_cli", big) is None


@pytest.mark.parametrize(
    "late",
    [
        {"type": "system", "subtype": "init", "tools": [], "mcp_servers": [],
         "apiKeySource": "none", "claude_code_version": "2.1.292"},
        {"type": "assistant", "error": "other_error", "message": {"content": []}},
    ],
)  # fmt: skip
def test_the_pinned_divergence_refuses_any_bad_identity_fact_l0_would_overwrite(
    late: dict[str, object],
) -> None:
    # L0 keeps the LAST init's API-key source/version and the LAST assistant error; attestd
    # refuses on the first bad one. It can only decline to attest, never attest a refusal.
    early = (
        claude_stream(key="ANTHROPIC_API_KEY")
        if late["type"] == "system"
        else claude_stream(error="authentication_failed")
    )
    lines = early.splitlines()
    text = "\n".join([*lines[:-1], json.dumps(late), lines[-1]]) + "\n"
    assert l0_answer("claude_cli", text) is not None
    assert ours("claude_cli", text) is None


# --- agy envelope cells ---------------------------------------------------------------------


def agy(**fields: object) -> str:
    envelope: dict[str, object] = {
        "status": "SUCCESS",
        "response": '{"ok": false}',
        "structured_output": {"ok": True, "n": 7},
    }
    envelope.update(fields)
    return json.dumps({key: value for key, value in envelope.items() if value is not None})


def test_the_agy_answer_is_only_structured_output_never_the_response_text() -> None:
    assert ours("agy_cli", agy()) == b'{"ok":true,"n":7}' == l0_answer("agy_cli", agy())


AGY_CELLS: Final = [
    agy(status="ERROR"),
    agy(status=None),
    agy(status=1),
    agy(structured_output=None),
    agy(structured_output=[1]),
    agy() + agy(),
    agy() + " trailing",
    "[]",
    "",
    '{"status":"SUCCESS","status":"SUCCESS","structured_output":{}}',
]


@pytest.mark.parametrize("text", AGY_CELLS, ids=[f"cell{n}" for n in range(len(AGY_CELLS))])
def test_agy_refusal_cells_match_the_l0_abstain(text: str) -> None:
    assert l0_answer("agy_cli", text) is None
    assert ours("agy_cli", text) is None


# --- codex JSONL cells ----------------------------------------------------------------------


def codex(
    *items: Mapping[str, object], final: str | None = "turn.completed", finals: int = 1
) -> str:
    events: list[dict[str, object]] = [{"type": "thread.started"}, {"type": "turn.started"}]
    events.extend({"type": "item.completed", "item": item} for item in items)
    if final is not None:
        events.extend([{"type": final}] * finals)
    return "".join(json.dumps(event) + "\n" for event in events)


MESSAGE: Final = {"type": "agent_message", "text": '{"ok":true,"n":5}'}


def test_the_codex_answer_is_the_last_completed_agent_message() -> None:
    text = codex({"type": "agent_message", "text": '{"ok":false}'}, {"type": "reasoning"}, MESSAGE)
    assert ours("codex_cli", text) == b'{"ok":true,"n":5}' == l0_answer("codex_cli", text)
    wrapped = codex({"type": "agent_message", "text": '\x1b[1m{"ok":true}\x1b[0m'})
    assert ours("codex_cli", wrapped) == b'{"ok":true}' == l0_answer("codex_cli", wrapped)
    started = '{"type":"item.started","item":{"type":"agent_message","text":"{}"}}\n'
    assert ours("codex_cli", started + codex(MESSAGE)) == l0_answer(
        "codex_cli", started + codex(MESSAGE)
    )


CODEX_CELLS: Final = [
    codex(MESSAGE, {"type": "command_execution", "command": "ls"}),
    codex({"type": "file_change"}, MESSAGE),
    codex({"type": "mcp_tool_call"}, MESSAGE),
    codex({"type": "web_search"}, MESSAGE),
    codex({"text": "untyped"}, MESSAGE),
    '{"type":"item.started","item":"not an object"}\n' + codex(MESSAGE),
    codex(MESSAGE, final="turn.failed"),
    codex(MESSAGE, finals=2),
    codex(MESSAGE, final=None),
    codex({"type": "agent_message", "text": "HOLD, I think"}),
    codex({"type": "agent_message", "text": "[1, 2]"}),
    codex({"type": "agent_message", "text": '{"a":1} {"b":2}'}),
    codex({"type": "agent_message", "text": 7}),
    codex(),
    "",
]


@pytest.mark.parametrize("text", CODEX_CELLS, ids=[f"cell{n}" for n in range(len(CODEX_CELLS))])
def test_codex_refusal_cells_match_the_l0_abstain(text: str) -> None:
    assert l0_answer("codex_cli", text) is None
    assert ours("codex_cli", text) is None
