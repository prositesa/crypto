"""Weight and order-count headers (research/binance.md BX-RL-02, REST General Info).

The header NAMES follow the documentation (``X-MBX-USED-WEIGHT-(intervalNum)(intervalLetter)``,
``X-MBX-ORDER-COUNT-(intervalNum)(intervalLetter)``; "10S and 1M seen"). The header values below
are SYNTHETIC, chosen to exercise the parser; none was captured from the exchange.
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trader.adapters.base.transport import (
    HttpResponse,
    RateLimitKind,
    extract_rate_limit_headers,
    rate_limit_headers_from_pairs,
    retry_after_from_pairs,
)
from trader.adapters.base.transport.ratelimit import (
    INTERVAL_NUMBER_MAX_DIGITS,
    MALFORMED_NAME_MAX_CHARS,
)


def response_with(*headers: tuple[str, str]) -> HttpResponse:
    return HttpResponse(
        status=200, reason="OK", http_version="HTTP/1.1", headers=headers, body=b"", elapsed_ms=0
    )


def test_used_weight_and_order_counts_are_read() -> None:
    parsed = extract_rate_limit_headers(
        response_with(
            ("Content-Type", "application/json"),
            ("X-MBX-USED-WEIGHT-1M", "37"),
            ("X-MBX-ORDER-COUNT-10S", "2"),
            ("X-MBX-ORDER-COUNT-1M", "5"),
        )
    )
    assert parsed.malformed == ()
    assert [
        (r.kind, r.interval_number, r.interval_unit, r.window_s, r.value) for r in parsed.readings
    ] == [
        (RateLimitKind.USED_WEIGHT, 1, "M", 60, 37),
        (RateLimitKind.ORDER_COUNT, 10, "S", 10, 2),
        (RateLimitKind.ORDER_COUNT, 1, "M", 60, 5),
    ]
    assert parsed.value(RateLimitKind.USED_WEIGHT, 60) == 37
    assert parsed.value(RateLimitKind.ORDER_COUNT, 10) == 2
    assert parsed.value(RateLimitKind.ORDER_COUNT, 60) == 5
    assert parsed.value(RateLimitKind.USED_WEIGHT, 10) is None


def test_names_are_case_insensitive_and_units_cover_seconds_to_days() -> None:
    parsed = extract_rate_limit_headers(
        response_with(
            ("x-mbx-used-weight-1m", "1"),
            ("X-Mbx-Used-Weight-1h", "2"),
            ("X-MBX-USED-WEIGHT-1D", "3"),
            ("X-MBX-USED-WEIGHT-5s", "4"),
        )
    )
    assert [(r.interval_unit, r.window_s) for r in parsed.readings] == [
        ("M", 60), ("H", 3_600), ("D", 86_400), ("S", 5),
    ]  # fmt: skip


def test_a_response_without_counters_yields_nothing() -> None:
    parsed = extract_rate_limit_headers(response_with(("Server", "x")))
    assert parsed.readings == ()
    assert parsed.malformed == ()


@pytest.mark.parametrize(
    "value", ["", " ", "abc", "-1", "+5", "1.5", "1e3", "0x10", "٣", "9" * 16, "5 5"]
)
def test_an_unreadable_value_is_listed_not_dropped_silently(value: str) -> None:
    parsed = extract_rate_limit_headers(response_with(("X-MBX-USED-WEIGHT-1M", value)))
    assert parsed.readings == ()
    assert parsed.malformed == ("X-MBX-USED-WEIGHT-1M",)


def test_a_zero_length_window_is_malformed() -> None:
    parsed = extract_rate_limit_headers(response_with(("X-MBX-USED-WEIGHT-0M", "5")))
    assert parsed.readings == ()
    assert parsed.malformed == ("X-MBX-USED-WEIGHT-0M",)


@pytest.mark.parametrize(
    "name",
    [
        "X-MBX-USED-WEIGHT",
        "X-MBX-USED-WEIGHT-M",
        "X-MBX-USED-WEIGHT-1X",
        "X-MBX-OTHER-1M",
        "X-MBX-USED-WEIGHT-1M-2",
    ],
)
def test_other_headers_are_ignored(name: str) -> None:
    parsed = extract_rate_limit_headers(response_with((name, "5")))
    assert parsed.readings == ()
    assert parsed.malformed == ()


@given(
    st.lists(
        st.tuples(st.text(max_size=30), st.text(max_size=30)),
        max_size=10,
    )
)
def test_the_extractor_never_raises(headers: list[tuple[str, str]]) -> None:
    parsed = extract_rate_limit_headers(response_with(*headers))
    assert len(parsed.readings) + len(parsed.malformed) <= len(headers)


# --- an interval number the extractor must not convert (SAFE-02) ---------------------------------


@pytest.mark.parametrize("kind", ["USED-WEIGHT", "ORDER-COUNT"])
@pytest.mark.parametrize("digits", [INTERVAL_NUMBER_MAX_DIGITS + 1, 20, 4_300, 4_301, 5_000])
def test_an_interval_number_with_too_many_digits_is_malformed_and_never_converted(
    kind: str, digits: int
) -> None:
    """``int()`` of more than 4300 digits raises ValueError: it would have escaped the read path."""
    name = f"X-MBX-{kind}-{'9' * digits}M"
    parsed = extract_rate_limit_headers(response_with((name, "5")))
    assert parsed.readings == ()
    assert parsed.malformed == (name[:MALFORMED_NAME_MAX_CHARS],)
    assert all(len(listed) <= MALFORMED_NAME_MAX_CHARS for listed in parsed.malformed)


def test_the_longest_accepted_interval_number_is_still_read() -> None:
    number = "9" * INTERVAL_NUMBER_MAX_DIGITS
    parsed = extract_rate_limit_headers(response_with((f"X-MBX-USED-WEIGHT-{number}S", "5")))
    assert parsed.malformed == ()
    assert [(r.interval_number, r.window_s, r.value) for r in parsed.readings] == [
        (int(number), int(number), 5)
    ]


def test_a_short_malformed_name_is_listed_whole() -> None:
    parsed = extract_rate_limit_headers(response_with(("X-MBX-USED-WEIGHT-1M", "junk")))
    assert parsed.malformed == ("X-MBX-USED-WEIGHT-1M",)  # the budget compares this name


@given(
    digits=st.integers(min_value=0, max_value=6_000),
    unit=st.sampled_from("smhdSMHD"),
    value=st.text(max_size=20),
)
def test_a_digits_only_interval_number_of_any_length_never_raises(
    digits: int, unit: str, value: str
) -> None:
    parsed = extract_rate_limit_headers(
        response_with((f"X-MBX-USED-WEIGHT-{'7' * digits}{unit}", value))
    )
    assert len(parsed.readings) + len(parsed.malformed) <= 1


# --- plain header pairs (the gate's SENT rate headers, P5 AMENDMENT 5 E11) ----------------------


@given(
    st.lists(
        st.tuples(st.text(max_size=30), st.text(max_size=30)),
        max_size=10,
    )
)
def test_pair_reading_equals_the_response_reading(headers: list[tuple[str, str]]) -> None:
    assert rate_limit_headers_from_pairs(headers) == extract_rate_limit_headers(
        response_with(*headers)
    )
    retry_after_from_pairs(headers)  # never raises


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ((("Retry-After", "30"),), 30),
        ((("retry-after", " 7 "),), 7),
        ((("RETRY-AFTER", "0"),), 0),
        ((("x-other", "5"), ("retry-after", "12")), 12),
        ((), None),
        ((("retry-after", "soon"),), None),
        ((("retry-after", "-5"),), None),
        ((("retry-after", "1" * 10),), None),
        ((("retry-after", "٣"),), None),
        ((("retry-afterx", "5"),), None),
    ],
)
def test_retry_after_is_plain_bounded_seconds_or_none(
    headers: tuple[tuple[str, str], ...], expected: int | None
) -> None:
    assert retry_after_from_pairs(headers) == expected
