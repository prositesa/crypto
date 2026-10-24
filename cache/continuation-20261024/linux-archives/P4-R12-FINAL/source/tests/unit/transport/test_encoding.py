"""The exact bytes of a query string (the string Binance signs is the string that is sent)."""

from urllib.parse import parse_qsl

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trader.adapters.base.transport.encoding import encode_query, percent_encode

UNRESERVED = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.~"


@pytest.mark.parametrize(
    ("text", "encoded"),
    [
        ("", ""),
        ("BTCUSDT", "BTCUSDT"),
        (UNRESERVED, UNRESERVED),
        ("a b", "a%20b"),
        ("a+b", "a%2Bb"),
        ("a/b=c&d", "a%2Fb%3Dc%26d"),
        ("100%", "100%25"),
        ("é", "%C3%A9"),
        ("€", "%E2%82%AC"),
        ("\U0001f600", "%F0%9F%98%80"),
        ("币USDT", "%E5%B8%81USDT"),
        ("\n\t\x00", "%0A%09%00"),
        (":;,@!$'()*", "%3A%3B%2C%40%21%24%27%28%29%2A"),
    ],
)
def test_percent_encoding_examples(text: str, encoded: str) -> None:
    assert percent_encode(text) == encoded


def test_a_lone_surrogate_cannot_be_encoded() -> None:
    with pytest.raises(UnicodeEncodeError):
        percent_encode("\ud800")


def test_pairs_keep_their_order_and_empty_values() -> None:
    assert encode_query([("b", "2"), ("a", ""), ("b", "3")]) == "b=2&a=&b=3"
    assert encode_query([]) == ""


text_without_surrogates = st.text(max_size=40)


@given(
    st.lists(
        st.tuples(st.from_regex(r"[A-Za-z0-9_.-]{1,12}", fullmatch=True), text_without_surrogates),
        max_size=8,
    )
)
def test_the_query_decodes_back_to_the_pairs_and_is_plain_ascii(
    pairs: list[tuple[str, str]],
) -> None:
    encoded = encode_query(pairs)
    encoded.encode("ascii")  # must not raise
    assert not set(encoded) & set(" +#?\r\n\t")
    assert parse_qsl(encoded, keep_blank_values=True, strict_parsing=bool(pairs)) == pairs
