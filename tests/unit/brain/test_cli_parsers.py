"""CLI output parsers, the call classifier, status, reset times and sign-in screens (task B5).

The CAPTURED fixtures (``tests/fixtures/brain``) are read field by field here; the hand-made
inputs pin the rules the plan states: structured fields before anchored texts before the exit
code, unknown is CLI_ERROR (never a guessed QUOTA or sign-in), an answer only from
``structured_output`` with exit 0 and ``is_error`` false (mutations M01 to M04), only the claude.ai
sign-in (M27), a throttle is not a QUOTA (M31), a sign-in URL only on an allowed host (M61), a
password prompt always seen (M68), reset times read in UTC across midnight. An init event that
does not report its tools and MCP servers as lists is an unproven lockdown, so a breach (the B5
contract audit, CA-B5-01 and B5-F1); the caps and bounds are pinned at their exact edge.
"""

import ast
import dataclasses
import json
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import Final

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.brain.cli_fixtures import FIXTURES, Fixture, load
from trader_domain.brain_catalog import ProviderId, VendorPlan
from trader_domain.brain_cli import (
    ACCEPTED_AUTH_METHODS,
    MAX_STDOUT_CHARS,
    QUOTA_BACKOFF_MAX_S,
    REFUSED_AUTH_METHODS,
    Classification,
    ParseFault,
    RunnerStop,
    StreamParse,
    UrlRefusal,
    check_login_url,
    classify,
    code_of,
    extract_login,
    live_stop_reason,
    lockdown_fault,
    parse_agy_envelope,
    parse_claude_auth_status,
    parse_claude_stream,
    parse_reset,
    parse_status,
    parse_stdout,
    quota_backoff_s,
    strip_terminal,
    version_of,
    version_reason,
)
from trader_domain.brain_specs import AGY_SPEC, CLAUDE_SPEC, LoginKind
from trader_domain.brain_wire import MAX_OUTPUT_JSON_BYTES, BrainReason

NOW: Final = datetime(2026, 10, 15, 19, 0, tzinfo=UTC)
CLAUDE: Final = ProviderId.CLAUDE_CLI
AGY: Final = ProviderId.AGY_CLI
DOT: Final = "·"
INIT: Final[dict[str, object]] = {
    "type": "system",
    "subtype": "init",
    "tools": ["StructuredOutput"],
    "mcp_servers": [],
    "model": "claude-sonnet-5-5",
    "apiKeySource": "none",
    "claude_code_version": "2.1.292",
}
RESULT: Final[dict[str, object]] = {
    "type": "result",
    "subtype": "success",
    "is_error": False,
    "num_turns": 2,
    "result": '{"side":"HOLD"}',
    "structured_output": {"side": "HOLD"},
}


def _fixture(provider: str, name: str) -> Fixture:
    return load(FIXTURES / provider / f"{name}.json")


def _lines(*events: Mapping[str, object]) -> list[str]:
    return [json.dumps(event) for event in events]


def _claude(*events: Mapping[str, object]) -> StreamParse:
    return parse_claude_stream(_lines(*events))


def _result(**changes: object) -> dict[str, object]:
    return {**RESULT, **changes}


def _classify(
    parse: StreamParse,
    exit_code: int | None = 0,
    signal: int | None = None,
    stderr: str = "",
    stop: RunnerStop | None = None,
    now: datetime = NOW,
    stdout: str = "",
) -> Classification:
    return classify(
        parse.provider, exit_code, signal, stdout, stderr, parse, now_utc=now, stop=stop
    )


def _reason(
    parse: StreamParse,
    exit_code: int | None = 0,
    stderr: str = "",
) -> BrainReason | None:
    return _classify(parse, exit_code=exit_code, stderr=stderr).reason


# --- Claude stream-json: the CAPTURED streams -----------------------------------------------------


def test_the_captured_claude_answer_is_read_field_by_field() -> None:
    parse = parse_stdout(CLAUDE, _fixture("claude_cli", "s01-schema-valid").stdout)
    assert parse.fault is None
    assert (parse.finals, parse.final_ok, parse.final_subtype) == (1, True, "success")
    assert parse.init_seen
    assert parse.tools == ("StructuredOutput",)
    assert parse.mcp_servers == ()
    assert parse.tool_uses == ("StructuredOutput",)
    assert parse.api_key_source == "none"
    assert parse.cli_version == "2.1.292"
    assert parse.model_reported == "claude-sonnet-5-5"
    assert parse.structured_output_json == '{"side":"HOLD","confidence":0.5}'
    assert parse.failure_text is None
    assert parse.auth_error is None
    assert (parse.rate_limit_status, parse.rate_limit_resets_at_s) == (
        "allowed_warning",
        1792652400,
    )
    assert parse.num_turns == 2
    usage = parse.usage
    assert (usage.input_tokens, usage.cached_input_tokens) == (2 + 1141 + 0, 0)
    assert (usage.output_tokens, usage.reasoning_tokens) == (79, 0)
    assert usage.cost_usd_estimate is None  # the capture's cost figure is redacted


def test_the_captured_unsatisfiable_schema_ends_as_error_max_turns() -> None:
    parse = parse_stdout(CLAUDE, _fixture("claude_cli", "s02-schema-unsatisfiable").stdout)
    assert (parse.final_ok, parse.final_subtype) == (False, "error_max_turns")
    assert parse.structured_output_json is None
    assert parse.failure_text == "Reached maximum number of turns (2)"
    assert parse.usage.input_tokens == 4 + 1283 + 1091
    assert parse.usage.cached_input_tokens == 1091
    assert parse.usage.reasoning_tokens == 87
    assert parse.tool_uses == ("StructuredOutput", "StructuredOutput")


def test_the_captured_signed_out_call_says_success_but_is_an_error() -> None:
    """O2 claude s10: subtype "success" with is_error true; the parser keys on is_error."""
    parse = parse_stdout(CLAUDE, _fixture("claude_cli", "s10-signed-out-call").stdout)
    assert parse.final_subtype == "success"
    assert not parse.final_ok
    assert parse.auth_error == "authentication_failed"
    assert parse.failure_text == f"Not logged in {DOT} Please run /login"
    assert parse.model_reported == "claude-sonnet-5-5"
    assert _reason(parse, exit_code=1) is BrainReason.NOT_SIGNED_IN


# --- strict JSON ----------------------------------------------------------------------------------


_FINAL_HEAD: Final = '{"type":"result","subtype":"success","is_error":false,'


def test_a_fraction_stays_decimal_text_and_is_never_a_float() -> None:
    line = _FINAL_HEAD + '"structured_output":{"p":0.50,"q":1,"x":1E+2,"y":-0.0}}'
    parse = parse_claude_stream([json.dumps(INIT), line])
    assert parse.structured_output_json == '{"p":0.50,"q":1,"x":1E+2,"y":-0.0}'


def test_text_outside_ascii_is_escaped_in_the_answer() -> None:
    parse = _claude(INIT, _result(structured_output={"thesis": "ذهب → up"}))
    text = parse.structured_output_json
    assert text is not None
    assert text.isascii()
    assert json.loads(text) == {"thesis": "ذهب → up"}


