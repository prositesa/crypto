"""The grok_cli envelope and status parsers (brain plan wave 2.2, task B13, Grok slice).

The CAPTURED behaviors are replayed verbatim from the O2 transcripts: 02-success (the
pretty-printed envelope), 03b (the unsatisfiable schema hangs: empty output, killed by the outer
timeout), 04/04b (the clap argument errors), 01 and the 2026-10-24 s11 (the status texts).
Anything beyond the captured shapes fails closed.
"""

import json
from datetime import UTC, datetime
from typing import Final

import pytest

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import (
    MAX_STDOUT_CHARS,
    ParseFault,
    classify,
    parse_grok_envelope,
    parse_status,
    parse_stdout,
)
from trader_domain.brain_specs import GROK_SPEC
from trader_domain.brain_wire import MAX_OUTPUT_JSON_BYTES, BrainReason
from trader_domain.canonical_json import MAX_NESTING

GROK: Final = ProviderId.GROK_CLI
NOW: Final = datetime(2026, 10, 24, tzinfo=UTC)

# O2 grok 02-success.txt's shape and token counts (CAPTURED 2026-10-15). Session/request ids
# and cost figures below are synthetic replacements; none of the captured identifiers or
# costs ships with this test. The reasoning summary is also synthetic and never an answer.
SUCCESS_ENVELOPE: Final = """{
  "text": "{\\"ok\\":true,\\"n\\":7341}",
  "stopReason": "end_turn",
  "sessionId": "session-redacted",
  "requestId": "request-redacted",
  "cwd": "/home/trader/ai-probe/empty",
  "thought": "reasoning summary, never the answer",
  "usage": {
    "input_tokens": 8932,
    "cache_read_input_tokens": 1152,
    "cache_creation_input_tokens": 0,
    "output_tokens": 91,
    "reasoning_tokens": 81,
    "total_tokens": 10175
  },
  "num_turns": 1,
  "total_cost_usd": 123,
  "total_cost_usd_ticks": 456,
  "modelUsage": {
    "grok-4.7": {
      "inputTokens": 8932,
      "outputTokens": 91,
      "cacheReadInputTokens": 1152,
      "cacheCreationInputTokens": 0,
      "modelCalls": 1,
      "costUSD": 789
    }
  },
  "structuredOutput": {
    "ok": true,
    "n": 7341
  }
}
"""


def _envelope(**changes: object) -> str:
    base: dict[str, object] = {
        "text": '{"ok":true,"n":7341}',
        "stopReason": "end_turn",
        "usage": {"input_tokens": 10, "output_tokens": 4},
        "structuredOutput": {"ok": True, "n": 7341},
    }
    base.update(changes)
    return json.dumps(base)


def test_the_captured_success_envelope_classifies_ok() -> None:
    parse = parse_stdout(GROK, SUCCESS_ENVELOPE)
    assert parse.fault is None
    assert (parse.finals, parse.final_ok, parse.final_subtype) == (1, True, "end_turn")
    assert parse.structured_output_json == '{"ok":true,"n":7341}'
    assert parse.usage.input_tokens == 8932
    assert parse.usage.cached_input_tokens == 1152
    assert parse.usage.output_tokens == 91
    assert parse.usage.reasoning_tokens == 81
    assert parse.usage.cost_usd_estimate is None  # a captured cost figure is never kept
    assert parse.model_reported == "grok-4.7"
    assert parse.num_turns == 1
    result = classify(GROK, 0, None, "", "", parse, now_utc=NOW)
    assert (result.reason, result.detail_code) == (None, None)


def test_dispatch_and_direct_parse_agree() -> None:
    assert parse_stdout(GROK, SUCCESS_ENVELOPE) == parse_grok_envelope(SUCCESS_ENVELOPE)


