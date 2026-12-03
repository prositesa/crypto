"""Retained native Kraken errors plus explicitly synthetic DOC/policy switches.

This is preparatory envelope classification, not endpoint payload/runtime acceptance.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from trader.adapters.kraken.outcomes import (
    RULE_API_LIMIT,
    RULE_CLOUDFLARE_1015,
    RULE_HTTP_403,
    RULE_HTTP_429,
    classify_kraken_alert,
    classify_kraken_read,
)
from trader_domain.outcomes import OutcomeClass

DATA = Path(__file__).parent / "data"
STAMP = "2026-10-16T04:00:35.888Z"


@pytest.mark.parametrize(
    ("name", "rule", "code"),
    [
        ("error_candles_bad_resolution.json", "kraken:charts_resolution", None),
        ("error_funding_hist_not_perp.json", "kraken:listed_error", 11),
        ("error_orderbook_unknown_symbol.json", "kraken:invalid_argument", None),
        ("error_unknown_path.json", "kraken:listed_error", 0),
    ],
)
def test_retained_native_rest_errors(name: str, rule: str, code: int | None) -> None:
    retained = json.loads((DATA / name).read_text(encoding="utf-8"))
    outcome = classify_kraken_read(
        http_status=retained["header"]["http_status"], body=retained["body"]
    )
    assert outcome.outcome_class is OutcomeClass.REJECTED
    assert outcome.rule == rule
    assert outcome.exchange_code == code
    assert not outcome.data_trustworthy


def test_native_ws_alerts_are_rejections_without_accepting_neighboring_book_data() -> None:
    retained = json.loads((DATA / "ws_errors_and_book_sol.json").read_text(encoding="utf-8"))
    alerts = [message for message in retained["messages"] if message.get("event") == "alert"]
    assert len(alerts) == 2
    for message in alerts:
        outcome = classify_kraken_alert(message)
        assert outcome.outcome_class is OutcomeClass.REJECTED
        assert outcome.rule == "kraken:subscription_rejected"
        assert not outcome.data_trustworthy
    for message in retained["messages"]:
        if message not in alerts:
            assert classify_kraken_alert(message).outcome_class is OutcomeClass.INDETERMINATE


@pytest.mark.parametrize("seconds", [0, 17, 600, 601, 1200])
def test_doc_history_plaintext_429_reset_is_seconds(seconds: int) -> None:
    outcome = classify_kraken_read(
        http_status=429, body="Too Many Requests", rate_limit_reset=str(seconds)
    )
    assert outcome.outcome_class is OutcomeClass.RATE_LIMITED
    assert outcome.rule == RULE_HTTP_429
    assert outcome.retry_after_s == seconds
    assert not outcome.data_trustworthy


@pytest.mark.parametrize(
    "reset", [None, "", "-1", "+2", "1.5", "1e3", "\uff11\uff12", "12\n", True, 10]
)
def test_malformed_doc_reset_never_becomes_a_duration(reset: Any) -> None:
    outcome = classify_kraken_read(http_status=429, body=None, rate_limit_reset=reset)
    assert outcome.outcome_class is OutcomeClass.RATE_LIMITED
    assert outcome.retry_after_s is None


def test_header_optional_horizontal_whitespace_is_not_milliseconds() -> None:
    outcome = classify_kraken_read(http_status=429, rate_limit_reset=" \t42\t ")
    assert outcome.retry_after_s == 42


@pytest.mark.parametrize(("status", "rule"), [(403, RULE_HTTP_403), (429, RULE_HTTP_429)])
def test_public_http_stop_outranks_malformed_body_and_transport_fault(
    status: int, rule: str
) -> None:
    outcome = classify_kraken_read(
        http_status=status, body=["not", "a", "response"], fault_phase="body", rate_limit_reset="9"
    )
    assert outcome.outcome_class is OutcomeClass.RATE_LIMITED
    assert outcome.rule == rule
    assert outcome.retry_after_s == 9


@pytest.mark.parametrize(
    "body",
    [
        "Cloudflare Error 1015: You are being rate limited",
        "<html>Cloudflare <span>Error code: 1015</span></html>",
        "<html>CLOUDFLARE Error</span><span>1015</span></html>",
    ],
)
def test_doc_explicit_cloudflare_error_1015_has_a_pinned_rule(body: str) -> None:
    outcome = classify_kraken_read(http_status=503, body=body)
    assert outcome.outcome_class is OutcomeClass.RATE_LIMITED
    assert outcome.rule == RULE_CLOUDFLARE_1015


@pytest.mark.parametrize(
    "body",
    [
        "Cloudflare release version 1015",
        "Cloudflare Error 10150",
        "Error 1015 from an unnamed service",
        "Cloudflare request identifier 1015",
        "Cloudflare Error" + " " * 2048 + "x",
        {"result": "error", "error": "Cloudflare Error 1015"},
    ],
)
def test_arbitrary_1015_substrings_do_not_invent_a_cloudflare_stop(body: object) -> None:
    outcome = classify_kraken_read(http_status=200, body=body)
    assert outcome.outcome_class is OutcomeClass.INDETERMINATE


@pytest.mark.parametrize("reset", [None, "17"])
def test_api_limit_exceeded_is_rate_limited_without_a_public_stop_rule(reset: str | None) -> None:
    outcome = classify_kraken_read(
        http_status=200,
        body={"result": "error", "error": "apiLimitExceeded"},
        rate_limit_reset=reset,
    )
    assert outcome.outcome_class is OutcomeClass.RATE_LIMITED
    assert outcome.rule == RULE_API_LIMIT
    assert outcome.retry_after_s == (None if reset is None else 17)


def test_only_explicit_v3_success_envelope_is_accepted() -> None:
    outcome = classify_kraken_read(
        http_status=200, body={"result": "success", "serverTime": STAMP, "instruments": []}
    )
    assert outcome.outcome_class is OutcomeClass.ACCEPTED
    assert outcome.rule == "kraken:v3_success"
    assert outcome.data_trustworthy


@pytest.mark.parametrize(
    "body",
    [
        None,
        [],
        1,
        "success",
        "prefix success suffix",
        {"success": True},
        {"result": "SUCCESS", "serverTime": STAMP},
        {"result": "success"},
        {"result": "success", "serverTime": None},
        {"result": "success", "serverTime": "2026-99-99T00:00:00Z"},
        {"result": "success", "serverTime": "2026-10-16"},
        {"result": "success", "serverTime": STAMP, "error": None},
        {"result": "success", "serverTime": STAMP, "errors": []},
        {"result": "success", "serverTime": STAMP, "status": "BAD_REQUEST"},
        {"result": "unknown", "serverTime": STAMP},
        {1: "success"},
        {"result": "error", "error": "unknownError"},
        {"result": "error", "error": "marketUnavailable"},
        {"result": "error", "error": 11},
        {"result": "error", "error": "invalidArgument", "errors": []},
        {"status": "BAD_REQUEST", "result": "error", "errors": []},
        {"status": "BAD_REQUEST", "result": "error", "errors": [None]},
        {
            "status": "BAD_REQUEST",
            "result": "error",
            "errors": [{"code": True, "message": "Argument invalid: symbol"}],
        },
        {
            "status": "BAD_REQUEST",
            "result": "error",
            "errors": [{"code": 11, "message": "Unknown failure"}],
        },
        {
            "status": "BAD_REQUEST",
            "result": "error",
            "errors": [
                {"code": 11, "message": "Argument invalid: symbol"},
                {"code": 99, "message": "unknown"},
            ],
        },
        {"status": "NOT_FOUND", "result": "error", "errors": [{"code": 0, "message": None}]},
    ],
)
def test_unknown_or_malformed_envelopes_never_become_accepted(body: object) -> None:
    assert (
        classify_kraken_read(http_status=200, body=body).outcome_class is OutcomeClass.INDETERMINATE
    )


@pytest.mark.parametrize("status", [True, 200.0, "200", None, 99, 600])
def test_malformed_status_does_not_accept_even_a_success_body(status: Any) -> None:
    outcome = classify_kraken_read(
        http_status=status, body={"result": "success", "serverTime": STAMP}
    )
    assert outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert outcome.http_status is None


@pytest.mark.parametrize("status", [201, 400, 500, 503])
def test_non_200_success_is_not_accepted(status: int) -> None:
    outcome = classify_kraken_read(
        http_status=status, body={"result": "success", "serverTime": STAMP}
    )
    assert outcome.outcome_class is OutcomeClass.INDETERMINATE


@pytest.mark.parametrize(
    "body", ["Server Error", "Unavailable", {"result": "success", "serverTime": STAMP}]
)
def test_server_errors_and_incomplete_successes_are_indeterminate(body: object) -> None:
    assert (
        classify_kraken_read(http_status=500, body=body).outcome_class is OutcomeClass.INDETERMINATE
    )
    assert (
        classify_kraken_read(http_status=200, body=body, fault_phase="response").outcome_class
        is OutcomeClass.INDETERMINATE
    )


def test_documented_minimal_404_is_rejected() -> None:
    outcome = classify_kraken_read(http_status=404, body={"status": "NOT_FOUND"})
    assert outcome.outcome_class is OutcomeClass.REJECTED


@pytest.mark.parametrize(
    "body",
    [
        None,
        [],
        {"event": "error", "message": "Couldn't subscribe to invalid feed"},
        {"event": "alert", "message": None},
        {"event": "alert", "message": "unrecognized failure"},
        {"event": "alert", "message": "Couldn't subscribe to invalid product `PF_XBTUSD` trailing"},
    ],
)
def test_unknown_or_malformed_ws_alerts_are_indeterminate(body: object) -> None:
    assert classify_kraken_alert(body).outcome_class is OutcomeClass.INDETERMINATE