@pytest.mark.parametrize(
    ("line", "fault"),
    [
        ('{"type":"result","x":NaN}', ParseFault.NOT_JSON),
        ('{"type":"result","x":Infinity}', ParseFault.NOT_JSON),
        ('{"type":"result","type":"system"}', ParseFault.NOT_JSON),
        ('﻿{"type":"result"}', ParseFault.NOT_JSON),
        ('{"type":"result"} {"type":"result"}', ParseFault.NOT_JSON),
        ('{"type":"result"', ParseFault.NOT_JSON),
        ("[1, 2]", ParseFault.NOT_OBJECT),
        ('"text"', ParseFault.NOT_OBJECT),
        ('{"subtype":"init"}', ParseFault.BAD_EVENT),
        ('{"type":7}', ParseFault.BAD_EVENT),
        ("[" * 40 + "]" * 40, ParseFault.TOO_DEEP),
        ("[" * 10_000, ParseFault.TOO_DEEP),
    ],
)
def test_a_line_that_is_not_one_strict_event_is_a_fault(line: str, fault: ParseFault) -> None:
    parse = parse_claude_stream([json.dumps(INIT), line, json.dumps(RESULT)])
    assert parse.fault is fault
    assert parse.fault_line == 2
    assert parse.structured_output_json is None


def test_the_nesting_cap_is_exactly_32_levels() -> None:
    """32 levels are read (and refused only as not an object); 33 are refused before parsing."""
    deep = parse_claude_stream([json.dumps(INIT), "[" * 33 + "]" * 33, json.dumps(RESULT)])
    assert (deep.fault, deep.fault_line) == (ParseFault.TOO_DEEP, 2)
    at_cap = parse_claude_stream([json.dumps(INIT), "[" * 32 + "]" * 32, json.dumps(RESULT)])
    assert (at_cap.fault, at_cap.fault_line) == (ParseFault.NOT_OBJECT, 2)
    nested: object = {"side": "HOLD"}
    for _ in range(30):
        nested = {"n": nested}
    # the result event (1 level) holding a structured_output of 31 levels: 32 levels, read.
    read = _claude(INIT, _result(structured_output=nested))
    assert read.fault is None
    assert read.structured_output_json is not None
    too_deep = _claude(INIT, _result(structured_output={"n": nested}))
    assert too_deep.fault is ParseFault.TOO_DEEP
    assert too_deep.structured_output_json is None


def test_the_answer_cap_is_exact() -> None:
    def answer(size: int) -> StreamParse:
        pad = size - len('{"t":""}')
        return _claude(INIT, _result(structured_output={"t": "x" * pad}))

    at_cap = answer(MAX_OUTPUT_JSON_BYTES)
    assert at_cap.structured_fault is None
    assert at_cap.structured_output_json is not None
    assert len(at_cap.structured_output_json) == MAX_OUTPUT_JSON_BYTES
    assert _classify(at_cap) == (None, None, None)
    over = answer(MAX_OUTPUT_JSON_BYTES + 1)
    assert (over.structured_fault, over.structured_output_json) == ("too_large", None)
    assert _classify(over) == (BrainReason.OUTPUT_TOO_LARGE, None, "answer")


def test_a_token_count_above_int64_is_unknown() -> None:
    top = 2**63 - 1
    kept = _claude(INIT, _result(usage={"input_tokens": top, "output_tokens": top}))
    assert (kept.usage.input_tokens, kept.usage.output_tokens) == (top, top)
    over = _claude(INIT, _result(usage={"input_tokens": top + 1, "output_tokens": top + 1}))
    assert (over.usage.input_tokens, over.usage.output_tokens) == (None, None)
    summed = _claude(INIT, _result(usage={"input_tokens": top, "cache_creation_input_tokens": 5}))
    assert summed.usage.input_tokens == top


def test_empty_blank_and_resultless_streams() -> None:
    assert parse_claude_stream([]).fault is ParseFault.EMPTY
    assert parse_claude_stream(["", "   ", "\t"]).fault is ParseFault.EMPTY
    assert parse_claude_stream(["", json.dumps(INIT), ""]).fault is ParseFault.NO_FINAL
    both = _claude(INIT, RESULT, RESULT)
    assert both.fault is ParseFault.TWO_FINALS
    assert both.fault_line == 3


def test_unknown_event_types_are_skipped() -> None:
    parse = _claude({"type": "brand_new_event", "x": 1}, INIT, RESULT)
    assert parse.fault is None
    assert parse.structured_output_json == '{"side":"HOLD"}'


def test_a_structured_output_that_is_not_an_object_or_too_large() -> None:
    listed = _claude(INIT, _result(structured_output=["HOLD"]))
    assert (listed.structured_output_json, listed.structured_fault) == (None, "not_object")
    assert _classify(listed) == (BrainReason.INVALID_OUTPUT, None, "not_object")
    big = _claude(INIT, _result(structured_output={"t": "x" * MAX_OUTPUT_JSON_BYTES}))
    assert big.structured_fault == "too_large"
    assert _classify(big) == (BrainReason.OUTPUT_TOO_LARGE, None, "answer")


def test_a_stream_over_the_stdout_cap_is_too_large() -> None:
    lines = [json.dumps(INIT), "x" * MAX_STDOUT_CHARS, json.dumps(RESULT)]
    parse = parse_claude_stream(lines)
    assert parse.fault is ParseFault.TOO_LARGE
    assert _classify(parse) == (BrainReason.OUTPUT_TOO_LARGE, None, "stdout")


def test_a_numeric_cost_is_a_decimal_and_an_odd_one_is_unknown() -> None:
    line = (
        _FINAL_HEAD + '"structured_output":{},"total_cost_usd":0.005358,"usage":{"input_tokens":5}}'
    )
    priced = parse_claude_stream([json.dumps(INIT), line])
    assert priced.usage.cost_usd_estimate == Decimal("0.005358")
    assert priced.usage.input_tokens == 5
    for odd in (-1, True, "0.1", None):
        parse = _claude(INIT, _result(total_cost_usd=odd))
        assert parse.usage.cost_usd_estimate is None
    negative_tokens = _claude(INIT, _result(usage={"input_tokens": -3, "output_tokens": True}))
    assert (negative_tokens.usage.input_tokens, negative_tokens.usage.output_tokens) == (None, None)


# --- the lockdown ---------------------------------------------------------------------------------


def test_a_tool_an_mcp_server_or_a_tool_call_breaks_the_lockdown() -> None:
    tool = _claude({**INIT, "tools": ["StructuredOutput", "Bash"]}, RESULT)
    assert lockdown_fault(CLAUDE_SPEC, tool) == "init_tool:Bash"
    server = _claude({**INIT, "mcp_servers": [{"name": "files", "status": "connected"}]}, RESULT)
    assert lockdown_fault(CLAUDE_SPEC, server) == "mcp_server:files"
    called = _claude(
        INIT,
        {
            "type": "assistant",
            "message": {"content": [{"type": "server_tool_use", "name": "web_search"}]},
        },
        RESULT,
    )
    assert lockdown_fault(CLAUDE_SPEC, called) == "tool_use:web_search"
    for parse in (tool, server, called):
        found = _classify(parse, stop=RunnerStop.CANCELLED)
        assert found.reason is BrainReason.LOCKDOWN_VIOLATION


