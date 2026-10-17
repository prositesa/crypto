from pathlib import Path

p = Path("tests/unit/binance_market/test_parse_market_rest_rejections.py")
s = p.read_text(encoding="utf-8")
old = '''@pytest.mark.parametrize("value", ["", "1e5", "NaN", " 1", "--1", "+1", 1, None, True])
def test_a_funding_rate_must_be_a_signed_plain_number_text(value: object) -> None:
    rows = decoded("premium_index_fapi.json")
    rows[0]["lastFundingRate"] = value
    parsed = _marks(rows)
    if value is None:  # an absent rate is None, not an error
        assert parsed.rejected == 0
        assert parsed.value.ticks[0].funding_rate is None
    else:
        assert parsed.rejected == 1
'''
new = '''@pytest.mark.parametrize("value", ["1e5", "NaN", " 1", "--1", "+1", 1, True])
def test_a_funding_rate_must_be_a_signed_plain_number_text(value: object) -> None:
    rows = decoded("premium_index_fapi.json")
    rows[0]["lastFundingRate"] = value
    assert _marks(rows).rejected == 1


@pytest.mark.parametrize("value", [None, ""])
def test_an_absent_or_empty_funding_rate_is_none_not_an_error(value: object) -> None:
    """T8 review F3: the package convention is that a missing, null or empty text is absent."""
    rows = decoded("premium_index_fapi.json")
    rows[0]["lastFundingRate"] = value
    parsed = _marks(rows)
    assert parsed.rejected == 0
    assert parsed.value.ticks[0].funding_rate is None
    assert len(parsed.value.ticks) == len(rows)  # the row was kept, not dropped


@pytest.mark.parametrize("value", [None, ""])
def test_an_absent_or_empty_estimated_settle_price_is_none_not_an_error(value: object) -> None:
    rows = decoded("premium_index_fapi.json")
    rows[0]["estimatedSettlePrice"] = value
    parsed = _marks(rows)
    assert parsed.rejected == 0
    assert parsed.value.ticks[0].estimated_settle is None


def test_an_empty_text_in_both_optional_fields_of_a_delivery_row_keeps_the_row() -> None:
    """The live dapi body of a delivery contract: both fields empty, the row is still a mark."""
    rows = decoded("premium_index_fapi.json")
    rows[0]["lastFundingRate"] = ""
    rows[0]["estimatedSettlePrice"] = ""
    parsed = _marks(rows)
    tick = parsed.value.ticks[0]
    assert (parsed.rejected, tick.funding_rate, tick.estimated_settle) == (0, None, None)
    assert tick.mark == Decimal(rows[0]["markPrice"])
'''
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
