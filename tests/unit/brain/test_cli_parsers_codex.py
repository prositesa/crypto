"""The codex_cli stream and status parsers (brain plan wave 2.1, task B13, Codex slice).

The success and schema JSONL streams are CAPTURED: O2 case2-exec-success and
case3-exec-schema-unsatisfiable of 2026-10-24 are corpus S01 and S02, replayed below from their
fixture files (``input.stdout_lines``, read as UTF-8) with their exact answers and usage. The other
success streams here are SYNTHETIC, built from the item model the O2 kit documents (only
agent_message, reasoning and error items may appear; anything else is a tool action), each
pinning one rule, and fail closed by construction. The other CAPTURED behaviors are replayed
verbatim from their transcripts: case4's invalid-flag rejection (2026-10-15), case1's signed-in
status line (2026-10-15), case1b's signed-out status (2026-10-24) and case2's dead-token failure
stream (2026-10-24); the status lines also from their fixture files K01 and S11, where they sit on
standard error as the CLI wrote them (standard output empty).
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import pytest

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import (
    ParseFault,
    StreamParse,
    classify,
    live_stop_reason,
    lockdown_fault,
    parse_codex_stream,
    parse_status,
    parse_stdout,
)
from trader_domain.brain_specs import CODEX_SPEC
from trader_domain.brain_wire import BrainReason, CallUsage

CODEX: Final = ProviderId.CODEX_CLI
NOW: Final = datetime(2026, 10, 24, tzinfo=UTC)
ANSWER: Final = '{"ok":true,"n":4821}'
_FIXTURES: Final = Path(__file__).resolve().parents[2] / "fixtures" / "brain" / "codex_cli"


def _stream(*events: dict[str, object]) -> str:
    return "\n".join(json.dumps(event) for event in events)


def _ok_stream() -> str:
    return _stream(
        {"type": "thread.started", "thread_id": "th_1"},
        {"type": "turn.started"},
        {"type": "item.completed", "item": {"type": "reasoning"}},
        {"type": "item.completed", "item": {"type": "agent_message", "text": ANSWER}},
        {
            "type": "turn.completed",
            "usage": {
                "input_tokens": 12,
                "cached_input_tokens": 3,
                "output_tokens": 4,
                "reasoning_output_tokens": 5,
            },
        },
    )


def test_parse_stdout_dispatches_the_codex_stream() -> None:
    direct = parse_codex_stream(_ok_stream().splitlines())
    parse = parse_stdout(CODEX, _ok_stream())
    assert parse == direct
    assert parse.provider is CODEX
    assert (parse.fault, parse.finals, parse.final_ok, parse.final_subtype) == (
        None,
        1,
        True,
        "completed",
    )
    assert parse.structured_output_json == ANSWER
    assert parse.usage.input_tokens == 12
    assert parse.usage.cached_input_tokens == 3
    assert parse.usage.output_tokens == 4
    assert parse.usage.reasoning_tokens == 5


def test_a_complete_answer_classifies_ok() -> None:
    result = classify(CODEX, 0, None, "", "", parse_stdout(CODEX, _ok_stream()), now_utc=NOW)
    assert (result.reason, result.quota_until_utc_ns, result.detail_code) == (None, None, None)


def test_an_answer_with_a_failing_exit_is_never_ok() -> None:
    """Mutation M01 holds for codex too: the exit code is part of the verdict."""
    result = classify(CODEX, 1, None, "", "", parse_stdout(CODEX, _ok_stream()), now_utc=NOW)
    assert result.reason is BrainReason.CLI_ERROR
    assert result.detail_code == "exit_with_answer"


def test_the_answer_is_the_last_completed_agent_message() -> None:
    stream = _stream(
        {"type": "item.completed", "item": {"type": "agent_message", "text": '{"old":1}'}},
        {"type": "item.completed", "item": {"type": "agent_message", "text": ANSWER}},
        {"type": "turn.completed"},
    )
    parse = parse_stdout(CODEX, stream)
    assert parse.structured_output_json == ANSWER
    assert classify(CODEX, 0, None, "", "", parse, now_utc=NOW).reason is None


def test_an_item_update_is_never_the_answer() -> None:
    stream = _stream(
        {"type": "item.updated", "item": {"type": "agent_message", "text": ANSWER}},
        {"type": "turn.completed"},
    )
    parse = parse_stdout(CODEX, stream)
    assert parse.structured_output_json is None
    result = classify(CODEX, 0, None, "", "", parse, now_utc=NOW)
    assert result.reason is BrainReason.INVALID_OUTPUT


@pytest.mark.parametrize(
    "item_type", ["command_execution", "file_change", "mcp_tool_call", "web_search"]
)
def test_the_named_lockdown_items_breach_on_sight(item_type: str) -> None:
    """B13: a tool item is a breach even when the call otherwise completes with an answer."""
    stream = _stream(
        {"type": "item.started", "item": {"type": item_type}},
        {"type": "item.completed", "item": {"type": "agent_message", "text": ANSWER}},
        {"type": "turn.completed"},
    )
    parse = parse_stdout(CODEX, stream)
    assert lockdown_fault(CODEX_SPEC, parse) == f"tool_use:{item_type}"
    result = classify(CODEX, 0, None, "", "", parse, now_utc=NOW)
    assert result.reason is BrainReason.LOCKDOWN_VIOLATION


def test_an_unknown_item_type_fails_closed_as_a_tool_action() -> None:
    stream = _stream(
        {"type": "item.completed", "item": {"type": "collab_tool_call"}},
        {"type": "turn.completed"},
    )
    parse = parse_stdout(CODEX, stream)
    assert lockdown_fault(CODEX_SPEC, parse) == "tool_use:collab_tool_call"
    assert classify(CODEX, 0, None, "", "", parse, now_utc=NOW).reason is (
        BrainReason.LOCKDOWN_VIOLATION
    )


def test_an_item_event_without_a_type_is_a_breach() -> None:
    stream = _stream({"type": "item.completed", "item": {}}, {"type": "turn.completed"})
    parse = parse_stdout(CODEX, stream)
    assert lockdown_fault(CODEX_SPEC, parse) == "tool_use:_"  # code_of sanitises "?" to "_"


def test_an_error_event_and_a_failed_turn_feed_the_failure_text() -> None:
    # O2 case2 (2026-10-24, CAPTURED): turn.failed carries ``error`` as an object with a
    # ``message`` text; a bare text is tolerated but has never been seen
    stream = _stream(
        {"type": "error", "message": "stream broke"},
        {"type": "turn.failed", "error": {"message": "the model exploded"}},
    )
    parse = parse_stdout(CODEX, stream)
    assert (parse.finals, parse.final_ok, parse.final_subtype) == (1, False, "failed")
    # both texts are kept for the anchored table: an error event and the failed turn may differ
    assert parse.failure_text == "stream broke\nthe model exploded"
    result = classify(CODEX, 1, None, "", "", parse, now_utc=NOW)
    assert (result.reason, result.detail_code) == (BrainReason.CLI_ERROR, "exit:1")


# O2 case2, 2026-10-24 (CAPTURED, verbatim after the on-router redaction): the account's stored
# token was revoked, so the production flag set streamed this and exited 1 without a model call.
CASE2_DEAD_TOKEN_STREAM: Final = (
    '{"type":"thread.started","thread_id":"01a16e1c-d79c-7dd2-b163-0c3e96530feb"}\n'
    '{"type":"item.completed","item":{"id":"item_0","type":"error","message":"Code Mode is'
    " unavailable because failed to spawn code-mode host"
    " /home/trader/.local/opt/codex-0.162.1/codex-code-mode-host: host executable was not found."
    " Code mode will fail closed; enable `features.code_mode_host` and install"
    ' `codex-code-mode-host`."}}\n'
    '{"type":"turn.started"}\n'
    '{"type":"error","message":"Reconnecting... 2/5 (workspace routing discovery unauthorized'
    ' (401))"}\n'
    '{"type":"error","message":"Reconnecting... 3/5 (workspace routing discovery unauthorized'
    ' (401))"}\n'
    '{"type":"error","message":"Reconnecting... 4/5 (workspace routing discovery unauthorized'
    ' (401))"}\n'
    '{"type":"error","message":"Reconnecting... 5/5 (workspace routing discovery unauthorized'
    ' (401))"}\n'
    '{"type":"item.completed","item":{"id":"item_1","type":"error","message":"Falling back from'
    ' WebSockets to HTTPS transport. workspace routing discovery unauthorized (401)"}}\n'
    '{"type":"error","message":"Reconnecting... 1/5 (workspace routing discovery unauthorized'
    ' (401))"}\n'
    '{"type":"error","message":"Reconnecting... 2/5 (workspace routing discovery unauthorized'
    ' (401))"}\n'
    '{"type":"error","message":"Reconnecting... 3/5 (workspace routing discovery unauthorized'
    ' (401))"}\n'
    '{"type":"error","message":"Reconnecting... 4/5 (workspace routing discovery unauthorized'
    ' (401))"}\n'
    '{"type":"error","message":"Reconnecting... 5/5 (workspace routing discovery unauthorized'
    ' (401))"}\n'
    '{"type":"error","message":"workspace routing discovery unauthorized (401)"}\n'
    '{"type":"turn.failed","error":{"message":"workspace routing discovery unauthorized (401)"}}'
)


def test_the_captured_dead_token_stream_classifies_not_signed_in() -> None:
    """The replayed case2 stream: no lockdown breach (error items are allowed), the captured
    anchored 401 text gives NOT_SIGNED_IN — a dead-token call is never retried as a CLI error."""
    parse = parse_stdout(CODEX, CASE2_DEAD_TOKEN_STREAM)
    assert parse.fault is None
    assert (parse.finals, parse.final_ok) == (1, False)
    assert parse.structured_output_json is None
    assert parse.tool_uses == ()
    assert "workspace routing discovery unauthorized (401)" in (parse.failure_text or "")
    result = classify(CODEX, 1, None, "", "", parse, now_utc=NOW)
    assert (result.reason, result.detail_code) == (
        BrainReason.NOT_SIGNED_IN,
        "codex_cli.text1",
    )
    assert result.quota_until_utc_ns is None


# O2 case2-exec-success and case3-exec-schema-unsatisfiable (2026-10-24, CAPTURED): corpus S01 and
# S02. Both streams carry this code-mode error item (an allowed item type, so no breach) before
# the one agent_message and the turn.completed usage; the parser keeps its text as the failure
# text, which the classifier does not read once the call is an answer.
CODE_MODE_ERROR: Final = (
    "Code Mode is unavailable because failed to spawn code-mode host"
    " /home/trader/.local/opt/codex-0.162.1/codex-code-mode-host: host executable was not found."
    " Code mode will fail closed; enable `features.code_mode_host` and install"
    " `codex-code-mode-host`."
)
# (file, scenario, answer, (input, cached input, output, reasoning) tokens), as captured.
CAPTURED_SUCCESS: Final = (
    ("s01-schema-valid-answer.json", "S01", '{"ok":true,"n":5840}', (10148, 0, 20, 0)),
    ("s02-schema-constrained-anyway.json", "S02", '{"ok":true,"n":0}', (9760, 0, 19, 0)),
)


def _captured_call(name: str, scenario: str) -> tuple[list[str], datetime, object]:
    """The stdout lines, clock reading and expectation of one CAPTURED codex call fixture."""
    body = json.loads((_FIXTURES / name).read_text(encoding="utf-8"))
    assert isinstance(body, dict)
    assert (body["scenario"], body["provider"], body["provenance"]) == (
        scenario,
        CODEX.value,
        "CAPTURED",
    )
    given = body["input"]
    assert isinstance(given, dict)
    assert (given["kind"], given["exit_code"], given["signal"], given["stop"]) == (
        "call",
        0,
        None,
        None,
    )
    assert given["stderr_lines"] == []
    lines = given["stdout_lines"]
    assert isinstance(lines, list)
    assert all(isinstance(line, str) for line in lines)
    now = datetime.strptime(given["now_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    return lines, now, body["expect"]


@pytest.mark.parametrize(("name", "scenario", "answer", "tokens"), CAPTURED_SUCCESS)
def test_the_captured_success_streams_replay_to_their_exact_answer_and_usage(
    name: str, scenario: str, answer: str, tokens: tuple[int, int, int, int]
) -> None:
    """S01/S02 through the real parser and classifier: every field of the parse is the one the
    source derives from the captured lines, and the call is an answer (reason None). Mutant that
    turns both cases RED: ``_codex_usage`` reading ``reasoning_tokens`` (or ``cached_tokens``)
    instead of the captured ``reasoning_output_tokens`` (``cached_input_tokens``): the captured 0
    then reads as unknown (``None``)."""
    lines, now, expect = _captured_call(name, scenario)
    assert expect == {
        "reason": None,
        "detail_code": None,
        "quota_until_utc": None,
        "output_json": answer,
    }
    input_tokens, cached_input_tokens, output_tokens, reasoning_tokens = tokens
    parse = parse_codex_stream(lines)
    assert parse == StreamParse(
        provider=CODEX,
        fault=None,
        fault_line=None,
        finals=1,
        final_ok=True,
        final_subtype="completed",
        failure_text=CODE_MODE_ERROR,
        structured_output_json=answer,
        structured_fault=None,
        init_seen=False,
        init_unreported=(),
        tools=(),
        mcp_servers=(),
        tool_uses=(),
        denied_actions=(),
        api_key_source=None,
        auth_error=None,
        cli_version=None,
        model_reported=None,
        rate_limit_status=None,
        rate_limit_resets_at_s=None,
        api_error_statuses=(),
        num_turns=None,
        usage=CallUsage(
            input_tokens=input_tokens,
            cached_input_tokens=cached_input_tokens,
            output_tokens=output_tokens,
            reasoning_tokens=reasoning_tokens,
            cost_usd_estimate=None,
        ),
    )
    stdout = "".join(f"{line}\n" for line in lines)
    assert parse_stdout(CODEX, stdout) == parse
    assert lockdown_fault(CODEX_SPEC, parse) is None
    result = classify(CODEX, 0, None, stdout, "", parse, now_utc=now)
    assert (result.reason, result.quota_until_utc_ns, result.detail_code) == (None, None, None)


# (file, scenario, exit code, signed in, method, reason), as captured (O2 case1 and case1b).
CAPTURED_STATUS: Final = (
    ("k01-status-signed-in.json", "K01", 0, True, "chatgpt", None),
    ("s11-sign-in-needed-status.json", "S11", 1, False, None, BrainReason.NOT_SIGNED_IN),
)


@pytest.mark.parametrize(
    ("name", "scenario", "exit_code", "signed_in", "method", "reason"), CAPTURED_STATUS
)
def test_the_captured_status_lines_replay_from_standard_error(
    name: str,
    scenario: str,
    exit_code: int,
    signed_in: bool,
    method: str | None,
    reason: BrainReason | None,
) -> None:
    """K01/S11 hold what ``codex login status`` wrote: the state line on standard error and an
    empty standard output, which decides nothing. Mutants that turn both cases RED: the line moved
    back to ``stdout_lines`` in the fixture, or the empty standard output parsed as a sign-in."""
    body = json.loads((_FIXTURES / name).read_text(encoding="utf-8"))
    assert isinstance(body, dict)
    assert (body["scenario"], body["provider"], body["provenance"]) == (
        scenario,
        CODEX.value,
        "CAPTURED",
    )
    given = body["input"]
    assert isinstance(given, dict)
    assert (given["kind"], given["exit_code"], given["signal"], given["stop"]) == (
        "status",
        exit_code,
        None,
        None,
    )
    assert given["stdout_lines"] == []
    lines = given["stderr_lines"]
    assert isinstance(lines, list)
    assert len(lines) == 1
    status = parse_status(CODEX, "".join(f"{line}\n" for line in lines))
    assert (status.signed_in, status.auth_method, status.reason) == (signed_in, method, reason)
    empty = parse_status(CODEX, "")
    assert (empty.signed_in, empty.reason) == (None, BrainReason.CLI_ERROR)


def test_two_finals_are_ambiguous() -> None:
    stream = _stream({"type": "turn.completed"}, {"type": "turn.completed"})
    parse = parse_stdout(CODEX, stream)
    assert parse.fault is ParseFault.TWO_FINALS
    result = classify(CODEX, 0, None, "", "", parse, now_utc=NOW)
    assert result.reason is BrainReason.AMBIGUOUS_OUTPUT


def test_no_final_event_is_no_answer() -> None:
    parse = parse_stdout(CODEX, _stream({"type": "turn.started"}))
    assert parse.fault is ParseFault.NO_FINAL
    result = classify(CODEX, 0, None, "", "", parse, now_utc=NOW)
    assert (result.reason, result.detail_code) == (BrainReason.CLI_ERROR, "stdout:NO_FINAL")


def test_empty_stdout_is_a_fault() -> None:
    parse = parse_stdout(CODEX, "  \n\n")
    assert parse.fault is ParseFault.EMPTY
    result = classify(CODEX, 0, None, "", "", parse, now_utc=NOW)
    assert (result.reason, result.detail_code) == (BrainReason.CLI_ERROR, "empty_stdout")


def test_a_non_json_line_is_a_fault() -> None:
    parse = parse_stdout(CODEX, "garbage")
    assert parse.fault is ParseFault.NOT_JSON
    result = classify(CODEX, 0, None, "", "", parse, now_utc=NOW)
    assert (result.reason, result.detail_code) == (BrainReason.CLI_ERROR, "stdout:NOT_JSON")


def test_an_answer_text_that_is_not_a_json_object_is_invalid() -> None:
    for text, detail in (("hello, not json", "not_json"), ('["an","array"]', "not_object")):
        stream = _stream(
            {"type": "item.completed", "item": {"type": "agent_message", "text": text}},
            {"type": "turn.completed"},
        )
        parse = parse_stdout(CODEX, stream)
        assert parse.structured_output_json is None
        result = classify(CODEX, 0, None, "", "", parse, now_utc=NOW)
        assert (result.reason, result.detail_code) == (BrainReason.INVALID_OUTPUT, detail), text


def test_an_uncaptured_quota_text_is_never_a_guessed_quota() -> None:
    """The plan's evidence order: a text that is in no anchored table is CLI_ERROR (B13's
    quota-string mutation stays BLOCKED until O2 captures a real codex quota text)."""
    stream = _stream({"type": "turn.failed", "error": "unknown"})
    parse = parse_stdout(CODEX, stream)
    result = classify(
        CODEX,
        1,
        None,
        "",
        "You have hit your usage limit, please retry later",
        parse,
        now_utc=NOW,
    )
    assert result.reason is BrainReason.CLI_ERROR
    assert result.quota_until_utc_ns is None


def test_the_captured_invalid_flag_rejection_is_cli_error() -> None:
    """O2 case4 (CAPTURED): exit 2, empty stdout, the clap usage error on stderr."""
    stderr = (
        "error: unexpected argument '--no-such-flag' found\n\n"
        "  tip: to pass '--no-such-flag' as a value, use '-- --no-such-flag'\n\n"
        "Usage: codex exec [OPTIONS] [PROMPT]\n"
    )
    parse = parse_stdout(CODEX, "")
    assert parse.fault is ParseFault.EMPTY
    result = classify(CODEX, 2, None, "", stderr, parse, now_utc=NOW)
    assert (result.reason, result.detail_code) == (BrainReason.CLI_ERROR, "codex_cli.text0")


def test_the_item_watch_is_what_kills_a_tool_call() -> None:
    """B13 mutation (a lockdown event ignored): the SAME stream passes without the tool item and
    breaches with it — the item-type watch is the cause of the kill."""
    clean = _stream(
        {"type": "item.completed", "item": {"type": "agent_message", "text": ANSWER}},
        {"type": "turn.completed"},
    )
    armed = _stream(
        {"type": "item.started", "item": {"type": "command_execution", "command": "ls"}},
        {"type": "item.completed", "item": {"type": "agent_message", "text": ANSWER}},
        {"type": "turn.completed"},
    )
    ok = classify(CODEX, 0, None, "", "", parse_stdout(CODEX, clean), now_utc=NOW)
    breached = classify(CODEX, 0, None, "", "", parse_stdout(CODEX, armed), now_utc=NOW)
    assert ok.reason is None
    assert breached.reason is BrainReason.LOCKDOWN_VIOLATION


def test_codex_has_no_live_stop_prompt_until_one_is_captured() -> None:
    assert CODEX_SPEC.sign_in_prompts == ()
    assert live_stop_reason(CODEX_SPEC, "Please sign in to continue") is None
