"""The codex_cli stream and status parsers (brain plan wave 2.1, task B13, Codex slice).

No codex CALL is captured end to end: O2 cases 2/3 (a success call and an unsatisfiable schema)
are BLOCKED on router writes, so every stream here is SYNTHETIC, built from the item model the O2
kit documents (only agent_message, reasoning and error items may appear; anything else is a tool
action) and fails closed by construction. The two CAPTURED behaviors of 2026-10-15 are replayed
from their transcripts: the case4 invalid-flag rejection and the case1 signed-in status line.
"""

import json
from datetime import UTC, datetime
from typing import Final

import pytest

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import (
    ParseFault,
    classify,
    live_stop_reason,
    lockdown_fault,
    parse_codex_stream,
    parse_stdout,
)
from trader_domain.brain_specs import CODEX_SPEC
from trader_domain.brain_wire import BrainReason

CODEX: Final = ProviderId.CODEX_CLI
NOW: Final = datetime(2026, 10, 24, tzinfo=UTC)
ANSWER: Final = '{"ok":true,"n":4821}'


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
    stream = _stream(
        {"type": "error", "message": "stream broke"},
        {"type": "turn.failed", "error": "the model exploded"},
    )
    parse = parse_stdout(CODEX, stream)
    assert (parse.finals, parse.final_ok, parse.final_subtype) == (1, False, "failed")
    # both texts are kept for the anchored table: an error event and the failed turn may differ
    assert parse.failure_text == "stream broke\nthe model exploded"
    result = classify(CODEX, 1, None, "", "", parse, now_utc=NOW)
    assert (result.reason, result.detail_code) == (BrainReason.CLI_ERROR, "exit:1")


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


def test_codex_has_no_live_stop_prompt_until_one_is_captured() -> None:
    assert CODEX_SPEC.sign_in_prompts == ()
    assert live_stop_reason(CODEX_SPEC, "Please sign in to continue") is None
