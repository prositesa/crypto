"""Kraken public-read error envelopes and their conservative L0 outcome classes.

Owner document: .cache/kr-design/PLAN.md sections 4.6 and 4.8, task KR6 (five REST error
    shapes, charts text, history reset seconds and WS alert); retained public fixtures of
    2026-10-16 in .cache/kr-design/kraken-api/fixtures/README.md.
Filled in: KR6 OFFLINE public-read foundation, READ SIDE ONLY.

The caller supplies a decoded body and the raw rate-limit-reset header. Unknown or malformed
envelopes never become ACCEPTED. Only the explicit v3 success envelope is recognized here;
endpoint payload parsing and adoption of charts/history success contracts belong to later KR6
work. An alert classifier does not classify book, trade or subscription data as a success.
There is no network access, retry, clock read or state change in this module.
"""

import re
from datetime import datetime
from typing import Final

from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass

RULE_CLOUDFLARE_1015: Final = "kraken:cloudflare_1015"
"""Pinned public-stop identity: an explicit Cloudflare error-1015 page, not a numeric substring."""
RULE_HTTP_403: Final = "kraken:http_403"
RULE_HTTP_429: Final = "kraken:http_429"
RULE_API_LIMIT: Final = "kraken:api_limit_exceeded"
"""A rate outcome; unlike the documented public HTTP stops, this alone does not imply 600 s."""

_HTTP_MIN: Final = 100
_HTTP_MAX: Final = 599
_HTTP_OK: Final = 200
_HTTP_BAD_REQUEST: Final = 400
_HTTP_FORBIDDEN: Final = 403
_HTTP_NOT_FOUND: Final = 404
_HTTP_TOO_MANY_REQUESTS: Final = 429
_HTTP_SERVER_FAILURE: Final = 500
_INVALID_ARGUMENT_CODE: Final = 11

_CF_1015: Final = re.compile(
    r"\berror(?:\s|<[^>]*>)*(?:code(?:\s|<[^>]*>)*(?:[:=](?:\s|<[^>]*>)*)?)?1015\b",
    re.IGNORECASE | re.ASCII,
)


def _reset_seconds(raw: object) -> int | None:
    """History's reset is a duration in whole seconds, never epoch time or milliseconds."""
    if type(raw) is not str:
        return None
    value = raw.strip(" \t")
    if not value or not value.isascii() or not value.isdigit():
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _outcome(
    kind: OutcomeClass,
    rule: str,
    status: int | None,
    reset: object = None,
    code: int | None = None,
) -> ClassifiedOutcome:
    return ClassifiedOutcome(
        kind,
        rule,
        status,
        code,
        _reset_seconds(reset) if kind is OutcomeClass.RATE_LIMITED else None,
    )


def _unknown(rule: str, status: int | None) -> ClassifiedOutcome:
    return _outcome(OutcomeClass.INDETERMINATE, rule, status)


def _success_envelope(body: dict[str, object]) -> bool:
    if any(name in body for name in ("error", "errors", "status")):
        return False
    stamp = body.get("serverTime")
    if type(stamp) is not str or not stamp.endswith("Z"):
        return False
    try:
        parsed = datetime.fromisoformat(stamp)
    except ValueError:
        return False
    return parsed.tzinfo is not None and "T" in stamp


def _flat_error(body: dict[str, object], status: int, reset: object) -> ClassifiedOutcome:
    text = body.get("error")
    if type(text) is not str or "errors" in body or "status" in body:
        return _unknown("kraken:malformed_error", status)
    if text == "apiLimitExceeded":
        return _outcome(OutcomeClass.RATE_LIMITED, RULE_API_LIMIT, status, reset)
    if text == "invalidArgument" or text.startswith("invalidArgument:"):
        return _outcome(OutcomeClass.REJECTED, "kraken:invalid_argument", status)
    return _unknown("kraken:unknown_error", status)


def _known_listed_error(status: int, label: object, code: int, message: str) -> bool:
    if status == _HTTP_BAD_REQUEST and label == "BAD_REQUEST" and code == _INVALID_ARGUMENT_CODE:
        return message.startswith("Argument invalid:")
    return (
        status == _HTTP_NOT_FOUND
        and label == "NOT_FOUND"
        and code == 0
        and message == "404 NOT_FOUND"
    )


