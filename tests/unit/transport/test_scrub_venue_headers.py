"""Scrub canaries for the secret headers of Bybit and OKX (multi-venue plan MV5, mutation M5-1).

The Kraken headers and JSON fields (Kraken plan KR4) have their own file,
tests/unit/transport/test_scrub_kraken.py; the pin of the header table below names them too.

Each canary is a short synthetic value that the scrubber does not know (not registered) and that
no other pattern catches (no secret-looking ``name=`` word, fewer than 40 characters, no
``signature=``): only the header rule can remove it, so a header left out of the rule fails its
own case here.
"""

import pytest

from trader.adapters.base.transport.scrub import SECRET_HEADER_NAMES, PatternScrubber

CANARY = "c4n4ry-Value-77"  # synthetic, 15 characters
VENUE_HEADERS = [
    "X-BAPI-API-KEY",
    "X-BAPI-SIGN",
    "OK-ACCESS-KEY",
    "OK-ACCESS-SIGN",
    "OK-ACCESS-PASSPHRASE",
]
SHAPES = [
    "{name}: {value}",
    "{name}={value}",
    "{name} = {value}",
    '"{name}": "{value}"',
    '"{name}", "{value}"',
    "{lower}: {value}",
    # the Python reprs of a header dict, a header pair and httpx Headers: single quotes
    "{{'{name}': '{value}'}}",
    "[('{lower}', '{value}')]",
    "Headers({{'{lower}': '{value}', 'accept': '*/*'}})",
]


def test_the_secret_headers_are_exactly_the_planned_ones() -> None:
    assert SECRET_HEADER_NAMES == (
        "x-mbx-apikey",
        "x-bapi-api-key",
        "x-bapi-sign",
        "ok-access-key",
        "ok-access-sign",
        "ok-access-passphrase",
        "apikey",
        "authent",
        "nonce",
    )


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("header", [*VENUE_HEADERS, "X-MBX-APIKEY"])
def test_the_value_of_a_secret_header_is_redacted(header: str, shape: str) -> None:
    line = shape.format(name=header, lower=header.lower(), value=CANARY)
    assert CANARY in line
    out = PatternScrubber().scrub(f"request headers {line} end")
    assert CANARY not in out, out
    assert "***" in out
    assert out.startswith("request headers ")


def test_the_passphrase_header_alone_is_enough_to_redact_it() -> None:
    """M5-1: the OKX passphrase is the one secret OKX adds; it must never reach a log."""
    out = PatternScrubber().scrub(f"OK-ACCESS-PASSPHRASE: {CANARY}")
    assert out == "OK-ACCESS-PASSPHRASE: ***"


def test_a_python_repr_of_the_headers_loses_every_secret_value() -> None:
    """Review of MV5: a Python log prints a header dict or a list of header pairs with single
    quotes. The Bybit key (18 characters), the OKX key (a 36-character UUID) and the passphrase
    are all shorter than the 40 characters of the long-run rule, so only the header rule can
    remove them; the neighbour that carries no secret keeps its value."""
    okx_key = "37c541a1-a3ab-4dd7-a37b-d5a4c4b5d0e2"  # synthetic, shaped like an OKX key
    bybit_key = "AbCdEfGhIjKlMnOpQr"  # synthetic, 18 characters like a Bybit key
    headers = {
        "OK-ACCESS-KEY": okx_key,
        "OK-ACCESS-PASSPHRASE": CANARY,
        "X-BAPI-API-KEY": bybit_key,
        "X-BAPI-SIGN-TYPE": "2",
    }
    assert PatternScrubber().scrub(repr(headers)) == (
        "{'OK-ACCESS-KEY': ***, 'OK-ACCESS-PASSPHRASE': ***, 'X-BAPI-API-KEY': ***, "
        "'X-BAPI-SIGN-TYPE': '2'}"
    )
    assert PatternScrubber().scrub(repr(list(headers.items()))) == (
        "[('OK-ACCESS-KEY', ***), ('OK-ACCESS-PASSPHRASE', ***), ('X-BAPI-API-KEY', ***), "
        "('X-BAPI-SIGN-TYPE', '2')]"
    )
    # the same gap held for a short Binance value (a real key has 64 characters, which the
    # long-run rule already caught); it is closed for every secret header at once
    assert PatternScrubber().scrub(f"{{'X-MBX-APIKEY': '{CANARY}'}}") == "{'X-MBX-APIKEY': ***}"


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("{'OK-ACCESS-PASSPHRASE': 'my pass phrase'}", "{'OK-ACCESS-PASSPHRASE': ***}"),
        ('"OK-ACCESS-PASSPHRASE": "my \\"pass\\" phrase"', '"OK-ACCESS-PASSPHRASE": ***'),
        ("('ok-access-passphrase', 'it\\'s mine'), x", "('ok-access-passphrase', ***), x"),
        ("{'OK-ACCESS-PASSPHRASE': 'cut off", "{'OK-ACCESS-PASSPHRASE': ***"),
    ],
    ids=["space", "escaped-double-quote", "escaped-single-quote", "unterminated"],
)
def test_a_quoted_value_is_removed_to_its_closing_quote(line: str, expected: str) -> None:
    """An OKX passphrase is chosen by the user: a quoted one may hold a space or a quote, and no
    part of it may stay behind (the unquoted form ends at the first white space, as before)."""
    assert PatternScrubber().scrub(line) == expected


@pytest.mark.parametrize(
    "line",
    [
        "X-BAPI-TIMESTAMP: 1792105640329",
        "X-BAPI-RECV-WINDOW: 5000",
        "X-BAPI-SIGN-TYPE: 2",
        "OK-ACCESS-TIMESTAMP: 2026-10-15T23:07:21.915Z",
        "GET https://api.bybit.com/v5/market/time params=[] headers=[X-BAPI-API-KEY]",
        "{'X-BAPI-SIGN-TYPE': '2', 'X-BAPI-RECV-WINDOW': '5000'}",
        "('OK-ACCESS-TIMESTAMP', '2026-10-15T23:07:21.915Z')",
    ],
    ids=[
        "timestamp",
        "recv-window",
        "sign-type",
        "okx-timestamp",
        "describe-line",
        "repr-dict",
        "repr-pair",
    ],
)
def test_headers_without_a_secret_and_a_bare_name_are_left_alone(line: str) -> None:
    assert PatternScrubber().scrub(line) == line


def test_the_binance_key_header_is_redacted_exactly_as_before() -> None:
    key = "kD9fLq2Zx7Vb3NmP0sRtYu8WaCe5HjGi1OlKpQwErTyUiOpAsDfGhJkLzXcVbNm1"  # synthetic
    assert PatternScrubber().scrub(f"X-MBX-APIKEY: {key} next") == "X-MBX-APIKEY: *** next"
    assert PatternScrubber().scrub(f"x-mbx-apikey={key}&x=1") == "x-mbx-apikey=***"
    assert PatternScrubber().scrub(f'"X-MBX-APIKEY": "{CANARY}"') == '"X-MBX-APIKEY": ***'
