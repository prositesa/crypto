from hypothesis import given, strategies as st


@given(st.integers(min_value=0, max_value=3))
def test_planted(value: int) -> None:
    assert value != 2