def test_a_nameless_mcp_server_breaks_the_lockdown() -> None:
    for entry in ({"status": "connected"}, {"name": 7}, 7, None):
        parse = _claude({**INIT, "mcp_servers": [entry]}, RESULT)
        assert parse.mcp_servers == ("?",)
        assert lockdown_fault(CLAUDE_SPEC, parse) == "mcp_server:_"
        assert _classify(parse) == (BrainReason.LOCKDOWN_VIOLATION, None, "mcp_server:_")


def _without(*keys: str) -> dict[str, object]:
    return {key: value for key, value in INIT.items() if key not in keys}


@pytest.mark.parametrize(
    ("init", "detail"),
    [
        (_without("tools"), "init_unreported:tools"),
        ({**INIT, "tools": {"Bash": {}, "WebFetch": {}}}, "init_unreported:tools"),
        ({**INIT, "tools": "Bash"}, "init_unreported:tools"),
        ({**INIT, "tools": None}, "init_unreported:tools"),
        (_without("mcp_servers"), "init_unreported:mcp_servers"),
        ({**INIT, "mcp_servers": {"evil": {"status": "connected"}}}, "init_unreported:mcp_servers"),
        ({**INIT, "mcp_servers": "files"}, "init_unreported:mcp_servers"),
        (_without("tools", "mcp_servers"), "init_unreported:tools"),
    ],
)
def test_an_init_event_that_does_not_report_its_tools_as_lists_breaks_the_lockdown(
    init: dict[str, object], detail: str
) -> None:
    """Brain plan 5.2: init must REPORT tools == [] and mcp_servers == []; a missing field or one
    of another type is an unproven lockdown, never an empty list (UNKNOWN is never PASS)."""
    parse = _claude(init, RESULT)
    assert parse.init_seen
    assert parse.structured_output_json == '{"side":"HOLD"}'
    assert lockdown_fault(CLAUDE_SPEC, parse) == detail
    assert _classify(parse) == (BrainReason.LOCKDOWN_VIOLATION, None, detail)
    for twice in (_claude(INIT, init, RESULT), _claude(init, INIT, RESULT)):
        assert _classify(twice) == (BrainReason.LOCKDOWN_VIOLATION, None, detail)


def _pop(key: str) -> Callable[[dict[str, object]], object]:
    return lambda event: event.pop(key)


def _put(key: str, value: object) -> Callable[[dict[str, object]], object]:
    return lambda event: event.__setitem__(key, value)


@pytest.mark.parametrize(
    "edit",
    [
        _pop("tools"),
        _put("tools", {"Bash": {}, "WebFetch": {}}),
        _put("tools", "Bash"),
        _put("mcp_servers", {"evil": {"status": "connected"}}),
        _pop("mcp_servers"),
    ],
    ids=["tools-absent", "tools-object", "tools-text", "mcp-object", "mcp-absent"],
)
def test_the_captured_answer_with_an_unreported_init_field_is_never_an_answer(
    edit: Callable[[dict[str, object]], object],
) -> None:
    """The contract audit's probes on the CAPTURED S01 stream (findings CA-B5-01 and B5-F1)."""
    lines = []
    for line in _fixture("claude_cli", "s01-schema-valid").stdout.splitlines():
        event = json.loads(line)
        if event.get("type") == "system" and event.get("subtype") == "init":
            edit(event)
            lines.append(json.dumps(event))
        else:
            lines.append(line)
    parse = parse_claude_stream(lines)
    assert parse.structured_output_json is not None
    text = "".join(f"{line}\n" for line in lines)
    found = classify(CLAUDE, 0, None, text, "", parse, now_utc=NOW)
    assert found.reason is BrainReason.LOCKDOWN_VIOLATION
    assert (found.detail_code or "").startswith("init_unreported:")


def test_the_structured_output_tool_alone_is_the_clean_lockdown() -> None:
    clean = _claude(INIT, RESULT)
    assert clean.init_unreported == ()
    assert lockdown_fault(CLAUDE_SPEC, clean) is None
    agy = parse_agy_envelope('{"status":"SUCCESS"}')
    assert (agy.init_seen, agy.init_unreported) == (False, ())
    assert lockdown_fault(AGY_SPEC, agy) is None


def test_without_the_init_event_a_claude_answer_does_not_count() -> None:
    assert _classify(_claude(RESULT)) == (BrainReason.CLI_ERROR, None, "no_init")


# --- the classifier -------------------------------------------------------------------------------


def test_a_clean_answer_has_no_reason() -> None:
    assert _classify(_claude(INIT, RESULT)) == (None, None, None)


def test_an_answer_never_counts_with_a_failing_exit_a_signal_or_a_stop() -> None:
    parse = _claude(INIT, RESULT)
    assert _classify(parse, exit_code=1) == (BrainReason.CLI_ERROR, None, "exit_with_answer")
    assert _classify(parse, exit_code=None) == (BrainReason.CLI_ERROR, None, "exit_with_answer")
    killed = _classify(parse, exit_code=None, signal=15)
    assert killed == (BrainReason.CLI_ERROR, None, "exit_with_answer")
    stopped = _classify(parse, exit_code=None, signal=15, stop=RunnerStop.TIMEOUT)
    assert stopped == (BrainReason.TIMEOUT, None, "runner:TIMEOUT")


def test_a_fault_after_the_result_is_never_an_answer() -> None:
    """Garbage or a cap breach AFTER a clean result event: the output is not one clean stream."""
    garbage = parse_claude_stream([*_lines(INIT, RESULT), "{not json"])
    assert (garbage.fault, garbage.fault_line) == (ParseFault.NOT_JSON, 3)
    assert garbage.structured_output_json is not None
    assert _classify(garbage) == (BrainReason.CLI_ERROR, None, "stdout:NOT_JSON")
    event = parse_claude_stream([*_lines(INIT, RESULT), '{"subtype":"x"}'])
    assert _classify(event) == (BrainReason.CLI_ERROR, None, "stdout:BAD_EVENT")
    capped = parse_claude_stream([*_lines(INIT, RESULT), "x" * MAX_STDOUT_CHARS])
    assert capped.fault is ParseFault.TOO_LARGE
    assert capped.structured_output_json is not None
    assert _classify(capped) == (BrainReason.OUTPUT_TOO_LARGE, None, "stdout")


@pytest.mark.parametrize("subtype", ["error_during_execution", "error_max_budget_usd", "", None])
def test_a_result_that_is_not_a_success_is_never_an_answer(subtype: str | None) -> None:
    """``is_error`` false is not enough: the subtype must be "success" as well."""
    parse = _claude(INIT, _result(subtype=subtype))
    assert parse.structured_output_json == '{"side":"HOLD"}'
    assert not parse.final_ok
    assert _classify(parse) == (BrainReason.CLI_ERROR, None, "failure_result")


def test_an_answer_after_the_runners_deadline_or_sign_in_stop_never_counts() -> None:
    """A clean answer with exit 0: the runner ended the call, so its stop decides."""
    parse = _claude(INIT, RESULT)
    assert _classify(parse, stop=RunnerStop.TIMEOUT) == (
        BrainReason.TIMEOUT,
        None,
        "runner:TIMEOUT",
    )
    assert _classify(parse, stop=RunnerStop.SIGN_IN_PROMPT) == (
        BrainReason.NOT_SIGNED_IN,
        None,
        "runner:SIGN_IN_PROMPT",
    )
    for stop in RunnerStop:
        assert _classify(parse, stop=stop).reason is not None, stop


