from pathlib import Path


def patch(path, pairs):
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (path, s.count(old), old[:70])
        s = s.replace(old, new, 1)
    p.write_text(s, encoding="utf-8", newline="\n")


patch("tests/unit/domain/test_market_quality_hardening.py", [
    ("# --- boundary survivors of the chunk B mutation sweep (T9-76, T9-77, T9-81, T9-71) -----------------\n",
     "# --- boundary survivors of the chunk B mutation sweep (T9-76, T9-77, T9-81, T9-71) -------------\n"),
    ('    """While LAGGING is shown, the pending hold must not rewrite it (and its ``since``) every pass."""\n',
     '    """While LAGGING is shown, the pending hold must not rewrite it (nor its ``since``)."""\n'),
    ("    assert hysteresis.apply(\"global\", fail, NOW + 5 * S).state is DataState.STALE\n",
     "    assert hysteresis.apply(\"global\", fail, NOW + 5 * S).state is DataState.LAGGING\n"
     "    assert hysteresis.apply(\"global\", fail, NOW + 6 * S).state is DataState.STALE  # held 5 s\n"),
])
patch("tests/unit/binance_market/test_parse_market_rest_rejections.py", [
    ("# --- boundary survivors of the chunk B mutation sweep (T8-12, T8-15) --------------------------------\n",
     "# --- boundary survivors of the chunk B mutation sweep (T8-12, T8-15) ---------------------------\n"),
    ("    from trader.adapters.binance.parse_market_rest import MAX_DECIMAL_CHARS, _decimal\n    from trader.adapters.binance.parsing import ParseFailure\n\n    assert MAX_DECIMAL_CHARS == 64",
     "    assert MAX_DECIMAL_CHARS == 64"),
    ("    from trader.adapters.binance.parse_market_rest import _integer\n    from trader.adapters.binance.parsing import ParseFailure\n\n    assert _integer(2**63 - 1",
     "    assert _integer(2**63 - 1"),
])
