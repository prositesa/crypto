"""SYNTHETIC Kimi/Copilot messages from their pinned package serializers.

Primary static evidence: canonical .cache/integration/p8-resume-20261201/
p8-provider-bundles/shape-scratch/pinned-stream-shapes-v2.json, SHA256
3011dcac068fbfd6892ba34f769a282176d73caad3a90d7d253f9b22d5d02aac.
These are decoder controls, not signed-in captures or installed-runner evidence.
"""

import json
from collections.abc import Callable, Iterable, Mapping

import pytest

from trader_domain.brain_cli import (
    ParseFault,
    StreamParse,
    lockdown_fault,
    parse_copilot_stream,
    parse_kimi_stream,
)
from trader_domain.brain_specs import COPILOT_SPEC, KIMI_SPEC
from trader_domain.brain_wire import MAX_OUTPUT_JSON_BYTES


def _lines(*events: Mapping[str, object]) -> list[str]:
    return [json.dumps(dict(event)) for event in events]


def _kimi(*middle: Mapping[str, object]) -> list[str]:
    return _lines(
        {"role": "meta", "type": "system.version", "version": "2.1.1"},
        *middle,
        {"role": "meta", "type": "session.resume_hint", "session_id": "synthetic-session"},
    )


def _message(text: str = '{"expected":true}') -> dict[str, object]:
    return {"type": "assistant.message", "data": {"content": text, "messageId": "synthetic"}}


def _result(exit_code: object = 0) -> dict[str, object]:
    return {
        "type": "result",
        "sessionId": "synthetic-session",
        "exitCode": exit_code,
        "usage": {
            "premiumRequests": 23,
            "codeChanges": {
                "linesAdded": 0,
                "linesRemoved": 0,
                "filesModified": 0,
            },
        },
    }


def test_kimi_preserves_one_original_text_for_core_extract() -> None:
    text = '```json\n{"expected":true}\n```'
    parsed = parse_kimi_stream(_kimi({"role": "assistant", "content": text}))
    assert parsed.fault is None
    assert (parsed.finals, parsed.final_ok, parsed.cli_version) == (1, True, "2.1.1")
    assert parsed.structured_output_json == text
    assert parsed.model_reported is None
    assert parsed.usage.input_tokens is None
    assert parsed.usage.cost_usd_estimate is None
    assert lockdown_fault(KIMI_SPEC, parsed) is None


def test_kimi_incomplete_stream_has_no_terminal_result() -> None:
    parsed = parse_kimi_stream(_lines({"role": "assistant", "content": '{"expected":true}'}))
    assert parsed.fault is ParseFault.NO_FINAL
    assert not parsed.final_ok


def test_kimi_resume_hint_requires_initial_version_metadata() -> None:
    parsed = parse_kimi_stream(
        _lines(
            {"role": "assistant", "content": '{"expected":true}'},
            {"role": "meta", "type": "session.resume_hint", "session_id": "synthetic-session"},
        )
    )
    assert parsed.fault is ParseFault.BAD_EVENT


@pytest.mark.parametrize("tool", ["Bash", "Read", "Agent", "future_tool"])
def test_kimi_any_called_tool_is_a_lockdown_breach(tool: str) -> None:
    parsed = parse_kimi_stream(
        _kimi(
            {
                "role": "assistant",
                "content": '{"expected":true}',
                "tool_calls": [{"type": "function", "id": "synthetic", "function": {"name": tool}}],
            }
        )
    )
    assert lockdown_fault(KIMI_SPEC, parsed) == f"tool_use:{tool}"


def test_kimi_tool_results_and_unreadable_tool_calls_still_breach() -> None:
    result = parse_kimi_stream(_kimi({"role": "tool", "tool_call_id": "synthetic"}))
    assert lockdown_fault(KIMI_SPEC, result) == "tool_use:tool_result"
    malformed = parse_kimi_stream(_kimi({"role": "assistant", "tool_calls": None}))
    assert lockdown_fault(KIMI_SPEC, malformed) is not None


