from pathlib import Path

p = Path("tests/contract/stream/test_ws_transport.py")
s = p.read_text(encoding="utf-8")
old = "            assert library_limits(session) == (123_456, (MAX_QUEUE_HIGH, MAX_QUEUE_LOW))\n"
new = "            assert library_limits(session) == (123_456, (64, 16))  # the numbers, not the names\n"
assert s.count(old) == 1
s = s.replace(old, new, 1)
old = "def test_the_library_keepalive_is_off_and_the_queue_and_size_limits_are_ours() -> None:"
new = '''def test_the_queue_marks_and_the_connect_constants_are_the_documented_numbers() -> None:
    assert (MAX_QUEUE_HIGH, MAX_QUEUE_LOW) == (64, 16)
    assert TCP_PROTOCOL_NUMBER == 6  # IANA protocol number of TCP (asyncio sets TCP_NODELAY)
    assert SETTLE_S == 1.0


def test_the_library_keepalive_is_off_and_the_queue_and_size_limits_are_ours() -> None:'''
assert s.count(old) == 1
s = s.replace(old, new, 1)
old = "    MAX_QUEUE_HIGH,\n    MAX_QUEUE_LOW,\n    WebSocketStreamTransport,\n)"
new = "    MAX_QUEUE_HIGH,\n    MAX_QUEUE_LOW,\n    SETTLE_S,\n    TCP_PROTOCOL_NUMBER,\n    WebSocketStreamTransport,\n)"
assert s.count(old) == 1
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")
