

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