@pytest.mark.parametrize(
    "error",
    ["rate_limit", "billing_error", "server_error", "invalid_request", "unknown", "x"],
)
def test_another_assistant_error_is_never_a_guessed_sign_in(error: str) -> None:
    """Only "authentication_failed" (O2 claude s10) is NOT_SIGNED_IN; another error is not."""
    event = {"type": "assistant", "error": error, "message": {"content": []}}
    failed = _result(is_error=True, structured_output=None, result="API Error: 429")
    parse = _claude(INIT, event, failed)
    assert parse.auth_error == error
    assert _classify(parse, exit_code=1) == (BrainReason.CLI_ERROR, None, "exit:1")
    assert _classify(_claude(INIT, event, RESULT)) == (None, None, None)


def test_is_error_true_is_never_an_answer() -> None:
    """Mutation M02: the result says is_error true; subtype success and an object do not help."""
    parse = _claude(INIT, _result(is_error=True))
    assert _classify(parse) == (BrainReason.CLI_ERROR, None, "failure_result")
    missing = _claude(INIT, {k: v for k, v in RESULT.items() if k != "is_error"})
    assert _reason(missing) is BrainReason.CLI_ERROR


def test_the_answer_is_never_read_from_the_result_text() -> None:
    """Mutation M04: no structured_output, the JSON only in the result text: INVALID."""
    parse = _claude(INIT, {k: v for k, v in RESULT.items() if k != "structured_output"})
    assert parse.structured_output_json is None
    assert _classify(parse) == (BrainReason.INVALID_OUTPUT, None, "no_structured_output")
    agy = parse_agy_envelope('{"status":"SUCCESS","response":"{\\"n\\":7}"}')
    assert agy.structured_output_json is None
    assert _reason(agy) is BrainReason.INVALID_OUTPUT


def test_an_empty_output_is_never_an_answer() -> None:
    """Mutation M03: nothing on stdout and exit 0 is CLI_ERROR, never an answer."""
    assert _classify(parse_claude_stream([])) == (BrainReason.CLI_ERROR, None, "empty_stdout")
    assert _classify(parse_agy_envelope("  \n")) == (BrainReason.CLI_ERROR, None, "empty_stdout")


def test_who_answered_comes_before_the_answer() -> None:
    keyed = _claude({**INIT, "apiKeySource": "ANTHROPIC_API_KEY"}, RESULT)
    assert _classify(keyed) == (
        BrainReason.AUTH_METHOD_REFUSED,
        None,
        "api_key_source:ANTHROPIC_API_KEY",
    )
    newer = _claude({**INIT, "claude_code_version": "2.1.300"}, RESULT)
    assert _classify(newer) == (BrainReason.VERSION_MISMATCH, None, "version:2.1.300")
    signed_out = _claude(INIT, {"type": "assistant", "error": "authentication_failed"}, RESULT)
    assert _reason(signed_out) is BrainReason.NOT_SIGNED_IN


def test_runner_stops() -> None:
    parse = _claude(INIT)
    expected = {
        RunnerStop.CANCELLED: BrainReason.CANCELLED,
        RunnerStop.RSS_LIMIT: BrainReason.RESOURCE_LIMIT,
        RunnerStop.OUTPUT_LIMIT: BrainReason.OUTPUT_TOO_LARGE,
        RunnerStop.SPAWN_ERROR: BrainReason.SPAWN_FAILED,
        RunnerStop.TIMEOUT: BrainReason.TIMEOUT,
        RunnerStop.SIGN_IN_PROMPT: BrainReason.NOT_SIGNED_IN,
    }
    assert set(expected) == set(RunnerStop)
    for stop, reason in expected.items():
        found = _classify(parse, exit_code=None, signal=15, stop=stop)
        assert found == (reason, None, f"runner:{stop.value}")


def test_a_deadline_stop_with_a_sign_in_prompt_on_stderr_is_not_signed_in() -> None:
    stderr = _fixture("agy_cli", "s10-signed-out-call").stderr
    parse = parse_agy_envelope("")
    found = _classify(parse, exit_code=None, signal=15, stderr=stderr, stop=RunnerStop.TIMEOUT)
    assert found.reason is BrainReason.NOT_SIGNED_IN


def test_a_rejected_rate_limit_is_a_quota_until_its_reset() -> None:
    reset = int((NOW + timedelta(hours=2)).timestamp())
    limit = {
        "type": "rate_limit_event",
        "rate_limit_info": {"status": "rejected", "resetsAt": reset},
    }
    failed = _result(is_error=True, result="anything", structured_output=None)
    parse = _claude(INIT, limit, failed)
    assert _classify(parse, exit_code=1) == (
        BrainReason.QUOTA_EXHAUSTED,
        reset * 1_000_000_000,
        "rate_limit:rejected",
    )
    recovered = _claude(INIT, limit, RESULT)
    assert _classify(recovered) == (None, None, None)
    assert recovered.structured_output_json == '{"side":"HOLD"}'
    for odd in (int(NOW.timestamp()) - 60, int((NOW + timedelta(days=9)).timestamp())):
        stale = _claude(
            INIT,
            {
                "type": "rate_limit_event",
                "rate_limit_info": {"status": "rejected", "resetsAt": odd},
            },
            failed,
        )
        assert _classify(stale, exit_code=1) == (
            BrainReason.QUOTA_EXHAUSTED,
            None,
            "rate_limit:rejected",
        )
    warned = _claude(
        INIT,
        {
            "type": "rate_limit_event",
            "rate_limit_info": {"status": "allowed_warning", "resetsAt": reset},
        },
        RESULT,
    )
    assert _classify(warned) == (None, None, None)


