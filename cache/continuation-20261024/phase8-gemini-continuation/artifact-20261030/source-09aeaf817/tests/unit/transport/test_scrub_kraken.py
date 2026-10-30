"""Scrub canaries for the Kraken secrets (Kraken plan .cache/kr-design/PLAN.md, task KR4).

Kraken Derivatives signs REST requests with the headers ``APIKey``, ``Nonce`` and ``Authent`` (DOC
futures REST authentication) and a private WebSocket subscription with the JSON fields
``api_key``, ``original_challenge`` and ``signed_challenge`` (DOC exchange/guides/futures/
websockets "Subscribe request"). The scrubber removes the VALUE of each, in every shape a log line
or a fault text can hold. Two kinds of canary, both SYNTHETIC:

* a short one (15 characters) that no other pattern catches (not registered, no secret-looking
  ``name=``, under the 40 characters of the long-run rule), so only the header or field rule can
  remove it: a name left out of the rule fails its own case here (mutation K4-1: Authent);
* the DOC shapes of plan law 9: 88 base64 characters without padding (66 bytes) and 86 characters
  plus ``==`` (64 bytes), which must leave no character behind, the padding included.

The challenge itself is a UUID (36 characters), also under the long-run rule.
"""

import base64
import json

import pytest

from trader.adapters.base.transport.scrub import (
    SECRET_FIELD_NAMES,
    SECRET_HEADER_NAMES,
    PatternScrubber,
)

CANARY = "c4n4ry-Value-77"  # synthetic, 15 characters
DOC_SHAPE_UNPADDED = base64.b64encode(bytes(range(7, 73))).decode("ascii")  # 66 bytes
DOC_SHAPE_PADDED = base64.b64encode(bytes(range(9, 73))).decode("ascii")  # 64 bytes
CHALLENGE = "0f8e6a52-3c1d-4b7e-9a2f-5d6c7b8a9e01"  # synthetic, shaped like the DOC's UUID
KRAKEN_HEADERS = ["APIKey", "Authent", "Nonce"]
KRAKEN_FIELDS = ["api_key", "original_challenge", "signed_challenge"]
SHAPES = [
    "{name}: {value}",
    "{name}={value}",
    "{name} = {value}",
    '"{name}": "{value}"',
    '"{name}":"{value}"',
    '"{name}", "{value}"',
    "{lower}: {value}",
    "{upper}: {value}",
    "{{'{name}': '{value}'}}",
    "[('{lower}', '{value}')]",
    "Headers({{'{lower}': '{value}', 'accept': '*/*'}})",
    '\\"{name}\\": \\"{value}\\"',  # a JSON frame kept as a string inside JSON (review of KR4)
    '\\"{name}\\":\\"{value}\\"',
]


def test_the_doc_shaped_canaries_have_the_planned_lengths() -> None:
    assert len(DOC_SHAPE_UNPADDED) == 88
    assert not DOC_SHAPE_UNPADDED.endswith("=")
    assert len(DOC_SHAPE_PADDED) == 88
    assert DOC_SHAPE_PADDED.endswith("==")
    assert len(base64.b64decode(DOC_SHAPE_UNPADDED)) == 66
    assert len(base64.b64decode(DOC_SHAPE_PADDED)) == 64
    assert len(CHALLENGE) == 36


def test_the_kraken_names_are_exactly_the_planned_ones() -> None:
    assert SECRET_HEADER_NAMES[-3:] == ("apikey", "authent", "nonce")
    assert SECRET_FIELD_NAMES == ("api_key", "original_challenge", "signed_challenge")


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("name", [*KRAKEN_HEADERS, *KRAKEN_FIELDS])
def test_a_short_kraken_secret_is_redacted_by_its_own_rule(name: str, shape: str) -> None:
    line = shape.format(name=name, lower=name.lower(), upper=name.upper(), value=CANARY)
    assert CANARY in line
    out = PatternScrubber().scrub(f"request {line} end")
    assert CANARY not in out, out
    assert "***" in out
    assert out.startswith("request ")


def test_the_authent_header_alone_is_enough_to_redact_it() -> None:
    """Mutation K4-1: Authent not redacted. It is the HMAC-SHA512 signature of the request."""
    assert PatternScrubber().scrub(f"Authent: {CANARY}") == "Authent: ***"
    assert PatternScrubber().scrub(f"{{'Authent': '{CANARY}'}}") == "{'Authent': ***}"