def test_kimi_hook_or_additional_assistant_text_is_ambiguous() -> None:
    parsed = parse_kimi_stream(
        _kimi(
            {"role": "assistant", "content": "synthetic hook output"},
            {"role": "assistant", "content": '{"expected":true}'},
        )
    )
    assert parsed.fault is ParseFault.TWO_FINALS


def test_kimi_retry_error_does_not_invent_a_quota_or_sign_in_fact() -> None:
    parsed = parse_kimi_stream(
        _kimi(
            {
                "role": "meta",
                "type": "turn.step.retrying",
                "status_code": 429,
                "error_message": "unobserved usage text",
            }
        )
    )
    assert parsed.fault is ParseFault.BAD_EVENT
    assert parsed.rate_limit_status is parsed.auth_error is None


def test_copilot_reads_completed_message_then_explicit_success_result() -> None:
    parsed = parse_copilot_stream(
        _lines(
            {"type": "session.start", "data": {}},
            {"type": "user.message", "data": {"content": "echoed user text is not the answer"}},
            {"type": "assistant.turn_start", "data": {}},
            {"type": "assistant.message_start", "data": {}},
            {"type": "assistant.message_delta", "data": {"deltaContent": "discarded"}},
            _message(),
            {"type": "assistant.turn_end", "data": {}},
            _result(),
        )
    )
    assert parsed.fault is None
    assert (parsed.finals, parsed.final_ok) == (1, True)
    assert parsed.structured_output_json == '{"expected":true}'
    assert parsed.model_reported is None
    assert parsed.usage.input_tokens is None
    assert parsed.usage.cost_usd_estimate is None
    assert lockdown_fault(COPILOT_SPEC, parsed) is None


@pytest.mark.parametrize("exit_code", [1, 2])
def test_copilot_failing_terminal_result_never_becomes_an_answer(exit_code: int) -> None:
    parsed = parse_copilot_stream(_lines(_message(), _result(exit_code)))
    assert not parsed.final_ok
    assert parsed.final_subtype == "failed"


@pytest.mark.parametrize("exit_code", [True, "0", None])
def test_copilot_terminal_exit_code_is_an_original_integer(exit_code: object) -> None:
    parsed = parse_copilot_stream(_lines(_message(), _result(exit_code)))
    assert parsed.fault is ParseFault.BAD_EVENT


def test_copilot_blocked_outcome_and_missing_final_refuse() -> None:
    blocked = {**_result(), "outcome": "blocked"}
    assert not parse_copilot_stream(_lines(_message(), blocked)).final_ok
    assert parse_copilot_stream(_lines(_message())).fault is ParseFault.NO_FINAL


@pytest.mark.parametrize(
    "event_type", ["tool.execution_start", "tool.execution_complete", "tool.new"]
)
def test_copilot_all_tool_events_are_lockdown(event_type: str) -> None:
    parsed = parse_copilot_stream(_lines({"type": event_type, "data": {}}, _message(), _result()))
    assert lockdown_fault(COPILOT_SPEC, parsed) is not None


def test_copilot_assistant_tool_requests_and_code_changes_are_lockdown() -> None:
    message = {
        "type": "assistant.message",
        "data": {
            "content": '{"expected":true}',
            "toolRequests": [{"name": "shell"}],
        },
    }
    assert lockdown_fault(COPILOT_SPEC, parse_copilot_stream(_lines(message, _result()))) == (
        "tool_use:shell"
    )
    result = {**_result(), "usage": {"codeChanges": {"filesModified": 1}}}
    assert lockdown_fault(COPILOT_SPEC, parse_copilot_stream(_lines(_message(), result))) == (
        "tool_use:code_changes"
    )


