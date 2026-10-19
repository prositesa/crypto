"""Review-only killer tests for the B5 mutation survivors (placed in the COPY, never in the tree).

Each passes on the unmutated code and fails on its mutant (checked by the driver's verify batch).
"""

import json
from datetime import UTC, datetime

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import (
    MAX_STDOUT_CHARS,
    ParseFault,
    RunnerStop,
    StreamParse,
    classify,
    lockdown_fault,
    parse_agy_envelope,
    parse_claude_stream,
    parse_reset,
    strip_terminal,
)
from trader_domain.brain_specs import CLAUDE_SPEC, model_accepted
from trader_domain.brain_wire import MAX_OUTPUT_JSON_BYTES, BrainReason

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


def _cls(parse: StreamParse, exit_code: int | None = 0, stdout: str = "", stop=None):  # noqa: ANN001, ANN202
    return classify(parse.provider, exit_code, None, stdout, "", parse, now_utc=NOW, stop=stop)


def _lines(*events: dict) -> list[str]:
    return [json.dumps(event) for event in events]


def test_k_p1_a_fault_after_the_result_is_never_an_answer() -> None:
    parse = parse_claude_stream([*_lines(INIT, RESULT), "{not json"])
    assert parse.fault is ParseFault.NOT_JSON
    assert parse.structured_output_json is not None
    assert tuple(_cls(parse)) == (BrainReason.CLI_ERROR, None, "stdout:NOT_JSON")


def test_k_p2_a_non_success_subtype_is_never_an_answer() -> None:
    parse = parse_claude_stream(_lines(INIT, {**RESULT, "subtype": "error_during_execution"}))
    assert not parse.final_ok
    assert _cls(parse).reason is BrainReason.CLI_ERROR


def test_k_p3_the_nesting_cap_is_exactly_32() -> None:
    deep = parse_claude_stream([json.dumps(INIT), "[" * 33 + "]" * 33])
    assert deep.fault is ParseFault.TOO_DEEP
    ok = parse_claude_stream([json.dumps(INIT), "[" * 32 + "]" * 32])
    assert ok.fault is ParseFault.NOT_OBJECT


def test_k_p4_an_agy_envelope_over_the_stdout_cap_is_too_large() -> None:
    head, tail = '{"status":"SUCCESS","structured_output":{"n":7},"pad":"', '"}'
    text = head + "x" * (MAX_STDOUT_CHARS + 1 - len(head) - len(tail)) + tail
    assert len(text) == MAX_STDOUT_CHARS + 1
    parse = parse_agy_envelope(text)
    assert parse.fault is ParseFault.TOO_LARGE
    assert parse.structured_output_json is None


def test_k_p6_an_mcp_server_without_a_name_breaks_the_lockdown() -> None:
    parse = parse_claude_stream(_lines({**INIT, "mcp_servers": [{"status": "connected"}]}, RESULT))
    assert lockdown_fault(CLAUDE_SPEC, parse) == "mcp_server:_"
    assert _cls(parse).reason is BrainReason.LOCKDOWN_VIOLATION


def test_k_p7_the_answer_text_is_ascii_also_in_its_keys() -> None:
    parse = parse_claude_stream(_lines(INIT, {**RESULT, "structured_output": {"ذهب": 1}}))
    assert parse.structured_output_json is not None
    assert parse.structured_output_json.isascii()


def test_k_p9_a_plain_stdout_line_is_read_against_the_table() -> None:
    text = "Credit balance is too low\n"
    parse = parse_claude_stream(text.splitlines())
    assert tuple(_cls(parse, exit_code=1, stdout=text)) == (
        BrainReason.QUOTA_EXHAUSTED,
        None,
        "claude_cli.text5",
    )


def test_k_p10_the_synthetic_model_of_an_error_is_never_reported() -> None:
    error = {"type": "assistant", "message": {"model": "<synthetic>", "content": []}}
    failed = {**RESULT, "is_error": True, "structured_output": None}
    parse = parse_claude_stream(_lines(error, failed))
    assert parse.model_reported is None


def test_k_p13_a_count_above_int64_is_unknown() -> None:
    parse = parse_claude_stream(_lines(INIT, {**RESULT, "usage": {"input_tokens": 2**63}}))
    assert parse.usage.input_tokens is None


def test_k_p16_the_answer_cap_is_exact() -> None:
    def answer(size: int) -> StreamParse:
        pad = size - len('{"t":""}')
        return parse_claude_stream(_lines(INIT, {**RESULT, "structured_output": {"t": "x" * pad}}))

    assert answer(MAX_OUTPUT_JSON_BYTES).structured_fault is None
    assert answer(MAX_OUTPUT_JSON_BYTES + 1).structured_fault == "too_large"


def test_k_c1_an_answer_after_the_runners_deadline_or_sign_in_stop_never_counts() -> None:
    parse = parse_claude_stream(_lines(INIT, RESULT))
    assert tuple(_cls(parse, stop=RunnerStop.TIMEOUT)) == (
        BrainReason.TIMEOUT,
        None,
        "runner:TIMEOUT",
    )
    assert _cls(parse, stop=RunnerStop.SIGN_IN_PROMPT).reason is BrainReason.NOT_SIGNED_IN


def test_k_c12_another_assistant_error_is_never_a_guessed_sign_in() -> None:
    for error in ("rate_limit", "billing_error", "server_error", "unknown"):
        event = {"type": "assistant", "error": error, "message": {"content": []}}
        failed = {**RESULT, "is_error": True, "structured_output": None, "result": "API Error: 429"}
        parse = parse_claude_stream(_lines(INIT, event, failed))
        assert _cls(parse, exit_code=1).reason is BrainReason.CLI_ERROR, error


def test_k_r9_a_reset_at_now_is_unknown() -> None:
    assert parse_reset("resets in 0m", NOW) is None


def test_k_t1_c1_controls_are_removed() -> None:
    assert strip_terminal("a\x85b\x7fc\x9fd") == "abcd"


def test_k_s1_a_model_id_is_matched_whole() -> None:
    for model in ("sonnet-evil", "opus\n", "claude-sonnet-5-5 --tools Bash", "haiku;x"):
        assert not model_accepted(CLAUDE_SPEC, model), model


def test_k_a7_a_quoted_sign_in_prompt_never_stops_a_call() -> None:
    from trader_domain.brain_cli import live_stop_reason  # noqa: PLC0415
    from trader_domain.brain_specs import AGY_SPEC  # noqa: PLC0415

    quoted = "the docs say: Authentication required. Please visit the URL to log in:"
    assert live_stop_reason(AGY_SPEC, quoted) is None
    assert live_stop_reason(AGY_SPEC, quoted.removeprefix("the docs say: ")) is BrainReason.NOT_SIGNED_IN
