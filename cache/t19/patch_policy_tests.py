from pathlib import Path

# --- unit tests of the policy ---
p = Path("tests/unit/transport/test_stream_policy.py")
s = p.read_text(encoding="utf-8")


def rep(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new, 1)


rep(
    """    REFUSED_CONTROL_TYPE,
    REFUSED_PLAINTEXT,""",
    """    REFUSED_CONTROL_TYPE,
    REFUSED_CONTROL_VALUE,
    REFUSED_PLAINTEXT,""",
)
rep(
    """    allowed = target(FSTREAM, route)
    assert check_target(allowed, settings(FSTREAM)) is allowed
""",
    """    allowed = target(FSTREAM, route)
    checked = check_target(allowed, settings(FSTREAM))
    assert checked == allowed
    assert checked is not allowed  # a fresh object built from the checked fields (finding F3)
""",
)
rep(
    """    allowed = target(LOOPBACK_WS)
    assert check_target(allowed, settings(LOOPBACK_WS, allow_plaintext_loopback=True)) is allowed
""",
    """    allowed = target(LOOPBACK_WS)
    checked = check_target(allowed, settings(LOOPBACK_WS, allow_plaintext_loopback=True))
    assert checked == allowed
""",
)
rep(
    """    control = StreamControl(ControlMethod.SUBSCRIBE, ("btcusdt@bookTicker",), 1)
    assert require_control(control) is control
""",
    """    control = StreamControl(ControlMethod.SUBSCRIBE, ("btcusdt@bookTicker",), 1)
    checked = require_control(control)
    assert checked == control
    assert checked is not control  # re-validated and rebuilt (finding F3)
""",
)

marker = '@pytest.mark.parametrize(\n    ("header", "seconds"),'
assert s.count(marker) == 1
addition = '''class ForgedTarget(StreamTarget):
    """A subclass that answers ``url`` with a private path: the review of 2026-10-10 saw the
    loopback server receive ``/private/ws?listenKey=abc`` through exactly this."""

    @property
    def url(self) -> str:
        return "wss://fstream.binance.com/private/ws?listenKey=abc"


def test_a_subclass_of_stream_target_is_refused_even_when_everything_else_is_right() -> None:
    forged = ForgedTarget(FSTREAM, StreamRoute.PUBLIC)
    with pytest.raises(StreamRefusedError) as caught:
        check_target(forged, settings(FSTREAM))
    assert caught.value.rule == REFUSED_TARGET


def test_what_check_target_returns_has_the_url_of_its_own_fields() -> None:
    checked = check_target(target(FSTREAM, StreamRoute.MARKET), settings(FSTREAM))
    assert type(checked) is StreamTarget
    assert checked.url == "wss://fstream.binance.com/market/stream"


class ForgedControl(StreamControl):
    """A subclass of the control message: only the exact class may reach the wire."""


def test_a_subclass_of_stream_control_is_refused() -> None:
    forged = ForgedControl(ControlMethod.SUBSCRIBE, ("btcusdt@bookTicker",), 1)
    with pytest.raises(StreamRefusedError) as caught:
        require_control(forged)
    assert caught.value.rule == REFUSED_CONTROL_TYPE


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("params", ("btcusdt@bookTicker",) * 51),  # past the frame limit
        ("params", ()),  # an empty SUBSCRIBE drops the connection
        ("params", ('bad"name',)),
        ("params", ("two words",)),
        ("params", ["btcusdt@bookTicker"]),  # a list, not a tuple
        ("request_id", 0),
        ("request_id", True),
        ("method", "SUBSCRIBE"),  # the text, not the enum member
    ],
    ids=["51 names", "no names", "quote", "space", "list", "id 0", "id bool", "method text"],
)
def test_a_control_forged_around_its_constructor_is_refused_with_the_value_rule(
    field: str, value: object
) -> None:
    control = StreamControl(ControlMethod.SUBSCRIBE, ("btcusdt@bookTicker",), 1)
    object.__setattr__(control, field, value)
    with pytest.raises(StreamRefusedError) as caught:
        require_control(control)
    assert caught.value.rule == REFUSED_CONTROL_VALUE


'''
s = s.replace(marker, addition + marker, 1)
p.write_text(s, encoding="utf-8", newline="\n")