def test_answer_only_in_text_is_invalid() -> None:
    """M04 for grok: ``text`` holds the answer but ``structuredOutput`` is absent."""
    envelope = json.loads(_envelope())
    del envelope["structuredOutput"]
    parse = parse_stdout(GROK, json.dumps(envelope))
    assert parse.structured_output_json is None
    result = classify(GROK, 0, None, "", "", parse, now_utc=NOW)
    assert (result.reason, result.detail_code) == (
        BrainReason.INVALID_OUTPUT,
        "no_structured_output",
    )


def test_a_non_object_structured_output_is_invalid() -> None:
    parse = parse_stdout(GROK, _envelope(structuredOutput=["not", "an", "object"]))
    assert parse.structured_output_json is None
    result = classify(GROK, 0, None, "", "", parse, now_utc=NOW)
    assert (result.reason, result.detail_code) == (BrainReason.INVALID_OUTPUT, "not_object")


def test_two_envelopes_are_ambiguous() -> None:
    parse = parse_stdout(GROK, _envelope() + "\n" + _envelope())
    result = classify(GROK, 0, None, "", "", parse, now_utc=NOW)
    assert result.reason is BrainReason.AMBIGUOUS_OUTPUT


def test_empty_output_is_a_fault() -> None:
    parse = parse_stdout(GROK, "  \n")
    result = classify(GROK, 0, None, "", "", parse, now_utc=NOW)
    assert (result.reason, result.detail_code) == (BrainReason.CLI_ERROR, "empty_stdout")


def test_a_truncated_envelope_is_a_fault() -> None:
    parse = parse_stdout(GROK, '{"stopReason": "end_turn", "stru')
    result = classify(GROK, 0, None, "", "", parse, now_utc=NOW)
    assert result.reason is BrainReason.CLI_ERROR


def test_a_non_success_stop_reason_is_a_failure_result() -> None:
    parse = parse_stdout(GROK, _envelope(stopReason="max_turns"))
    assert parse.final_ok is False
    result = classify(GROK, 0, None, "", "", parse, now_utc=NOW)
    assert (result.reason, result.detail_code) == (BrainReason.CLI_ERROR, "failure_result")


def test_an_answer_with_a_failing_exit_is_never_ok() -> None:
    """M01 for grok."""
    result = classify(GROK, 1, None, "", "", parse_stdout(GROK, _envelope()), now_utc=NOW)
    assert (result.reason, result.detail_code) == (BrainReason.CLI_ERROR, "exit_with_answer")


def test_the_captured_unsatisfiable_schema_hang_is_a_timeout() -> None:
    """O2 grok 03b (CAPTURED): no output at all, killed by the outer timeout (exit 124) — an
    ABSTAIN, never an invented answer."""
    parse = parse_stdout(GROK, "")
    result = classify(GROK, 124, None, "", "", parse, now_utc=NOW)
    assert result.reason is BrainReason.TIMEOUT


def test_the_captured_invalid_flag_is_cli_error() -> None:
    """O2 grok 04 (CAPTURED): exit 2, empty stdout, the clap text on stderr."""
    stderr = (
        "error: unexpected argument '--no-such-flag' found\n\n"
        "  tip: a similar argument exists: '--no-subagents'\n"
    )
    result = classify(GROK, 2, None, "", stderr, parse_stdout(GROK, ""), now_utc=NOW)
    assert (result.reason, result.detail_code) == (BrainReason.CLI_ERROR, "grok_cli.text0")


def test_the_captured_invalid_value_is_cli_error() -> None:
    """O2 grok 04b (CAPTURED)."""
    stderr = "error: invalid value 'yaml' for '--output-format <OUTPUT_FORMAT>'\n"
    result = classify(GROK, 2, None, "", stderr, parse_stdout(GROK, ""), now_utc=NOW)
    assert (result.reason, result.detail_code) == (BrainReason.CLI_ERROR, "grok_cli.text1")


def test_an_uncaptured_quota_text_is_never_a_guessed_quota() -> None:
    parse = parse_stdout(GROK, "")
    result = classify(
        GROK, 1, None, "", "You have exceeded your usage limit", parse, now_utc=NOW
    )
    assert result.reason is BrainReason.CLI_ERROR
    assert result.quota_until_utc_ns is None