def test_http_529_is_overloaded_but_a_recovered_retry_is_an_answer() -> None:
    retry = {"type": "system", "subtype": "api_retry", "attempt": 1, "error_status": 529}
    failed = _result(
        is_error=True,
        subtype="error_during_execution",
        structured_output=None,
        result="API Error: Repeated 529 Overloaded errors",
    )
    assert _classify(_claude(INIT, retry, failed), exit_code=1) == (
        BrainReason.OVERLOADED,
        None,
        "api_status:529",
    )
    assert _classify(_claude(INIT, retry, RESULT)) == (None, None, None)
    status_429 = {**retry, "error_status": 429}
    assert _reason(_claude(INIT, status_429, failed), exit_code=1) is BrainReason.CLI_ERROR


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (f"You've hit your session limit {DOT} resets 9pm", BrainReason.QUOTA_EXHAUSTED),
        (f"You've hit your weekly limit {DOT} resets Mon 12:00am", BrainReason.QUOTA_EXHAUSTED),
        (
            "Server is temporarily limiting requests (not your usage limit)",
            BrainReason.SERVER_THROTTLED,
        ),
        (f"Not logged in {DOT} Please run /login", BrainReason.NOT_SIGNED_IN),
        (f"Login expired {DOT} Please run /login", BrainReason.NOT_SIGNED_IN),
        ("Credit balance is too low", BrainReason.QUOTA_EXHAUSTED),
        ("Error: Credit balance is too low", BrainReason.QUOTA_EXHAUSTED),
        ("API Error: Credit balance is too low", BrainReason.QUOTA_EXHAUSTED),
        ("  \x1b[31mCredit balance is too low\x1b[0m", BrainReason.QUOTA_EXHAUSTED),
        ("Your usage limit is near", BrainReason.CLI_ERROR),
        ("Note: Not logged in", BrainReason.CLI_ERROR),
        ("The model said: Credit balance is too low", BrainReason.CLI_ERROR),
        ("rate limited, try later", BrainReason.CLI_ERROR),
    ],
)
def test_the_claude_texts_count_only_at_the_start_of_a_line(text: str, reason: BrainReason) -> None:
    parse = _claude(INIT, _result(is_error=True, structured_output=None, result=text))
    assert _reason(parse, exit_code=1) is reason
    from_stderr = _claude(INIT)
    assert _reason(from_stderr, exit_code=1, stderr=f"warming up\n{text}\n") is reason


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Credit balance is too low\n", (BrainReason.QUOTA_EXHAUSTED, None, "claude_cli.text5")),
        (
            f"Not logged in {DOT} Please run /login\n",
            (BrainReason.NOT_SIGNED_IN, None, "claude_cli.text3"),
        ),
        ("Something else went wrong\n", (BrainReason.CLI_ERROR, None, "exit:1")),
    ],
)
def test_a_plain_stdout_line_is_read_against_the_table(text: str, expected: Classification) -> None:
    """The table is read over standard output too, the last of the three texts."""
    parse = parse_claude_stream(text.splitlines())
    assert parse.fault is ParseFault.NOT_JSON
    assert _classify(parse, exit_code=1, stdout=text) == expected


def test_a_server_throttle_is_never_a_quota() -> None:
    """Mutation M31: the throttle text is SERVER_THROTTLED, a transient FAULT, never QUOTA."""
    text = "Server is temporarily limiting requests (not your usage limit)"
    found = _classify(
        _claude(INIT, _result(is_error=True, structured_output=None, result=text)), exit_code=1
    )
    reason = found.reason
    assert reason is BrainReason.SERVER_THROTTLED
    assert reason.state_effect.value == "FAULT"
    assert found == (BrainReason.SERVER_THROTTLED, None, "claude_cli.text2")


def test_the_session_limit_text_alone_gives_the_reset_time() -> None:
    text = f"You've hit your session limit {DOT} resets 9pm"
    found = _classify(
        _claude(INIT, _result(is_error=True, structured_output=None, result=text)), exit_code=1
    )
    nine_pm = datetime(2026, 10, 15, 21, 0, tzinfo=UTC)
    assert found == (
        BrainReason.QUOTA_EXHAUSTED,
        int(nine_pm.timestamp()) * 1_000_000_000,
        "claude_cli.text0",
    )
    unreadable = text.replace("9pm", "soon")
    found = _classify(
        _claude(INIT, _result(is_error=True, structured_output=None, result=unreadable)),
        exit_code=1,
    )
    assert found == (BrainReason.QUOTA_EXHAUSTED, None, "claude_cli.text0")


def test_each_provider_reads_only_its_own_texts() -> None:
    claude_text = "Server is temporarily limiting requests (not your usage limit)"
    agy = parse_agy_envelope(json.dumps({"status": "ERROR", "error": claude_text}))
    assert _reason(agy, exit_code=1) is BrainReason.CLI_ERROR
    agy_text = "Authentication required. Please visit the URL to log in:"
    claude = _claude(INIT, _result(is_error=True, structured_output=None, result=agy_text))
    assert _reason(claude, exit_code=1) is BrainReason.CLI_ERROR


@pytest.mark.parametrize(
    ("exit_code", "signal", "expected"),
    [
        (143, None, (BrainReason.TIMEOUT, None, "exit:143")),
        (137, None, (BrainReason.TIMEOUT, None, "exit:137")),
        (124, None, (BrainReason.TIMEOUT, None, "exit:124")),
        (126, None, (BrainReason.SPAWN_FAILED, None, "exit:126")),
        (127, None, (BrainReason.SPAWN_FAILED, None, "exit:127")),
        (1, None, (BrainReason.CLI_ERROR, None, "exit:1")),
        (None, 15, (BrainReason.TIMEOUT, None, "signal:15")),
        (None, 9, (BrainReason.TIMEOUT, None, "signal:9")),
        (None, 4, (BrainReason.CLI_ERROR, None, "signal:4")),
        (None, 11, (BrainReason.CLI_ERROR, None, "signal:11")),
        (None, None, (BrainReason.CLI_ERROR, None, "no_exit_status")),
        (0, None, (BrainReason.CLI_ERROR, None, "stdout:NO_FINAL")),
    ],
)
def test_the_process_end_when_nothing_else_spoke(
    exit_code: int | None, signal: int | None, expected: Classification
) -> None:
    assert _classify(_claude(INIT), exit_code=exit_code, signal=signal) == expected


def test_exit_143_after_a_final_event_is_not_a_timeout() -> None:
    failed = _result(is_error=True, structured_output=None, result="?")
    assert _classify(_claude(INIT, failed), exit_code=143) == (
        BrainReason.CLI_ERROR,
        None,
        "exit:143",
    )


def test_classify_refuses_a_wrong_call() -> None:
    parse = _claude(INIT, RESULT)
    with pytest.raises(ValueError, match="exit code or by a signal"):
        _classify(parse, exit_code=0, signal=15)
    with pytest.raises(ValueError, match="aware datetime in UTC"):
        _classify(parse, now=datetime(2026, 10, 15, 19, 0))  # noqa: DTZ001 - the refused case
    with pytest.raises(ValueError, match="aware datetime in UTC"):
        _classify(parse, now=NOW.astimezone(timezone(timedelta(hours=3))))
    with pytest.raises(ValueError, match="another provider"):
        classify(AGY, 0, None, "", "", parse, now_utc=NOW)
    with pytest.raises(ValueError, match="another provider"):
        classify(ProviderId.GROK_CLI, 0, None, "", "", parse, now_utc=NOW)
    with pytest.raises(ValueError, match="no provider spec"):
        classify(ProviderId.COPILOT_CLI, 0, None, "", "", parse, now_utc=NOW)


# --- agy envelope ---------------------------------------------------------------------------------


def test_the_captured_agy_envelopes() -> None:
    ok = parse_stdout(AGY, _fixture("agy_cli", "s01-schema-valid").stdout)
    assert ok.fault is None
    assert (ok.finals, ok.final_ok, ok.final_subtype) == (1, True, "SUCCESS")
    assert ok.structured_output_json == '{"n":7,"ok":true}'
    assert (ok.usage.input_tokens, ok.usage.output_tokens) == (24459, 702)
    assert (ok.usage.reasoning_tokens, ok.usage.cached_input_tokens) == (658, 0)
    assert ok.usage.cost_usd_estimate is None
    assert (ok.num_turns, ok.init_seen, ok.cli_version, ok.model_reported) == (2, False, None, None)
    unsat = parse_stdout(AGY, _fixture("agy_cli", "s02-schema-unsatisfiable").stdout)
    assert unsat.final_ok
    assert unsat.structured_output_json is None
    assert unsat.denied_actions == ("command",)
    out = parse_stdout(AGY, _fixture("agy_cli", "s10-signed-out-call").stdout)
    assert (out.final_ok, out.final_subtype) == (False, "ERROR")
    assert out.failure_text == "authentication failed or timed out"