@pytest.mark.parametrize("value", [DOC_SHAPE_UNPADDED, DOC_SHAPE_PADDED, CHALLENGE])
@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("name", ["Authent", "APIKey", "signed_challenge", "original_challenge"])
def test_a_doc_shaped_kraken_secret_leaves_nothing_behind(
    name: str, shape: str, value: str
) -> None:
    line = shape.format(name=name, lower=name.lower(), upper=name.upper(), value=value)
    out = PatternScrubber().scrub(line)
    assert value not in out
    assert value[:20] not in out
    assert value[-20:] not in out
    assert "==" not in out.replace(f"{name} = ", "")


def test_a_private_websocket_subscription_loses_its_key_and_both_challenge_fields() -> None:
    """The DOC frame of a private subscription, as json.dumps writes it, in compact JSON and as a
    Python dict repr: the three values go, the event and the feed stay."""
    frame = {
        "event": "subscribe",
        "feed": "open_orders",
        "api_key": CANARY,
        "original_challenge": CHALLENGE,
        "signed_challenge": DOC_SHAPE_PADDED,
    }
    expected = (
        '{"event": "subscribe", "feed": "open_orders", "api_key": ***, '
        '"original_challenge": ***, "signed_challenge": ***}'
    )
    assert PatternScrubber().scrub(json.dumps(frame)) == expected
    compact = PatternScrubber().scrub(json.dumps(frame, separators=(",", ":")))
    assert compact == (
        '{"event":"subscribe","feed":"open_orders","api_key":***,'
        '"original_challenge":***,"signed_challenge":***}'
    )
    assert PatternScrubber().scrub(repr(frame)) == (
        "{'event': 'subscribe', 'feed': 'open_orders', 'api_key': ***, "
        "'original_challenge': ***, 'signed_challenge': ***}"
    )


@pytest.mark.parametrize("depth", [2, 3])
def test_a_private_subscription_escaped_inside_json_loses_every_secret(depth: int) -> None:
    """Review of KR4: a frame logged as a string value of a JSON record is escaped once more
    (``\\"signed_challenge\\": \\"...\\"``); the short key and the 36-character challenge, which
    the long-run rule does not catch, must go as well. The event and the feed stay."""
    frame: object = {
        "event": "subscribe",
        "feed": "open_orders",
        "api_key": CANARY,
        "original_challenge": CHALLENGE,
        "signed_challenge": CANARY,
    }
    for _ in range(depth):
        frame = json.dumps(frame)
    record = json.dumps({"message": frame})
    for text in (str(frame), record):
        out = PatternScrubber().scrub(text)
        assert CANARY not in out, out
        assert CHALLENGE not in out, out
        assert CHALLENGE[:8] not in out, out
        assert "subscribe" in out
        assert "open_orders" in out
        assert out.count("***") == 3


def test_the_challenge_request_loses_its_key() -> None:
    frame = json.dumps({"event": "challenge", "api_key": CANARY})
    assert PatternScrubber().scrub(frame) == '{"event": "challenge", "api_key": ***}'


def test_the_three_rest_headers_of_a_signed_request_lose_their_values() -> None:
    headers = {
        "APIKey": CANARY,
        "Nonce": "1792105640329",
        "Authent": DOC_SHAPE_UNPADDED,
        "Content-Type": "application/x-www-form-urlencoded",
    }
    assert PatternScrubber().scrub(repr(headers)) == (
        "{'APIKey': ***, 'Nonce': ***, 'Authent': ***, "
        "'Content-Type': 'application/x-www-form-urlencoded'}"
    )
    assert PatternScrubber().scrub(repr(list(headers.items()))) == (
        "[('APIKey', ***), ('Nonce', ***), ('Authent', ***), "
        "('Content-Type', 'application/x-www-form-urlencoded')]"
    )


@pytest.mark.parametrize(
    "line",
    [
        "Content-Type: application/x-www-form-urlencoded",
        '{"result":"error","error":"nonceBelowThreshold"}',
        '{"result":"error","error":"authenticationError"}',
        '{"result":"error","serverTime":"2016-02-25T09:45:53.818Z","error":"apiLimitExceeded"}',
        '{"event":"subscribe","feed":"book","product_ids":["PF_XBTUSD"]}',
        '{"event":"subscribed","feed":"heartbeat"}',
        "GET https://futures.kraken.com/derivatives/api/v3/tickers params=[]",
        "the nonce rule of Kraken",
        "authenticated read",
    ],
    ids=[
        "content-type",
        "nonce-error",
        "auth-error",
        "limit-error",
        "public-subscribe",
        "public-ack",
        "describe-line",
        "prose-nonce",
        "prose-auth",
    ],
)
def test_kraken_text_without_a_secret_is_left_alone(line: str) -> None:
    assert PatternScrubber().scrub(line) == line