@pytest.mark.parametrize(
    ("body", "fault"),
    [
        ('[{"stopReason":"end_turn"}]', ParseFault.NOT_OBJECT),
        ('{"stopReason":"end_turn","structuredOutput":{"n":NaN}}', ParseFault.NOT_JSON),
        ('{"stopReason":"end_turn","structuredOutput":{"n":Infinity}}', ParseFault.NOT_JSON),
        ('{"stopReason":"end_turn","structuredOutput":{"n":-Infinity}}', ParseFault.NOT_JSON),
        (
            '{"stopReason":"end_turn","structuredOutput":{"ok":true},'
            '"structuredOutput":{"ok":false}}',
            ParseFault.NOT_JSON,
        ),
        (
            '{"stopReason":"end_turn","structuredOutput":{"ok":true,"ok":false}}',
            ParseFault.NOT_JSON,
        ),
        ('{"stopReason":"end_turn","structuredOutput":{"ok":true}} trailing', ParseFault.NOT_JSON),
    ],
)
def test_invalid_json_cannot_turn_a_success_marker_into_an_answer(
    body: str, fault: ParseFault
) -> None:
    parse = parse_grok_envelope(body)
    assert parse.fault is fault
    result = classify(GROK, 0, None, "", "", parse, now_utc=NOW)
    assert result.reason is BrainReason.CLI_ERROR


def test_a_deep_answer_is_refused_before_recursive_json_parsing() -> None:
    nested = "[" * (MAX_NESTING + 1) + "0" + "]" * (MAX_NESTING + 1)
    body = '{"stopReason":"end_turn","structuredOutput":{"nested":' + nested + "}}"
    parse = parse_grok_envelope(body)
    assert parse.fault is ParseFault.TOO_DEEP
    result = classify(GROK, 0, None, "", "", parse, now_utc=NOW)
    assert result.reason is BrainReason.CLI_ERROR


def test_stdout_cap_keeps_the_exact_boundary_and_refuses_one_more_character() -> None:
    prefix = '{"stopReason":"end_turn","structuredOutput":{"ok":true},"thought":"'
    suffix = '"}'
    body = prefix + "x" * (MAX_STDOUT_CHARS - len(prefix) - len(suffix)) + suffix
    assert len(body) == MAX_STDOUT_CHARS
    bounded = parse_grok_envelope(body)
    assert classify(GROK, 0, None, "", "", bounded, now_utc=NOW).reason is None
    too_long = parse_grok_envelope(body + " ")
    assert too_long.fault is ParseFault.TOO_LARGE
    result = classify(GROK, 0, None, "", "", too_long, now_utc=NOW)
    assert (result.reason, result.detail_code) == (BrainReason.OUTPUT_TOO_LARGE, "stdout")


def test_an_oversized_structured_answer_is_not_hidden_by_a_valid_outer_envelope() -> None:
    parse = parse_grok_envelope(_envelope(structuredOutput={"answer": "x" * MAX_OUTPUT_JSON_BYTES}))
    assert parse.fault is None
    assert parse.structured_output_json is None
    result = classify(GROK, 0, None, "", "", parse, now_utc=NOW)
    assert (result.reason, result.detail_code) == (BrainReason.OUTPUT_TOO_LARGE, "answer")


def test_fractional_answer_numbers_keep_the_original_precision_without_a_float() -> None:
    answer = '{"price":0.12345678901234567890123456789}'
    parse = parse_grok_envelope('{"stopReason":"end_turn","structuredOutput":' + answer + "}")
    assert parse.structured_output_json == answer
    assert classify(GROK, 0, None, "", "", parse, now_utc=NOW).reason is None


def test_text_and_thought_cannot_replace_the_structured_answer() -> None:
    parse = parse_grok_envelope(
        _envelope(
            text='{"approved":true}',
            thought='{"approved":true}',
            structuredOutput={"approved": False},
        )
    )
    assert parse.structured_output_json == '{"approved":false}'
    assert classify(GROK, 0, None, "", "", parse, now_utc=NOW).reason is None