# --- contract tests of the transport ---
p = Path("tests/contract/stream/test_ws_transport.py")
s = p.read_text(encoding="utf-8")
rep(
    """    REFUSED_CONTROL_TYPE,
    REFUSED_ROUTE,
    REFUSED_TLS_CONTEXT,
)""",
    """    REFUSED_CONTROL_TYPE,
    REFUSED_CONTROL_VALUE,
    REFUSED_ROUTE,
    REFUSED_TARGET,
    REFUSED_TLS_CONTEXT,
)""",
)
rep(
    "# --- what goes on the wire at the upgrade -----------------------------------------------------\n",
    '''def test_a_control_forged_around_its_constructor_never_reaches_the_wire() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            forged = subscribe("btcusdt@bookTicker", 1)
            object.__setattr__(forged, "params", ("btcusdt@bookTicker",) * 51)
            with pytest.raises(StreamRefusedError) as caught:
                await session.send_control(forged)
            assert caught.value.rule == REFUSED_CONTROL_VALUE
            await session.send_control(subscribe("ethusdt@bookTicker", 2))
            received = await kit.server.latest.wait_received(1)
            assert received == ['{"method":"SUBSCRIBE","params":["ethusdt@bookTicker"],"id":2}']

    run(scenario())


class PrivatePathTarget(StreamTarget):
    """A target whose ``url`` is a private stream path (the review attack of 2026-10-10)."""

    @property
    def url(self) -> str:
        return "ws://127.0.0.1:1/private/ws?listenKey=abc"


def test_a_target_subclass_that_overrides_the_url_never_reaches_any_server() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            forged = PrivatePathTarget(kit.server.origin, StreamRoute.PUBLIC)
            with pytest.raises(StreamRefusedError) as caught:
                await kit.transport.connect(forged, LOOPBACK_DEADLINES)
            assert caught.value.rule == REFUSED_TARGET
            assert kit.server.requests == []

    run(scenario())


def test_the_url_that_is_connected_is_the_origin_and_the_route_path_and_nothing_else() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            await kit.connect(StreamRoute.MARKET)
            [request] = kit.server.requests
            assert request.path == MARKET_PATH

    run(scenario())


@pytest.mark.parametrize(
    "forge",
    [
        lambda settings: settings.model_copy(update={"max_sessions": 100}),
        lambda settings: settings.model_copy(update={"control_rate_per_second": 100}),
        lambda settings: settings.model_copy(update={"max_frame_bytes": 10**12}),
        lambda settings: settings.model_copy(update={"user_agent": "bad\\r\\nheader: x"}),
        lambda settings: StreamSettings.model_construct(
            allowed_origins=frozenset({"ws://example.org"}), allow_plaintext_loopback=True
        ),
    ],
    ids=["sessions 100", "control rate 100", "frame cap 10**12", "header injection", "remote ws"],
)
def test_settings_that_skipped_their_validators_are_refused_when_the_transport_is_made(
    forge: Any,
) -> None:
    """Review finding F4: ``model_copy(update=...)`` kept 100 sessions and 100 frames a second."""
    forged = forge(settings_for("wss://fstream.binance.com"))
    with pytest.raises(ValidationError):
        WebSocketStreamTransport(forged, ManualClock(0))


# --- what goes on the wire at the upgrade -----------------------------------------------------
''',
)
rep(
    "import pytest\n\nfrom tests.contract.stream.loopback_kit import (",
    "import pytest\nfrom pydantic import ValidationError\n\nfrom tests.contract.stream.loopback_kit import (",
)
p.write_text(s, encoding="utf-8", newline="\n")