@pytest.mark.parametrize(
    ("text", "fault"),
    [
        ('{"status":"SUCCESS"} trailing', ParseFault.NOT_JSON),
        ('{"status":"SUCCESS"}\n{"status":"SUCCESS"}', ParseFault.TWO_FINALS),
        ('[{"status":"SUCCESS"}]', ParseFault.NOT_OBJECT),
        ('{"response":"x"}', ParseFault.BAD_EVENT),
        ('{"status":"SUCCESS","status":"ERROR"}', ParseFault.NOT_JSON),
        ('{"status":"SUCCESS","n":NaN}', ParseFault.NOT_JSON),
        ('{"status":"SUCCESS"', ParseFault.NOT_JSON),
        ("", ParseFault.EMPTY),
    ],
)
def test_an_agy_output_that_is_not_one_envelope_is_a_fault(text: str, fault: ParseFault) -> None:
    assert parse_agy_envelope(text).fault is fault


def _agy_padded(size: int) -> str:
    head, tail = '{"status":"SUCCESS","structured_output":{"n":7},"pad":"', '"}'
    return head + "x" * (size - len(head) - len(tail)) + tail


def test_an_agy_envelope_over_the_stdout_cap_is_too_large() -> None:
    at_cap = _agy_padded(MAX_STDOUT_CHARS)
    assert len(at_cap) == MAX_STDOUT_CHARS
    read = parse_agy_envelope(at_cap)
    assert (read.fault, read.structured_output_json) == (None, '{"n":7}')
    assert _classify(read) == (None, None, None)
    over = _agy_padded(MAX_STDOUT_CHARS + 1)
    assert len(over) == MAX_STDOUT_CHARS + 1
    parse = parse_agy_envelope(over)
    assert (parse.fault, parse.structured_output_json) == (ParseFault.TOO_LARGE, None)
    assert _classify(parse) == (BrainReason.OUTPUT_TOO_LARGE, None, "stdout")


def test_a_denied_agy_tool_request_is_recorded_and_not_a_lockdown() -> None:
    envelope = {
        "status": "SUCCESS",
        "structured_output": {"n": 7},
        "denied_actions": [{"action": "command"}, "file_write"],
    }
    parse = parse_agy_envelope(json.dumps(envelope))
    assert parse.denied_actions == ("command", "file_write")
    assert _classify(parse) == (None, None, None)


# --- status and version ---------------------------------------------------------------------------


def test_the_captured_claude_status_signed_in_and_signed_out() -> None:
    signed_in = parse_claude_auth_status(_fixture("claude_cli", "k01-status-signed-in").stdout)
    assert signed_in.signed_in is True
    assert signed_in.auth_method == "claude.ai"
    assert signed_in.api_provider == "firstParty"
    assert signed_in.plan is VendorPlan.CLAUDE_MAX
    assert signed_in.reason is None
    assert "@" not in repr(signed_in)
    out = parse_claude_auth_status(_fixture("claude_cli", "s11-signed-out-status").stdout)
    assert (out.signed_in, out.auth_method, out.plan, out.reason) == (
        False,
        "none",
        None,
        BrainReason.NOT_SIGNED_IN,
    )