@pytest.mark.parametrize("stop", [None, True, 1, {}, ["end_turn"], "END_TURN"])
def test_an_unknown_or_mistyped_stop_reason_never_counts_as_success(stop: object) -> None:
    parse = parse_grok_envelope(_envelope(stopReason=stop))
    assert parse.final_ok is False
    result = classify(GROK, 0, None, "", "", parse, now_utc=NOW)
    assert (result.reason, result.detail_code) == (BrainReason.CLI_ERROR, "failure_result")


def test_a_missing_stop_reason_is_not_reconstructed_from_the_answer() -> None:
    parse = parse_grok_envelope('{"structuredOutput":{"ok":true}}')
    assert parse.final_ok is False
    assert classify(GROK, 0, None, "", "", parse, now_utc=NOW).reason is BrainReason.CLI_ERROR


@pytest.mark.parametrize("value", [True, -1, "10", 1.5, 2**63])
def test_invalid_usage_numbers_are_unknown_instead_of_invented_counts(value: object) -> None:
    parse = parse_grok_envelope(
        _envelope(
            usage={
                "input_tokens": value,
                "cache_read_input_tokens": value,
                "output_tokens": value,
                "reasoning_tokens": value,
            },
            num_turns=value,
        )
    )
    assert parse.usage.input_tokens is None
    assert parse.usage.cached_input_tokens is None
    assert parse.usage.output_tokens is None
    assert parse.usage.reasoning_tokens is None
    assert parse.num_turns is None


@pytest.mark.parametrize("models", [("grok-4.7", "grok-other"), ("grok-other", "grok-4.7")])
def test_two_model_attributions_are_refused_instead_of_picking_the_first(
    models: tuple[str, str],
) -> None:
    parse = parse_grok_envelope(_envelope(modelUsage={name: {"modelCalls": 1} for name in models}))
    assert parse.model_reported is None
    assert parse.fault is ParseFault.BAD_EVENT
    assert classify(GROK, 0, None, "", "", parse, now_utc=NOW).reason is BrainReason.CLI_ERROR


@pytest.mark.parametrize(
    "lines",
    [
        ("You are logged in with grok.com.", "You are not authenticated."),
        ("You are not authenticated.", "You are logged in with grok.com."),
    ],
)
def test_contradictory_status_lines_never_claim_a_signed_in_account(lines: tuple[str, str]) -> None:
    status = parse_status(GROK, "\n".join(lines))
    assert (status.signed_in, status.auth_method, status.reason) == (
        None,
        None,
        BrainReason.CLI_ERROR,
    )


@pytest.mark.parametrize(
    ("text", "signed_in", "reason"),
    [
        ("You are logged in with grok.com.\nAvailable models:\n  grok-4.7\n", True, None),
        ("You are not authenticated.\n", False, BrainReason.NOT_SIGNED_IN),
        ("", None, BrainReason.CLI_ERROR),
        ("note: You are logged in with grok.com.\n", None, BrainReason.CLI_ERROR),
    ],
)
def test_status_dispatch_keeps_the_captured_whole_line_contract(
    text: str, signed_in: bool | None, reason: BrainReason | None
) -> None:
    status = parse_status(GROK, text)
    assert (status.signed_in, status.reason) == (signed_in, reason)


@pytest.mark.parametrize(
    "text",
    [
        "You are not authenticated.",
        "No cached credentials found. Run `grok login` first.",
        "Usage limit exceeded. Resets at 3pm.",
    ],
)
def test_uncaptured_call_failure_text_does_not_borrow_a_status_or_quota_reason(text: str) -> None:
    parse = parse_grok_envelope(_envelope(stopReason="error", error=text))
    result = classify(GROK, 1, None, "", text, parse, now_utc=NOW)
    assert result.reason is BrainReason.CLI_ERROR
    assert result.quota_until_utc_ns is None