def test_copilot_unknown_event_and_error_text_refuse_without_guessed_classification() -> None:
    for event in (
        {"type": "future.event"},
        {
            "type": "session.error",
            "data": {
                "message": "unobserved quota text",
            },
        },
    ):
        parsed = parse_copilot_stream(_lines(event, _message(), _result()))
        assert parsed.fault is ParseFault.BAD_EVENT
        assert parsed.rate_limit_status is parsed.auth_error is None


@pytest.mark.parametrize("parser", [parse_kimi_stream, parse_copilot_stream])
def test_prepared_decoders_refuse_empty_duplicate_keys_and_surrogates(
    parser: Callable[[Iterable[str]], StreamParse],
) -> None:
    assert parser([]).fault is ParseFault.EMPTY
    assert parser(['{"role":"assistant","role":"assistant"}']).fault is ParseFault.NOT_JSON
    if parser is parse_kimi_stream:
        lines = _kimi({"role": "assistant", "content": "\ud800"})
    else:
        lines = _lines(_message("\ud800"), _result())
    assert parser(lines).fault is ParseFault.BAD_EVENT


def test_copilot_multiple_answers_or_terminal_events_are_ambiguous() -> None:
    assert parse_copilot_stream(_lines(_message(), _message(), _result())).fault is (
        ParseFault.TWO_FINALS
    )
    assert parse_copilot_stream(_lines(_message(), _result(), _result())).fault is (
        ParseFault.TWO_FINALS
    )


def test_prepared_decoder_reports_late_tools_after_an_earlier_parse_fault() -> None:
    parsed = parse_copilot_stream(
        [
            "not-json",
            *_lines({"type": "tool.execution_start", "data": {"toolName": "shell"}}),
        ]
    )
    assert parsed.fault is ParseFault.NOT_JSON
    assert lockdown_fault(COPILOT_SPEC, parsed) == "tool_use:shell"


def test_prepared_extract_text_is_bounded_before_core_validation() -> None:
    parsed = parse_copilot_stream(_lines(_message("x" * (MAX_OUTPUT_JSON_BYTES + 1)), _result()))
    assert parsed.structured_output_json is None
    assert parsed.structured_fault == "too_large"


def test_tool_evidence_survives_success_and_unknown_messages() -> None:
    kimi = parse_kimi_stream(
        [
            *_kimi({"role": "assistant", "content": '{"expected":true}'}),
            *_lines({"role": "unknown"}, {"role": "tool", "tool_call_id": "synthetic"}),
        ]
    )
    assert kimi.fault is ParseFault.BAD_EVENT
    assert lockdown_fault(KIMI_SPEC, kimi) == "tool_use:tool_result"
    copilot = parse_copilot_stream(
        _lines(
            _message(),
            _result(),
            {"type": "future.event"},
            {"type": "assistant.message", "data": {"toolRequests": {"name": "shell"}}},
        )
    )
    assert copilot.fault is ParseFault.BAD_EVENT
    assert lockdown_fault(COPILOT_SPEC, copilot) is not None


def test_empty_tool_lists_are_not_called_tools() -> None:
    kimi = parse_kimi_stream(
        _kimi(
            {
                "role": "assistant",
                "content": '{"expected":true}',
                "tool_calls": [],
            }
        )
    )
    copilot = parse_copilot_stream(
        _lines(
            {
                "type": "assistant.message",
                "data": {"content": '{"expected":true}', "toolRequests": []},
            },
            _result(),
        )
    )
    assert lockdown_fault(KIMI_SPEC, kimi) is None
    assert lockdown_fault(COPILOT_SPEC, copilot) is None


@pytest.mark.parametrize("changes", [None, {"filesModified": True}, {"linesAdded": -1}])
def test_copilot_malformed_code_change_metadata_is_not_a_clean_result(changes: object) -> None:
    result = {**_result(), "usage": {"codeChanges": changes}}
    assert parse_copilot_stream(_lines(_message(), result)).fault is ParseFault.BAD_EVENT