def _status(**fields: object) -> str:
    return json.dumps(
        {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty", **fields}
    )


@pytest.mark.parametrize("method", sorted(REFUSED_AUTH_METHODS | {"console", "", "CLAUDE.AI"}))
def test_only_the_claude_ai_sign_in_is_accepted(method: str) -> None:
    """Mutation M27: api_key, api_key_helper, oauth_token, third_party (and anything else)."""
    accepted = ACCEPTED_AUTH_METHODS
    assert accepted == frozenset({"claude.ai"})
    assert parse_claude_auth_status(_status(authMethod=method)).reason is (
        BrainReason.AUTH_METHOD_REFUSED
    )


def test_a_third_party_api_provider_or_a_broken_status_is_refused() -> None:
    assert parse_claude_auth_status(_status(apiProvider="bedrock")).reason is (
        BrainReason.AUTH_METHOD_REFUSED
    )
    assert parse_claude_auth_status(_status()).reason is None
    assert parse_claude_auth_status(f"\x1b[2K{_status()}\n").reason is None
    for broken in (
        "",
        "not json",
        "[]",
        json.dumps({"authMethod": "claude.ai"}),
        json.dumps({"loggedIn": "yes"}),
    ):
        assert parse_claude_auth_status(broken).reason is BrainReason.CLI_ERROR
    missing_method = json.dumps({"loggedIn": True})
    assert parse_claude_auth_status(missing_method).reason is BrainReason.AUTH_METHOD_REFUSED


def test_agy_has_no_status_command_so_its_status_is_unknown() -> None:
    status = parse_status(AGY, "anything")
    assert (status.signed_in, status.auth_method, status.reason) == (None, None, None)
    assert parse_status(CLAUDE, _status()).reason is None


def test_the_version_probe() -> None:
    claude_text = _fixture("claude_cli", "k02-version").stdout
    agy_text = _fixture("agy_cli", "k02-version").stdout
    assert version_of(CLAUDE_SPEC, claude_text) == "2.1.292"
    assert version_reason(CLAUDE_SPEC, claude_text) is None
    assert version_of(AGY_SPEC, agy_text) == "1.3.5"
    assert version_reason(AGY_SPEC, agy_text) is None
    assert version_reason(CLAUDE_SPEC, "2.1.293 (Claude Code)\n") is BrainReason.VERSION_MISMATCH
    assert version_reason(AGY_SPEC, "1.3.6") is BrainReason.VERSION_MISMATCH
    for spec, broken in (
        (CLAUDE_SPEC, ""),
        (CLAUDE_SPEC, "2.1.292"),
        (CLAUDE_SPEC, "Claude Code 2.1.292"),
        (AGY_SPEC, "v1.3.5"),
        (AGY_SPEC, "1.3"),
    ):
        assert version_reason(spec, broken) is BrainReason.CLI_ERROR


def test_the_live_stop_sees_the_sign_in_prompt_at_a_line_start_only() -> None:
    stderr = _fixture("agy_cli", "s11-signed-out-live-stop").stderr
    assert live_stop_reason(AGY_SPEC, stderr) is BrainReason.NOT_SIGNED_IN
    assert live_stop_reason(AGY_SPEC, "Or, paste the authorization code here and press Enter:") is (
        BrainReason.NOT_SIGNED_IN
    )
    prompt = "Authentication required. Please visit the URL to log in:"
    assert live_stop_reason(AGY_SPEC, prompt) is BrainReason.NOT_SIGNED_IN
    assert live_stop_reason(AGY_SPEC, f"  \x1b[1m{prompt}\x1b[0m") is BrainReason.NOT_SIGNED_IN
    assert live_stop_reason(AGY_SPEC, f"the docs say: {prompt}") is None
    quoted = "the docs say: Or, paste the authorization code here"
    assert live_stop_reason(AGY_SPEC, quoted) is None
    assert live_stop_reason(CLAUDE_SPEC, stderr) is None


# --- reset times ----------------------------------------------------------------------------------


def _at(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


@pytest.mark.parametrize(
    ("text", "now", "expected"),
    [
        (
            f"You've hit your session limit {DOT} resets 3:45pm",
            _at(2026, 10, 15, 10),
            _at(2026, 10, 15, 15, 45),
        ),
        ("resets 3:45pm", _at(2026, 10, 15, 19), _at(2026, 10, 16, 15, 45)),
        ("resets 3pm", _at(2026, 10, 15, 14, 59), _at(2026, 10, 15, 15)),
        ("resets 3:45 PM.", _at(2026, 10, 15, 10), _at(2026, 10, 15, 15, 45)),
        ("resets 15:45", _at(2026, 10, 15, 10), _at(2026, 10, 15, 15, 45)),
        ("resets 12pm", _at(2026, 10, 15, 10), _at(2026, 10, 15, 12)),
        ("resets 12am", _at(2026, 10, 15, 23, 50), _at(2026, 10, 16, 0)),
        ("resets 12:15am", _at(2026, 10, 15, 23, 50), _at(2026, 10, 16, 0, 15)),
        ("resets 3pm", _at(2026, 10, 15, 15), _at(2026, 10, 16, 15)),
        ("resets Mon 12:00am", _at(2026, 10, 18, 23, 30), _at(2026, 10, 19, 0)),
        ("resets Monday 9am", _at(2026, 10, 15, 19), _at(2026, 10, 19, 9)),
        ("resets Mon 12:00am", _at(2026, 10, 19, 0), _at(2026, 10, 26, 0)),
        ("resets Thu 7pm", _at(2026, 10, 15, 18), _at(2026, 10, 15, 19)),
        ("resets Oct 20, 3pm", _at(2026, 10, 15, 19), _at(2026, 10, 20, 15)),
        ("resets Oct 20 at 3pm", _at(2026, 10, 15, 19), _at(2026, 10, 20, 15)),
        ("resets Tue, Oct 20, 3pm", _at(2026, 10, 15, 19), _at(2026, 10, 20, 15)),
        ("resets Jan 2, 1am", _at(2026, 12, 30, 19), _at(2027, 1, 2, 1)),
        ("resets in 2h 30m", _at(2026, 10, 15, 19), _at(2026, 10, 15, 21, 30)),
        ("resets in 45m", _at(2026, 10, 15, 19), _at(2026, 10, 15, 19, 45)),
        ("resets in 1m", _at(2026, 10, 15, 19), _at(2026, 10, 15, 19, 1)),
        ("resets in 192h", _at(2026, 10, 15, 19), _at(2026, 10, 23, 19)),
        ("resets 3pm (UTC)", _at(2026, 10, 15, 10), _at(2026, 10, 15, 15)),
        ("resets 3pm UTC", _at(2026, 10, 15, 10), _at(2026, 10, 15, 15)),
        ("Your limit will reset at 3pm (Etc/UTC)", _at(2026, 10, 15, 10), _at(2026, 10, 15, 15)),
    ],
)
def test_reset_times_are_read_in_utc(text: str, now: datetime, expected: datetime) -> None:
    assert parse_reset(text, now) == expected


@pytest.mark.parametrize(
    "text",
    [
        "resets 3pm (America/New_York)",
        "resets 3",
        "resets 13pm",
        "resets 0am",
        "resets 3:75pm",
        "resets 25:00",
        "resets Oct 30, 3pm",
        "resets Feb 30, 3pm",
        "resets Wed, Oct 20, 3pm",
        "resets in 200h",
        "resets in 192h 1m",
        "resets in 0m",
        "resets in 0h 0m",
        "resets soon",
        "resets in",
        "the limit is reached",
        "",
    ],
)
def test_an_unreadable_or_far_reset_is_unknown(text: str) -> None:
    assert parse_reset(text, NOW) is None


def test_reset_parsing_refuses_a_naive_clock() -> None:
    with pytest.raises(ValueError, match="aware datetime in UTC"):
        parse_reset("resets 3pm", datetime(2026, 10, 15, 19))  # noqa: DTZ001 - the refused case


def test_the_quota_backoff_doubles_from_30_minutes_to_6_hours() -> None:
    assert [quota_backoff_s(n) for n in range(7)] == [
        1800, 3600, 7200, 14400, 21600, 21600, 21600,
    ]  # fmt: skip
    assert quota_backoff_s(10_000) == QUOTA_BACKOFF_MAX_S
    with pytest.raises(ValueError, match="negative"):
        quota_backoff_s(-1)


# --- terminal text --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("\x1b[31mred\x1b[0m", "red"),
        ("\x1b[1;32;40mbold\x1b[m", "bold"),
        ("\x1b]0;window title\x07text", "text"),
        ("\x1b]8;;https://claude.ai/x\x1b\\click\x1b]8;;\x1b\\", "https://claude.ai/x click"),
        ("\x1b]8;id=1;https://claude.ai/y\x07here\x1b]8;;\x07", "https://claude.ai/y here"),
        ("\x1b(Bok\x1b)0", "ok"),
        ("\x1bPq#0;2;0;0;0\x1b\\done", "done"),
        ("\x1b7saved\x1b8", "saved"),
        ("\x9b1mC1\x9b0m", "C1"),
        ("a\r\nb\rc", "a\nb\nc"),
        ("nul\x00bell\x07back\x08", "nulbellback"),
        ("a\x85b\x7fc\x9fd", "abcd"),
        ("Credit balance\x85 is too low", "Credit balance is too low"),
        ("tab\tkept\n", "tab\tkept\n"),
        ("\x1b[", ""),
        ("plain", "plain"),
    ],
)
def test_strip_terminal(raw: str, clean: str) -> None:
    assert strip_terminal(raw) == clean


# --- sign-in screens ------------------------------------------------------------------------------


def test_the_captured_agy_sign_in_screen() -> None:
    view = extract_login(_fixture("agy_cli", "s10-signed-out-call").stderr, AGY_SPEC)
    assert view.url is not None
    assert view.url.startswith("https://accounts.google.com/o/oauth2/auth?")
    assert (view.refusal, view.refused_host) == (None, None)
    assert view.paste_prompt
    assert not view.password_prompt
    assert not view.token_shaped
    assert view.device_code is None
    assert not view.success


@pytest.mark.parametrize(
    ("text", "refusal", "host"),
    [
        (
            "Visit https://accounts.google.com.evil.example/o/oauth2",
            UrlRefusal.HOST,
            "accounts.google.com.evil.example",
        ),
        ("Visit https://evil.example/accounts.google.com", UrlRefusal.HOST, "evil.example"),
        ("Visit https://sub.accounts.google.com/x", UrlRefusal.HOST, "sub.accounts.google.com"),
        ("Visit https://accounts.google.com@evil.example/", UrlRefusal.USERINFO, "evil.example"),
        ("Visit https://accounts.google.com:8443/", UrlRefusal.PORT, "accounts.google.com"),
        ("Visit http://accounts.google.com/o/oauth2", UrlRefusal.SCHEME, "accounts.google.com"),
        ("Click javascript:alert(document.cookie)", UrlRefusal.SCHEME, None),
        ("Open data:text/html,<b>x</b>", UrlRefusal.SCHEME, None),
        (
            "Visit https://accounts.google.com/a then https://evil.example/b",
            UrlRefusal.HOST,
            "evil.example",
        ),
        (
            "\x1b]8;;https://evil.example/\x1b\\https://accounts.google.com/\x1b]8;;\x1b\\",
            UrlRefusal.HOST,
            "evil.example",
        ),
    ],
)
def test_a_url_off_the_allow_list_refuses_the_screen(
    text: str, refusal: UrlRefusal, host: str | None
) -> None:
    """Mutation M61: phishing hosts, look-alikes, user parts, ports, schemes, hidden targets."""
    view = extract_login(text, AGY_SPEC)
    assert view.url is None
    assert view.refusal is refusal
    assert view.refused_host == host


