from pathlib import Path

p = Path("tests/contract/stream/test_ws_transport_live.py")
s = p.read_text(encoding="utf-8")
marker = "def test_a_clean_run_raises_no_warning() -> None:"
assert s.count(marker) == 1
addition = '''def test_a_debug_root_logger_makes_the_library_log_no_frame_and_no_request_line(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Review finding F4: with the root logger at DEBUG (a later ``basicConfig`` or a verbose
    option) the library used to log the request line, every header and every frame body."""
    caplog.set_level(logging.DEBUG)

    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            await session.send_control(subscribe("btcusdt@bookTicker", 1))
            await kit.server.latest.send_text("a frame body")
            await session.receive()
            assert library_debug_logging(session) is False
            await session.close()

    run(scenario())
    ours = [
        record
        for record in caplog.records
        if record.name.startswith("websockets.client") or record.name == LIBRARY_LOGGER_NAME
    ]
    assert [(record.name, record.getMessage()[:60]) for record in ours] == []
    # The capture works: the loopback SERVER of the same process (default logger) is heard.
    assert any(record.name.startswith("websockets.server") for record in caplog.records)
    assert not any("GET /" in record.getMessage() for record in ours)


def test_the_pinned_library_logger_keeps_its_own_level_whatever_the_program_configures() -> None:
    logger = library_logger()
    assert logger.name == LIBRARY_LOGGER_NAME
    assert logger.level == LIBRARY_LOG_LEVEL == logging.WARNING
    logger.setLevel(logging.DEBUG)  # somebody turns it up ...
    assert library_logger().level == logging.WARNING  # ... and the next connect pins it again
    assert library_logger() is logger


'''
s = s.replace(marker, addition + marker, 1)
old = "from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport\n"
new = ("from trader.adapters.base.transport.ws_logger import (\n    LIBRARY_LOG_LEVEL,\n    LIBRARY_LOGGER_NAME,\n"
       "    library_logger,\n)\nfrom trader.adapters.base.transport.ws_transport import WebSocketStreamTransport\n")
assert s.count(old) == 1
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")
