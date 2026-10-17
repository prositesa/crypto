from pathlib import Path

path = Path("tests/unit/domain/test_order_book.py")
text = path.read_text(encoding="utf-8")
pairs = [
    (
        '    build = descending if side == "bids" else ascending\n'
        '    at_cap = dataclasses.replace(base_snapshot(100), **{side: build(MAX_LEVELS_PER_SIDE)})\n'
        '    assert len(getattr(at_cap, side)) == MAX_LEVELS_PER_SIDE\n'
        '    with pytest.raises(ValueError, match=f"{side} holds more than {MAX_LEVELS_PER_SIDE} levels"):\n'
        '        dataclasses.replace(base_snapshot(100), **{side: build(MAX_LEVELS_PER_SIDE + 1)})\n',
        '    build = descending if side == "bids" else ascending\n'
        '    at_cap: dict[str, Any] = {side: build(MAX_LEVELS_PER_SIDE)}\n'
        '    over: dict[str, Any] = {side: build(MAX_LEVELS_PER_SIDE + 1)}\n'
        '    accepted = dataclasses.replace(base_snapshot(100), **at_cap)\n'
        '    assert len(getattr(accepted, side)) == MAX_LEVELS_PER_SIDE\n'
        '    with pytest.raises(ValueError, match=f"{side} holds more than {MAX_LEVELS_PER_SIDE} levels"):\n'
        '        dataclasses.replace(base_snapshot(100), **over)\n',
    ),
    (
        '    at_cap = dataclasses.replace(VALID_DELTA, **{side: ascending(MAX_LEVELS_PER_SIDE)})\n'
        '    assert len(getattr(at_cap, side)) == MAX_LEVELS_PER_SIDE\n'
        '    with pytest.raises(ValueError, match=f"{side} holds more than {MAX_LEVELS_PER_SIDE} levels"):\n'
        '        dataclasses.replace(VALID_DELTA, **{side: ascending(MAX_LEVELS_PER_SIDE + 1)})\n',
        '    at_cap: dict[str, Any] = {side: ascending(MAX_LEVELS_PER_SIDE)}\n'
        '    over: dict[str, Any] = {side: ascending(MAX_LEVELS_PER_SIDE + 1)}\n'
        '    accepted = dataclasses.replace(VALID_DELTA, **at_cap)\n'
        '    assert len(getattr(accepted, side)) == MAX_LEVELS_PER_SIDE\n'
        '    with pytest.raises(ValueError, match=f"{side} holds more than {MAX_LEVELS_PER_SIDE} levels"):\n'
        '        dataclasses.replace(VALID_DELTA, **over)\n',
    ),
    (
        '    assert after.known_depth_bps_ask == pytest.approx(20_000 / 102)  # (104 - 102) / 102\n'
        '    assert after.known_depth_bps_ask < before.known_depth_bps_ask\n',
        '    assert after.known_depth_bps_ask == pytest.approx(20_000 / 102)  # (104 - 102) / 102\n'
        '    assert before.known_depth_bps_ask is not None\n'
        '    assert after.known_depth_bps_ask < before.known_depth_bps_ask\n',
    ),
]
for old, new in pairs:
    assert old in text, old[:80]
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8")
print("ok")