def test_claude_sign_in_urls() -> None:
    accepted = extract_login(
        "Browser did not open? Visit: https://claude.ai/oauth/authorize?code=1", CLAUDE_SPEC
    )
    assert accepted.url == "https://claude.ai/oauth/authorize?code=1"
    assert extract_login("https://claude.com/cai/oauth/authorize?x=1.", CLAUDE_SPEC).url == (
        "https://claude.com/cai/oauth/authorize?x=1"
    )
    for phishing in (
        "https://evil-claude.ai/",
        "https://claude.ai.evil.example/",
        "https://accounts.google.com/",
    ):
        assert extract_login(phishing, CLAUDE_SPEC).refusal is UrlRefusal.HOST
    assert extract_login("Paste code here if prompted >", CLAUDE_SPEC).paste_prompt
    assert extract_login("Login successful. You can close this.", CLAUDE_SPEC).success
    assert not extract_login("Hint: Login successful soon", CLAUDE_SPEC).success


@pytest.mark.parametrize(
    ("url", "refusal"),
    [
        ("https://accounts.google.com/x", None),
        ("https://ACCOUNTS.GOOGLE.COM/x", None),
        ("https://accounts.google.com:443/x", None),
        ("https://accounts.google.com./x", UrlRefusal.HOST),
        ("https://аccounts.google.com/x", UrlRefusal.MALFORMED),  # noqa: RUF001 - a look-alike
        ("https://accounts.google.com/a b", UrlRefusal.MALFORMED),
        ("https://accounts.google.com\\@evil.example/", UrlRefusal.MALFORMED),
        ("https://accounts.google.com/" + "a" * 2048, UrlRefusal.MALFORMED),
        ("https://accounts.google.com:99999/", UrlRefusal.MALFORMED),
        ("https:///x", UrlRefusal.MALFORMED),
        ("ftp://accounts.google.com/", UrlRefusal.SCHEME),
        ("javascript:alert(1)", UrlRefusal.SCHEME),
    ],
)
def test_check_login_url(url: str, refusal: UrlRefusal | None) -> None:
    assert check_login_url(url, AGY_SPEC.login_url_hosts) is refusal


@pytest.mark.parametrize(
    "prompt",
    [
        "Password:",
        "Enter your passphrase for key:",
        "PASSWORD for trader:",
        "كلمة المرور:",
        "أدخل كلمة السر",
        "\x1b[1mPassword\x1b[0m:",
    ],
)
def test_a_password_prompt_is_always_seen(prompt: str) -> None:
    """Mutation M68: the runner refuses every password or passphrase prompt (task B6)."""
    assert extract_login(prompt, CLAUDE_SPEC).password_prompt
    assert extract_login(prompt, AGY_SPEC).password_prompt


def test_a_paste_prompt_is_not_a_password_prompt() -> None:
    view = extract_login("Or, paste the authorization code here and press Enter:", AGY_SPEC)
    assert view.paste_prompt
    assert not view.password_prompt


@pytest.mark.parametrize(
    ("text", "shaped"),
    [
        ("your token: sk-ant-oat01-AbCdEfGhIjKl", True),
        ("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abc", True),
        ("ghp_ABCDEFGHIJKLMNOPQRST1234", True),
        ("github_pat_11ABCDEFG0123456789", True),
        ("ya29.a0AfH6SMBx1234567890", True),
        ("AIzaSyA1234567890abcdef", True),
        ("xai-AbCdEfGh12345678", True),
        ("code 4/0AbCdEfGhIjKlMnOpQrStUvWxYz0123456789abcdEFGH", True),
        ("=" * 60, False),
        ("abcdefghijklmnopqrstuvwxyzabcdefghijklmnopqrstuvwxyz", False),
        # A long run is token-shaped only with digits AND lower AND upper case: each of these
        # 48-50 character runs lacks exactly one of the three classes.
        ("Code: " + "aB" * 25, False),
        ("Code: " + "AB12" * 12, False),
        ("Code: " + "ab12" * 12, False),
        ("Code: " + "aB1" * 16, True),
        ("https://accounts.google.com/o?state=AbCdEfGhIjKlMnOpQrStUvWxYz0123456789abcdEFGH", False),
        ("Waiting for authentication (timeout 60s)...", False),
    ],
)
def test_token_shaped_text_is_seen_and_urls_are_left_out(text: str, shaped: bool) -> None:
    assert extract_login(text, AGY_SPEC).token_shaped is shaped


def test_a_device_code_is_read_only_for_a_device_code_sign_in() -> None:
    device = dataclasses.replace(
        AGY_SPEC, login_kind=LoginKind.DEVICE_CODE, code_regex=r"\b[A-Z0-9]{4}-[A-Z0-9]{4}\b"
    )
    text = "Open https://accounts.google.com/device and enter ABCD-1234"
    assert extract_login(text, device).device_code == "ABCD-1234"
    assert extract_login(text, AGY_SPEC).device_code is None


# --- small helpers and the module's own rules -----------------------------------------------------


def test_detail_codes_fit_the_wire_pattern() -> None:
    assert code_of("tool_use", "mcp__files__read") == "tool_use:mcp__files__read"
    assert code_of("tool_use", "a b/c") == "tool_use:a_b_c"
    assert code_of("!!") == "unknown"
    assert code_of("-x") == "x"
    assert len(code_of("x" * 200)) == 64


_MODULES: Final = ("brain_cli.py", "brain_specs.py")
_BANNED_MODULES: Final = frozenset(
    {
        "uuid", "random", "secrets", "os", "time", "socket", "ssl", "subprocess", "pathlib", "io",
        "shutil", "tempfile", "asyncio", "threading", "logging", "trader", "importlib", "pickle",
        "pty", "signal", "fcntl", "termios",
    }
)  # fmt: skip
_BANNED_CALLS: Final = frozenset({"open", "print", "input", "exec", "eval", "__import__", "float"})
_BANNED_ATTRIBUTES: Final = frozenset({"now", "utcnow", "today", "environ", "getenv"})


@pytest.mark.parametrize("name", _MODULES)
def test_the_parser_and_spec_modules_do_no_io_read_no_clock_and_start_nothing(name: str) -> None:
    path = PROJECT_ROOT / "src" / "trader_domain" / name
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    called: set[str] = set()
    attributes: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            called.add(node.func.id)
        elif isinstance(node, ast.Attribute):
            attributes.add(node.attr)
    assert not imported & _BANNED_MODULES, name
    assert not called & _BANNED_CALLS, name
    assert not attributes & _BANNED_ATTRIBUTES, name