def _listed_error(body: dict[str, object], status: int) -> ClassifiedOutcome:
    errors = body.get("errors")
    label = body.get("status")
    if type(errors) is not list or not errors or "error" in body:
        return _unknown("kraken:malformed_errors", status)
    codes: list[int] = []
    for item in errors:
        if type(item) is not dict:
            return _unknown("kraken:malformed_errors", status)
        code, message = item.get("code"), item.get("message")
        if type(code) is not int or type(message) is not str or not message:
            return _unknown("kraken:malformed_errors", status)
        if not _known_listed_error(status, label, code, message):
            return _unknown("kraken:unknown_error", status)
        codes.append(code)
    return _outcome(OutcomeClass.REJECTED, "kraken:listed_error", status, code=codes[0])


def _json_outcome(body: dict[str, object], status: int, reset: object) -> ClassifiedOutcome:
    result = body.get("result")
    if result == "success":
        if status == _HTTP_OK and _success_envelope(body):
            return _outcome(OutcomeClass.ACCEPTED, "kraken:v3_success", status)
        return _unknown("kraken:malformed_success", status)
    if status == _HTTP_NOT_FOUND and body == {"status": "NOT_FOUND"}:
        return _outcome(OutcomeClass.REJECTED, "kraken:not_found", status)
    if result != "error":
        return _unknown("kraken:unknown_envelope", status)
    if "error" in body:
        return _flat_error(body, status, reset)
    return _listed_error(body, status)


def _response_outcome(status: int, body: object, reset: object) -> ClassifiedOutcome:
    if type(body) is str:
        if status == _HTTP_BAD_REQUEST and body == "Invalid resolution":
            return _outcome(OutcomeClass.REJECTED, "kraken:charts_resolution", status)
        return _unknown("kraken:unknown_text", status)
    if type(body) is not dict or not all(type(key) is str for key in body):
        return _unknown("kraken:malformed_body", status)
    return _json_outcome(body, status, reset)


def classify_kraken_read(
    *,
    http_status: int | None = None,
    body: object = None,
    rate_limit_reset: str | None = None,
    fault_phase: str | None = None,
) -> ClassifiedOutcome:
    """Classify a public response; bans outrank unusable bodies and incomplete responses.

    HTTP 403/429 and an explicit Cloudflare 1015 page are the documented public REST stops.
    The history reset header is preserved in seconds. Transport faults, 5xx and all unnamed
    envelopes are INDETERMINATE (plan 4.6); nothing here retries or authorizes a request.
    """
    if type(http_status) is not int or not _HTTP_MIN <= http_status <= _HTTP_MAX:
        return _unknown("kraken:invalid_status", None)
    if http_status in {_HTTP_FORBIDDEN, _HTTP_TOO_MANY_REQUESTS}:
        rule = RULE_HTTP_403 if http_status == _HTTP_FORBIDDEN else RULE_HTTP_429
        return _outcome(OutcomeClass.RATE_LIMITED, rule, http_status, rate_limit_reset)
    if type(body) is str and "cloudflare" in body.casefold() and _CF_1015.search(body):
        return _outcome(
            OutcomeClass.RATE_LIMITED, RULE_CLOUDFLARE_1015, http_status, rate_limit_reset
        )
    if fault_phase is not None or http_status >= _HTTP_SERVER_FAILURE:
        rule = "kraken:incomplete_response" if fault_phase is not None else "kraken:server_failure"
        return _unknown(rule, http_status)
    return _response_outcome(http_status, body, rate_limit_reset)


def classify_kraken_alert(body: object) -> ClassifiedOutcome:
    """Recognize the retained public WS alert messages; every other frame is indeterminate."""
    if type(body) is not dict or body.get("event") != "alert":
        return _unknown("kraken:not_alert", None)
    message = body.get("message")
    if type(message) is not str:
        return _unknown("kraken:malformed_alert", None)
    invalid_product = re.fullmatch(
        r"Couldn't subscribe to invalid product `[A-Za-z0-9_]+`", message, flags=re.ASCII
    )
    if message == "Couldn't subscribe to invalid feed" or invalid_product:
        return _outcome(OutcomeClass.REJECTED, "kraken:subscription_rejected", None)
    return _unknown("kraken:unknown_alert", None)
